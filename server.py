#!/usr/bin/env python3
import os
import platform
import subprocess
import sys
import requests
from requests.auth import HTTPBasicAuth
from fastmcp import FastMCP

requests.packages.urllib3.disable_warnings()   # lab certs; do NOT do this in prod

mcp = FastMCP("network-readonly")

# Edit with device IPs, ensure restconf is enabled.
INVENTORY = {
    "RTR01": {"host": "192.168.0.168", "port": 443},
    "RTR02": {"host": "192.168.0.50",  "port": 443},
    "RTR03": {"host": "192.168.0.113", "port": 443},
    "RTR04": {"host": "192.168.0.41",  "port": 443},
}

USER = "admin"

def _resolve_password() -> str | None:

    """ Try keyring, fallback to env variables """
    try:
        import keyring
        pw = keyring.get_password("IOS-XE", USER)
        if pw:
            return pw
        print("keyring returned no password for IOS-XE/admin", file=sys.stderr)
    except Exception as e:
        print(f"keyring unavailable ({e}); falling back to NET_PASS", file=sys.stderr)
    return os.environ.get("NET_PASS")

PASS = _resolve_password()
if PASS is None:
    # Don't abort import -- let ping tools still work. RESTCONF tools will
    # report the auth problem themselves.
    print("WARNING: no password from keyring or NET_PASS; "
          "RESTCONF tools will fail auth.", file=sys.stderr)


def _restconf_get(device: str, path: str) -> dict:
    if PASS is None:
        raise RuntimeError("no password configured (set keyring IOS-XE/admin or NET_PASS)")
    if device not in INVENTORY:
        raise ValueError(f"unknown device {device!r}; allowed: {list(INVENTORY)}")
    d = INVENTORY[device]
    url = f"https://{d['host']}:{d['port']}/restconf/data/{path}"
    r = requests.get(
        url,
        auth=HTTPBasicAuth(USER, PASS),
        headers={"Accept": "application/yang-data+json"},
        verify=False,
        timeout=10,
    )
    r.raise_for_status()
    return r.json()


def _ping_ip(ip: str, count: int = 2) -> bool:
    if platform.system().lower().startswith("win"):
        cmd = ["ping", "-n", str(count), "-w", "1000", ip]
    else:
        cmd = ["ping", "-c", str(count), "-W", "1", ip]
    return subprocess.run(
        cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    ).returncode == 0


@mcp.tool()
def list_devices() -> list[str]:
    """Return the names of devices this server can query."""

    return list(INVENTORY)


@mcp.tool()
def ping_test() -> list[dict]:
    """Ping every device in the inventory and report which are up or down."""

    return [
        {"device": name, "ip": d["host"],
         "status": "up" if _ping_ip(d["host"]) else "down"}
        for name, d in INVENTORY.items()
    ]


@mcp.tool()
def ping_test_table() -> str:
    """Ping every device and return the results as a formatted text table."""

    rows, up = [], 0
    for name, d in INVENTORY.items():
        ok = _ping_ip(d["host"])
        up += ok
        rows.append((name, d["host"], "UP" if ok else "DOWN"))
    lines = [f"{'DEVICE':<8}{'IP':<16}RESULT", "-" * 32]
    lines += [f"{n:<8}{ip:<16}{s}" for n, ip, s in rows]
    lines += ["-" * 32, f"{up}/{len(rows)} up, {len(rows) - up} down"]
    return "\n".join(lines)


@mcp.tool()
def ping_device(device: str) -> dict:
    """Ping a single device by inventory name (e.g. 'RTR01')."""

    if device not in INVENTORY:
        return {"error": f"unknown device {device!r}; allowed: {list(INVENTORY)}"}
    d = INVENTORY[device]
    return {"device": device, "ip": d["host"],
            "status": "up" if _ping_ip(d["host"]) else "down"}


@mcp.tool()
def get_interface_status(device: str) -> list[dict]:
    """Return oper status for every interface on a device (RESTCONF, IOS-XE only)."""

    try:
        data = _restconf_get(device, "ietf-interfaces:interfaces-state")
    except (requests.HTTPError, ValueError, RuntimeError) as e:
        return [{"error": str(e)}]
    ifaces = data.get("ietf-interfaces:interfaces-state", {}).get("interface", [])
    return [
        {"name": i.get("name"), "oper_status": i.get("oper-status"),
         "speed": i.get("speed")}
        for i in ifaces
    ]


@mcp.tool()
def get_ip_addresses(device: str) -> list[dict]:
    """Return the IPv4 address on each interface of a device (RESTCONF, IOS-XE only)."""

    try:
        data = _restconf_get(device, "ietf-interfaces:interfaces")
    except (requests.HTTPError, ValueError, RuntimeError) as e:
        return [{"error": str(e)}]
    ifaces = data.get("ietf-interfaces:interfaces", {}).get("interface", [])
    return [
        {"name": i.get("name"),
         "ipv4": (i.get("ietf-ip:ipv4", {}).get("address", [{}]) or [{}])[0].get("ip")}
        for i in ifaces
    ]


if __name__ == "__main__":
    mcp.run()   # stdio transport by default
