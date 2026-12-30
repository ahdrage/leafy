#!/usr/bin/env python3
"""python3 test_can_log.py: the packet format, the files, gaps and the size limit."""
import gzip
import tempfile
import unittest
from pathlib import Path

import can_log

SOURCE = Path(__file__).resolve().parents[2] / "firmware/leaf-heat/tests/can_log_test.cpp"


def packet(number=0, boot=1, lost=0, unix=1793000000000000, frames=((0, 0x55B, b"\x7d"),)):
    body = b"".join(can_log.FRAME.pack(after, ident, len(data)) + data for after, ident, data in frames)
    return can_log.HEADER.pack(b"LCAN", 1, 0, len(frames), boot, number, lost, unix, 1000000) + body


class Test(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.files = can_log.Files(self.folder.name, 1e9)
        self.log = can_log.Log(self.files)

    def tearDown(self):
        self.files.close()
        with self.files.tidying:
            self.folder.cleanup()

    def text(self, name):
        self.files.flush()
        return (Path(self.folder.name) / name).read_text()

    def test_reads_what_the_firmware_makes(self):
        block = SOURCE.read_text().split("PACKET[]=")[1].split(";")[0]
        header, frames = can_log.decode(bytes.fromhex("".join(block.split('"')[1::2])))
        self.assertEqual(header, dict(bus=1, boot=0x01020304, number=7, lost=5, unix_at_start=1793000000000000, first=1000000))
        lines = [can_log.line(header["bus"], header["unix_at_start"] + f[0], *f[1:]) for f in frames]
        self.assertEqual(lines, ["(1793000001.000000) can1 55B#7D00000000000001\n",
                                 "(1793000001.001500) can1 18F1DAD8#0102\n", "(1793000001.010000) can1 200#R8\n"])

    def test_refuses_anything_else(self):
        good = packet()
        for bad in (b"", b"x" * 100, good[:-1], good + b"x", b"LCAN\x02" + good[5:], good[:42] + b"\x09" + good[43:]):
            with self.assertRaises(ValueError):
                can_log.decode(bad)

    def test_notes_gaps_drops_and_restarts(self):
        for p in (packet(0), packet(1), packet(4), packet(5, lost=9), packet(0, boot=2)):
            self.log.receive(p, "10.0.0.9", 1793000000)
        events = self.text("events.log")
        self.assertEqual((events.count("first packet"), events.count("new start")), (1, 1))
        self.assertIn("2 packets missing before packet 4", events)
        self.assertIn("drop 9 frames", events)
        self.assertEqual(events.count("\n"), 4)

    def test_board_without_a_clock_gets_the_servers_time(self):
        self.log.receive(packet(unix=0, frames=((0, 1, b""), (100, 2, b""))), "a", 1793000000)
        self.assertEqual(self.text(Path(self.files.file.name).name).split()[0], "(1792999999.999000)")

    def test_compresses_finished_hours_and_limits_the_size(self):
        self.log.receive(packet(0), "a", 1793000000)
        self.log.receive(packet(1), "a", 1793003600)
        self.files.tidy(self.files.file.name)
        names = sorted(p.name for p in Path(self.folder.name).glob("can-*"))
        self.assertEqual([n.endswith(".gz") for n in names], [True, False])
        with gzip.open(Path(self.folder.name) / names[0], "rt") as file:
            self.assertIn("55B#7D", file.read())
        (Path(self.folder.name) / "can-notes.log").write_text("the user's own")
        self.files.keep = 1
        self.files.tidy(self.files.file.name)
        self.assertEqual(sorted(p.name for p in Path(self.folder.name).glob("can-*")), sorted([names[1], "can-notes.log"]))


if __name__ == "__main__":
    unittest.main()
