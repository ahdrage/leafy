#!/usr/bin/env python3
"""Build, sign and install Leafy firmware, over USB or over Wi-Fi, and read its log.

    python leafy.py keygen              make the signing key (once, kept outside the repository)
    python leafy.py usb --port COM9     build, sign and flash over USB (first time, and as a way back)
    python leafy.py update              build, sign, send over Wi-Fi, wait for restart, confirm
    python leafy.py status              what is running, and whether an update may start
    python leafy.py log --follow        the board's log over Wi-Fi
    python leafy.py network --port COM9         store network.json (Wi-Fi and WireGuard) on the board, over USB
    python leafy.py network --port COM9 --list  show what is stored, without passwords and keys
    python leafy.py wg-key              make the board's WireGuard key in network.json, show the public one

Run it with the Python that has PlatformIO and esptool installed. The board's address comes from
--host or LEAFY_HOST; without them leafy.local, leaf-heat and the tunnel address in network.json are tried. The control key is read from
include/settings.hpp and is never printed. The signing key is ~/.leafy/ota_signing_key.pem, or LEAFY_SIGNING_KEY.

A new version that crashes, or that this script cannot reach and confirm within five minutes, is
replaced by the previous one by the board itself. USB flashing always works, whatever is installed.
"""
import argparse
import base64
import http.client
import ipaddress
import json
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KEY = Path(os.environ.get("LEAFY_SIGNING_KEY", Path.home() / ".leafy" / "ota_signing_key.pem"))
PARTITION_TABLE = 0x8000
HOSTS = ("leafy.local", "leaf-heat")
NETWORK = ROOT / "network.json"
EXAMPLE = ROOT / "network.example.json"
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


def tunnel_address():
    """The board's address in the WireGuard tunnel, as a list, if network.json has one."""
    try:
        return [json.loads(NETWORK.read_text(encoding="utf-8-sig"))["wireguard"]["address"].split("/")[0]]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


class Board:
    def __init__(self, host):
        self.hosts = [host] if host else [*HOSTS, *tunnel_address()]
        self.address = None
        self.headers = {"X-Leaf-Key": control_key()}

    def connect(self, timeout):
        """The address is looked up once and again after a failure: the board may change network."""
        for host in () if self.address else self.hosts:
            try:
                self.address = socket.getaddrinfo(host, 80, socket.AF_INET, socket.SOCK_STREAM)[0][4][0]
                break
            except OSError:
                continue
        if not self.address:
            raise OSError(f"no answer to the name {' or '.join(self.hosts)}. Is this computer on the same "
                          "network? --host ADDRESS also works.")
        return http.client.HTTPConnection(self.address, timeout=timeout)

    def request(self, method, path, body=None, timeout=10):
        connection = self.connect(timeout)
        try:
            connection.request(method, path, body=body, headers=self.headers)
            response = connection.getresponse()
            return response.status, response.read().decode("utf-8", "replace"), response.headers
        except OSError:
            self.address = None
            self.hosts.append(self.hosts.pop(0))  # try the next way in: the board may have changed network
            raise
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
        connection = self.connect(timeout=30)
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
            if now["sha"] == sha and now["pending"]:
                status, text, _ = board.request("POST", "/api/ota/confirm")
                if status != 200:
                    sys.exit(f"{status}: {text}")
                now = board.info(timeout=4)
        except (OSError, http.client.HTTPException, ValueError):  # not back yet, or a slow network
            continue
        if now["sha"] == sha:
            show(now)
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


def load_json(path):
    if not path.is_file():
        sys.exit(f"{path} does not exist. Copy network.example.json to network.json and fill it in.")
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as error:
        sys.exit(f"{path.name}, line {error.lineno}: {error.msg}")


