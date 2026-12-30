#!/usr/bin/env python3
"""Receives CAN frames from Leafy through WireGuard and writes them to files. Only needs Python 3.8.

    python3 can_log.py --bind 10.0.0.1 --port 5577 --dir /var/log/leafy-can

One file an hour (UTC), in the format of candump -L, which can-utils, python-can and SavvyCAN read:
    (1793000001.000000) can0 55B#7D00000000000001

can0 is the car's EV-CAN (OBD pins 13/12) and can1 its Car-CAN (pins 6/14).
Finished hours are compressed. When the folder exceeds --keep-gb, the oldest files are deleted.
Lost packets and restarts are noted in events.log and in the journal.

There is no key: bind it to the server's address inside the tunnel, never to a public one.
The packet format is described in firmware/leaf-heat/include/can_log.hpp.
"""
import argparse
import gzip
import os
import re
import shutil
import signal
import socket
import struct
import sys
import threading
import time
from pathlib import Path

HEADER = struct.Struct("<4sBBHIIIqQ")
FRAME = struct.Struct("<HIB")
NAME = re.compile(r"can-\d{4}-\d\d-\d\d_\d\d\.log(\.gz)?")


def decode(packet):
    """(header dict, [(uptime in us, id, extended, remote, length, data)]). ValueError if it is not ours."""
    if len(packet) < HEADER.size:
        raise ValueError("too short")
    magic, version, bus, count, boot, number, lost, unix_at_start, first = HEADER.unpack_from(packet)
    if magic != b"LCAN" or version != 1 or bus > 1:
        raise ValueError("not a Leafy packet, or another version")
    frames, at = [], HEADER.size
    for _ in range(count):
        if at + FRAME.size > len(packet):
            raise ValueError("cut off")
        after, ident, length = FRAME.unpack_from(packet, at)
        at += FRAME.size
        remote = bool(ident & 0x40000000)
        size = 0 if remote else length
        if length > 8 or at + size > len(packet):
            raise ValueError("cut off")
        frames.append((first + after * 10, ident & 0x1FFFFFFF, bool(ident & 0x80000000), remote, length, packet[at:at + size]))
        at += size
    if at != len(packet):
        raise ValueError("too long")
    return dict(bus=bus, boot=boot, number=number, lost=lost, unix_at_start=unix_at_start, first=first), frames


def line(bus, unix_us, ident, extended, remote, length, data):
    name = f"{ident:08X}" if extended else f"{ident:03X}"
    return f"({unix_us // 1000000}.{unix_us % 1000000:06d}) can{bus} {name}#{f'R{length}' if remote else data.hex().upper()}\n"


class Files:
    def __init__(self, folder, keep_bytes):
        self.folder, self.keep, self.hour, self.file = Path(folder), keep_bytes, None, None
        self.folder.mkdir(parents=True, exist_ok=True)
        self.tidying = threading.Lock()

    def write(self, now, text):
        hour = time.strftime("%Y-%m-%d_%H", time.gmtime(now))
        if hour != self.hour:
            self.close()
            self.hour, self.file = hour, open(self.folder / f"can-{hour}.log", "a", encoding="ascii")
            threading.Thread(target=self.tidy, args=(self.file.name,), daemon=True).start()
        self.file.write(text)

    def flush(self):
        if self.file:
            self.file.flush()

    def close(self):
        if self.file:
            self.file.close()
        self.file = self.hour = None

    def tidy(self, current):
        with self.tidying:
            for path in sorted(self.folder.glob("can-*.log")):
                if str(path) == current or not NAME.fullmatch(path.name):
                    continue
                packed = path.with_name(path.name + ".gz")
                part = path.with_name(path.name + ".part")
                with open(path, "rb") as source, gzip.open(part, "wb", 6) as target:
                    shutil.copyfileobj(source, target)
                if packed.exists():  # the clock went back over an hour change: keep both
                    with open(packed, "ab") as target, open(part, "rb") as source:
                        shutil.copyfileobj(source, target)
                    part.unlink()
                else:
                    part.rename(packed)
                path.unlink()
            files = sorted(p for p in self.folder.iterdir() if NAME.fullmatch(p.name))
            total = sum(p.stat().st_size for p in files)
            for path in files:
                if total <= self.keep or str(path) == current:
                    break
                total -= path.stat().st_size
                path.unlink()
                print(f"Deleted {path.name}: the folder is full", flush=True)


class Log:
    def __init__(self, files):
        self.files, self.senders = files, {}
        self.frames = 0

    def event(self, text):
        print(text, flush=True)
        with open(self.files.folder / "events.log", "a", encoding="utf-8") as file:
            file.write(time.strftime("%Y-%m-%dT%H:%M:%SZ ", time.gmtime()) + text + "\n")

    def receive(self, packet, sender, now):
        try:
            header, frames = decode(packet)
        except ValueError as error:
            print(f"{sender}: ignored {len(packet)} bytes: {error}", flush=True)
            return
        boot, expected, lost = self.senders.get(sender, (None, 0, 0))
        number = header["number"]
        if boot != header["boot"]:
            self.event(f"{sender}: " + ("first packet since this program started" if boot is None else "new start of the board"))
            expected, lost = number, 0
        elif number < expected:  # late or repeated: rare, and the lines carry their own time
            expected = number
        if number > expected:
            self.event(f"{sender}: {number - expected} packets missing before packet {number}")
        if header["lost"] > lost:
            self.event(f"{sender}: the board had to drop {header['lost'] - lost} frames")
        self.senders[sender] = (header["boot"], number + 1, header["lost"])
        # Without a clock on the board, the last frame counts as just received.
        start = header["unix_at_start"] or (int(now * 1e6) - frames[-1][0] if frames else 0)
        self.files.write(now, "".join(line(header["bus"], start + frame[0], *frame[1:]) for frame in frames))
        self.frames += len(frames)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--bind", required=True, help="the server's address inside the tunnel")
    parser.add_argument("--port", type=int, default=5577)
    parser.add_argument("--dir", required=True)
    parser.add_argument("--keep-gb", type=float, default=20)
    args = parser.parse_args()
    if args.bind in ("0.0.0.0", "", "::"):
        sys.exit("Bind to the address inside the tunnel: anyone who reaches the port can write to the log.")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    os.umask(0o022)
    log = Log(Files(args.dir, args.keep_gb * 1e9))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as link:
        link.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20)
        link.bind((args.bind, args.port))
        link.settimeout(1)
        print(f"Listening on {args.bind}:{args.port}, writing to {args.dir}", flush=True)
        flushed = reported = time.monotonic()
        try:
            while True:
                try:
                    packet, (sender, _) = link.recvfrom(2048)
                    log.receive(packet, sender, time.time())
                except socket.timeout:
                    pass
                now = time.monotonic()
                if now - flushed >= 1:
                    log.files.flush()
                    flushed = now
                if now - reported >= 600:
                    if log.frames:
                        print(f"{log.frames} frames in the last ten minutes", flush=True)
                    log.frames, reported = 0, now
        finally:
            log.files.close()


if __name__ == "__main__":
    main()
