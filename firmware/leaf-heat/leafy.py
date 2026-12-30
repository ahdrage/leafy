#!/usr/bin/env python3
"""Build, sign and install Leafy firmware, over USB or over Wi-Fi, and read its log.

    python leafy.py keygen              make the signing key (once, kept outside the repository)
    python leafy.py usb --port COM9     build, sign and flash over USB (first time, and as a way back)
    python leafy.py update              build, sign, send over Wi-Fi, wait for restart, confirm
    python leafy.py status              what is running, and whether an update may start
    python leafy.py log --follow        the board's log over Wi-Fi

Run it with the Python that has PlatformIO and esptool installed. The board's address comes from
--host or LEAFY_HOST (default leaf-heat). The control key is read from include/settings.hpp and is
never printed. The signing key is ~/.leafy/ota_signing_key.pem, or LEAFY_SIGNING_KEY.

A new version that crashes, or that this script cannot reach and confirm within five minutes, is
replaced by the previous one by the board itself. USB flashing always works, whatever is installed.
"""
import argparse
import http.client
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KEY = Path(os.environ.get("LEAFY_SIGNING_KEY", Path.home() / ".leafy" / "ota_signing_key.pem"))
PARTITION_TABLE = 0x8000
SHA_OFFSET = 32 + 144  # image and segment header, then app_elf_sha256 in esp_app_desc_t


def run(*command, quiet=False):
    result = subprocess.run([str(c) for c in command], text=True, encoding="utf-8", errors="replace",
                            stdout=subprocess.PIPE if quiet else None, stderr=subprocess.STDOUT if quiet else None)
    if result.returncode:
        if quiet:
            print("\n".join(result.stdout.splitlines()[-40:]))
        sys.exit(f"Failed: {Path(str(command[0])).name} {' '.join(str(c) for c in command[1:4])} ...")


def control_key():
    text = (ROOT / "include" / "settings.hpp").read_text(encoding="utf-8")
    match = re.search(r'^\s*#define\s+LEAF_CONTROL_KEY\s+"([^"]*)"', text, re.M)
    if not match or len(match[1]) < 12:
        sys.exit("LEAF_CONTROL_KEY in include/settings.hpp must have at least 12 characters.")
    return match[1]