def read_network(path):
    """The file as the board wants it. Problems are reported without showing any password or key."""
    content, example = load_json(path), load_json(EXAMPLE)
    unknown = set(content) - set(example) if isinstance(content, dict) else {"a list"}
    if unknown or not isinstance(content.get("wifi"), list):
        sys.exit(f'{path.name} must have "wifi" and may have "wireguard", like network.example.json.'
                 + (f" Found: {', '.join(sorted(unknown))}." if unknown else ""))
    entries = content["wifi"]
    if len(entries) > 8:
        sys.exit("At most 8 Wi-Fi networks.")
    unfilled = {entry["password"] for entry in example["wifi"]}
    networks, seen = [], set()
    for number, entry in enumerate(entries, 1):
        name, password = (entry.get("ssid"), entry.get("password")) if isinstance(entry, dict) else (None, None)
        if not isinstance(name, str) or not isinstance(password, str):
            sys.exit(f"Network {number}: needs \"ssid\" and \"password\".")
        if not 1 <= len(name.encode()) <= 32 or "\0" in name + password:
            sys.exit(f"Network {number}: the name must be 1 to 32 bytes.")
        if not 8 <= len(password.encode()) <= 64:
            sys.exit(f"Network {number} ({name}): the password must be 8 to 64 characters. Open networks are not supported.")
        if password in unfilled:
            sys.exit(f"Network {number} ({name}): still has the password from the example file.")
        if name in seen:
            sys.exit(f"Network {number} ({name}): listed twice.")
        seen.add(name)
        networks.append({"ssid": name, "password": password})
    tunnel = content.get("wireguard")
    if tunnel is not None:
        check_tunnel(tunnel, example["wireguard"])
    log = content.get("can_log") or ""
    if log:
        if tunnel is None:
            sys.exit("can_log needs wireguard: the frames only go through the tunnel.")
        try:
            host, port = log.rsplit(":", 1)
            inside = any(ipaddress.IPv4Address(host) in ipaddress.IPv4Interface(text).network for text in tunnel["allowed_ips"])
            usable = 0 < int(port) < 65536
        except (AttributeError, ValueError):
            sys.exit('can_log must look like "10.0.0.1:5577", with an address and not a name.')
        if not inside or not usable:
            sys.exit(f"can_log: {log} is not reachable. The address must be within allowed_ips.")
    return {"wifi": networks, "wireguard": tunnel, "can_log": log}


def check_tunnel(tunnel, example):
    if not isinstance(tunnel, dict) or set(tunnel) - set(example):
        sys.exit(f"wireguard: use only {', '.join(example)}. Remove the whole section to do without a tunnel.")
    for name in ("private_key", "public_key", "preshared_key"):
        key = tunnel.get(name)
        if name == "preshared_key" and not key:
            continue
        try:
            usable = len(base64.b64decode(key, validate=True)) == 32
        except (TypeError, ValueError):
            usable = False
        if not usable:
            sys.exit(f"wireguard: {name} is not a WireGuard key."
                     + (" Make one with: leafy.py wg-key" if name == "private_key" else ""))
    if public_key(tunnel["private_key"]) == tunnel["public_key"]:
        sys.exit("wireguard: public_key belongs to private_key. It must be the server's public key.")
    if tunnel.get("endpoint") == example["endpoint"]:
        sys.exit("wireguard: endpoint is still the one from the example file.")
    try:
        own = ipaddress.IPv4Interface(tunnel.get("address"))
        ranges = [ipaddress.IPv4Interface(text).network for text in tunnel.get("allowed_ips")]
    except (TypeError, ValueError) as error:
        sys.exit(f"wireguard: address or allowed_ips: {error}. Only IPv4 is supported.")
    print(f"Tunnel address {own}; reachable from {', '.join(map(str, ranges))}")


def public_key(private):
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
    return base64.b64encode(X25519PrivateKey.from_private_bytes(base64.b64decode(private)).public_key()
                            .public_bytes_raw()).decode()


