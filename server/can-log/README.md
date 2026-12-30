# CAN log receiver

Writes the CAN frames Leafy sends through WireGuard to files. Python 3.8 or newer, no packages. How to turn it on in the board: [firmware README](../../firmware/leaf-heat/README.md#can-log-on-a-server).

## Install

On the WireGuard server. `10.0.0.1` in `leafy-can-log.service` is the server's own address in the tunnel; change it if yours is different.

```sh
sudo useradd --system --no-create-home --shell /usr/sbin/nologin leafy-can
sudo install -D -m 644 can_log.py /opt/leafy-can-log/can_log.py
sudo install -m 644 leafy-can-log.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now leafy-can-log
```

The firewall must let UDP port 5577 in **from the tunnel only**. There is no key: whoever reaches the port can write to the log.

## Files

In `/var/log/leafy-can`:

- `can-2026-12-30_18.log`: one file an hour, UTC, in the format of `candump -L`. SavvyCAN, can-utils and python-can read it. `can0` is EV-CAN, `can1` is Car-CAN.
- `can-....log.gz`: finished hours. The oldest are deleted when the folder exceeds 20 GB (`--keep-gb`).
- `events.log`: restarts of the board, and what was lost.

Watch it live:

```sh
tail -F /var/log/leafy-can/can-$(date -u +%Y-%m-%d_%H).log
```

Test: `python3 test_can_log.py`