class Board:
    def __init__(self, host):
        self.host = host
        self.headers = {"X-Leaf-Key": control_key()}

    def request(self, method, path, body=None, timeout=10):
        connection = http.client.HTTPConnection(self.host, timeout=timeout)
        try:
            connection.request(method, path, body=body, headers=self.headers)
            response = connection.getresponse()
            return response.status, response.read().decode("utf-8", "replace"), response.headers
        finally:
            connection.close()

    def info(self, timeout=10):
        status, text, _ = self.request("GET", "/api/ota", timeout=timeout)
        if status == 404:
            sys.exit("The running firmware has no Wi-Fi update support. Flash it over USB once.")
        if status != 200:
            sys.exit(f"{status}: {text}")
        return json.loads(text)

    def send(self, image):
        """Sends the file with progress. Returns (status, text)."""
        connection = http.client.HTTPConnection(self.host, timeout=30)
        try:
            connection.putrequest("POST", "/api/ota")
            for name, value in {**self.headers, "Content-Type": "application/octet-stream",
                                "Content-Length": str(len(image))}.items():
                connection.putheader(name, value)
            connection.endheaders()
            broken, shown = None, -1
            for start in range(0, len(image), 4096):
                try:
                    connection.send(image[start:start + 4096])
                except OSError as error:  # the board may answer and hang up before it has everything
                    broken = error
                    break
                percent = min(100, (start + 4096) * 100 // len(image))
                if percent // 10 != shown:
                    shown = percent // 10
                    print(f"  sent {percent} %", flush=True)
            try:
                response = connection.getresponse()
                return response.status, response.read().decode("utf-8", "replace")
            except OSError as error:
                return 0, f"No answer from the board ({broken or error})."
        finally:
            connection.close()


def build(env):
    print(f"Building {env} ...", flush=True)
    run(sys.executable, "-m", "platformio", "run", "-d", ROOT, "-e", env, quiet=True)
    return ROOT / ".pio" / "build" / env


def sign(source, target):
    if not KEY.is_file():
        sys.exit(f"No signing key at {KEY}. Run: leafy.py keygen")
    run(sys.executable, "-m", "espsecure", "sign-data", "--version", "2", "--keyfile", KEY,
        "--output", target, source, quiet=True)
    return target


def image_sha(image):
    return image[SHA_OFFSET:SHA_OFFSET + 32].hex()


def partitions(table):
    """{label: offset} from a binary ESP-IDF partition table."""
    data, found = table.read_bytes(), {}
    for start in range(0, len(data), 32):
        entry = data[start:start + 32]
        if entry[:2] != b"\xaa\x50":
            break
        found[entry[12:28].rstrip(b"\0").decode()] = int.from_bytes(entry[4:8], "little")
    return found


def show(info):
    state = "UNCONFIRMED, %d s left" % info["confirmSeconds"] if info["pending"] else "confirmed"
    print(f"Running {info['sha'][:12]} in {info['slot']} ({state}), "
          f"{info['board']}, signed: {info['signed']}, up {info['uptimeMs'] / 1000:.0f} s, "
          f"reset reason {info['resetReason']}")
    print("Update: " + (f"blocked - {info['blocked']}" if info["blocked"] else "may start"))


def keygen(_):
    if KEY.exists():
        sys.exit(f"{KEY} already exists. It is not replaced: boards signed with it accept no other key over Wi-Fi.")
    KEY.parent.mkdir(parents=True, exist_ok=True)
    run(sys.executable, "-m", "espsecure", "generate-signing-key", "--version", "2", "--scheme", "rsa3072", KEY, quiet=True)
    print(f"Made {KEY}. Keep a copy somewhere safe and never commit it.")


def usb(args):
    out = build(args.env)
    signed = sign(out / "firmware.bin", out / "firmware.signed.bin")
    where = partitions(out / "partitions.bin")
    print(f"Flashing {image_sha(signed.read_bytes())[:12]} to {args.port} ...", flush=True)
    # ota_data_initial.bin makes the board start slot ota_0, whatever ran before.
    run(sys.executable, "-m", "esptool", "--chip", "esp32c3", "--port", args.port, "--baud", "460800",
        "write-flash", "0x0", out / "bootloader.bin", hex(PARTITION_TABLE), out / "partitions.bin",
        hex(where["otadata"]), out / "ota_data_initial.bin", hex(where["ota_0"]), signed)


def update(args):
    board = Board(args.host)
    before = board.info()
    show(before)
    if before["blocked"]:
        sys.exit(1)
    if before["board"] != args.env:
        sys.exit(f"The board runs {before['board']}, not {args.env}. Nothing was sent.")
    if args.image:
        path = Path(args.image)
    else:
        out = build(args.env)
        path = sign(out / "firmware.bin", out / "firmware.signed.bin")
    image = path.read_bytes()
    sha = image_sha(image)
    if sha == before["sha"]:
        sys.exit("That version is already running.")
    print(f"Sending {sha[:12]}, {len(image) / 1024:.0f} kB ...", flush=True)
    started = time.time()
    status, text = board.send(image)
    print(f"  {status}: {text} ({time.time() - started:.0f} s)")
    if status != 200:
        sys.exit("Not updated. The board keeps running the version it had.")
    if args.no_confirm:
        return print("Not confirming, as asked. The board goes back by itself.")
    deadline = time.time() + 120
    while time.time() < deadline:
        time.sleep(2)
        try:
            now = board.info(timeout=4)
        except (OSError, http.client.HTTPException, ValueError):
            continue
        if now["sha"] == sha:
            status, text, _ = board.request("POST", "/api/ota/confirm")
            if status != 200:
                sys.exit(f"{status}: {text}")
            show(board.info())
            return print("Updated and confirmed.")
        if now["uptimeMs"] < (time.time() - started) * 1000:
            show(now)
            sys.exit("The new version did not survive its start. The board went back to the previous one. See: leafy.py log")
    sys.exit("No contact with the new version. If it stays that way, the board goes back by itself within five minutes.")


def log(args):
    board, position = Board(args.host), 0
    while True:
        try:
            status, text, headers = board.request("GET", f"/api/log?from={position}")
            if status != 200:
                sys.exit(f"{status}: {text}")
            position = int(headers["X-Log-Next"])
            print(text, end="", flush=True)
        except (OSError, http.client.HTTPException) as error:
            if not args.follow:
                sys.exit(f"Not reachable: {error}")
        if not args.follow:
            return
        time.sleep(1.5)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", default=os.environ.get("LEAFY_HOST", "leaf-heat"), help="board address")
    parser.add_argument("--env", default="leaf_rev_g", help="PlatformIO environment")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("keygen").set_defaults(run=keygen)
    command = commands.add_parser("usb")
    command.add_argument("--port", required=True)
    command.set_defaults(run=usb)
    command = commands.add_parser("update")
    command.add_argument("--image", help="send this signed file instead of building")
    command.add_argument("--no-confirm", action="store_true", help="bench test of the automatic return")
    command.set_defaults(run=update)
    commands.add_parser("status").set_defaults(run=lambda a: show(Board(a.host).info()))
    command = commands.add_parser("log")
    command.add_argument("--follow", action="store_true")
    command.set_defaults(run=log)
    args = parser.parse_args()
    try:
        args.run(args)
    except KeyboardInterrupt:
        pass
    except OSError as error:
        sys.exit(f"{args.host}: {error}")


if __name__ == "__main__":
    main()