def wg_key(args):
    """Fills in private_key where the example text still stands. An existing key is kept."""
    path = Path(args.file)
    tunnel, placeholder = load_json(path).get("wireguard"), load_json(EXAMPLE)["wireguard"]["private_key"]
    if not isinstance(tunnel, dict) or not isinstance(tunnel.get("private_key"), str):
        sys.exit(f'{path.name} has no "wireguard" section with "private_key". Copy it from network.example.json.')
    if tunnel["private_key"] in ("", placeholder):
        tunnel["private_key"] = base64.b64encode(os.urandom(32)).decode()
        text = path.read_bytes().decode("utf-8-sig")  # keeps the line endings
        text, changed = re.subn(r'("private_key"\s*:\s*)"[^"]*"', lambda m: f'{m[1]}"{tunnel["private_key"]}"', text)
        if changed != 1:
            sys.exit(f"Could not place the key in {path.name}. Nothing was changed.")
        path.write_bytes(text.encode("utf-8"))
        print(f"Made a new private key in {path.name}. Do not share it.")
    try:
        shown = public_key(tunnel["private_key"])
    except ValueError:
        sys.exit("private_key is not a WireGuard key.")
    address = str(tunnel.get("address", "")).split("/")[0]
    print("Add this at the end of the server's WireGuard file, usually /etc/wireguard/wg0.conf:\n\n"
          f"[Peer]\nPublicKey = {shown}\nAllowedIPs = {address}/32\n\n"
          "Then use it without disconnecting the others:\n\n"
          "sudo bash -c 'wg syncconf wg0 <(wg-quick strip wg0)'")


def ask_over_usb(port, command):
    """Sends one line and returns the board's answer. Never prints what was sent."""
    import serial
    link = serial.Serial()
    link.port, link.baudrate, link.timeout, link.write_timeout = port, 115200, 0.5, 3
    link.dtr = link.rts = False  # otherwise opening the port can restart the board
    try:
        link.open()
        with link:
            for _ in range(3):
                link.reset_input_buffer()
                link.write(b"\n" + command.encode() + b"\n")
                deadline = time.time() + 4
                while time.time() < deadline:
                    line = link.readline().decode("utf-8", "replace").strip()
                    if line.startswith("LEAFY {"):
                        try:
                            return json.loads(line[6:])
                        except json.JSONDecodeError:  # a log line came in between
                            break
    except serial.SerialException as error:
        sys.exit(f"{port}: {error}")
    sys.exit(f"No answer on {port}. Is it the board's own USB port, and is the firmware up to date? "
             "If not, run: leafy.py usb")


def network(args):
    if args.list:
        answer = ask_over_usb(args.port, "LEAFY network list")
    else:
        content = read_network(Path(args.file))
        answer = ask_over_usb(args.port, "LEAFY network set " + json.dumps(content, ensure_ascii=False, separators=(",", ":")))
        if answer["ok"] and (answer["networks"] != [n["ssid"] for n in content["wifi"]]
                             or ("wireguard" in answer) != (content["wireguard"] is not None)):
            sys.exit("The board did not store the same settings. Try again.")
    if not answer["ok"]:
        sys.exit(f"Not stored: {answer['error']}")
    if not answer["readable"]:
        print("What was stored is damaged and not in use. Store it again.")
    for number, name in enumerate(answer["networks"], 1):
        print(f"  {number}. {name}")
    if answer["builtIn"] and answer["builtIn"] not in answer["networks"]:
        print(f"  {len(answer['networks']) + 1}. {answer['builtIn']} (built into the firmware)")
    tunnel = answer.get("wireguard")
    if not args.list:
        print("Stored. The board starts using it now." + (" Check the tunnel with --list." if tunnel else " No tunnel."))
        return
    if answer["connected"]:
        print(f"Wi-Fi: connected to {answer['connected']}, address {answer['address']}")
    else:
        print("Wi-Fi: not connected right now")
    print(f"WireGuard: {tunnel['state']} ({tunnel['address']} to {tunnel['endpoint']})" if tunnel else "WireGuard: off")
    print(f"CAN log: {answer['canLog']}")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", default=os.environ.get("LEAFY_HOST"), help="board address")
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
    command = commands.add_parser("wg-key")
    command.add_argument("--file", default=NETWORK, help="default network.json next to this script")
    command.set_defaults(run=wg_key)
    command = commands.add_parser("network")
    command.add_argument("--port", required=True)
    command.add_argument("--file", default=NETWORK, help="default network.json next to this script")
    command.add_argument("--list", action="store_true", help="only show what is stored")
    command.set_defaults(run=network)
    args = parser.parse_args()
    try:
        args.run(args)
    except KeyboardInterrupt:
        pass
    except OSError as error:
        sys.exit(f"Not reachable: {error}")


if __name__ == "__main__":
    main()
