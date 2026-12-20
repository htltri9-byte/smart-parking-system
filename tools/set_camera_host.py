"""Do IP dien thoai chay IP Webcam va in lenh chay camera-service.

Hotspot dien thoai cap IP moi moi lan bat, nen IP dien thoai thay doi. Script nay
quet mang LAN (cong 8080) de tim luong MJPEG, roi in lenh chay camera-service cho ban.

Chay:
    python tools/set_camera_host.py                    # do IP, in lenh
    python tools/set_camera_host.py --ip 10.248.13.245 # kiem tra IP cu the
    python tools/set_camera_host.py --flip hv          # chon chieu xoay anh
    python tools/set_camera_host.py --run              # do IP va chay camera-service
    python tools/set_camera_host.py --write-launcher   # ghi file chay nhanh

Thoat ma:
    0  tim thay luong va in lenh
    1  khong tim thay luong / khong chay duoc
    130 nguoi dung dung (Ctrl+C)
"""
from __future__ import annotations

import argparse
import socket
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.request import urlopen
from urllib.error import URLError, HTTPError

ROOT = Path(__file__).resolve().parent.parent
CAPTURE = ROOT / "camera-service"
VENV_PY = (
    CAPTURE / ".venv" / "Scripts" / "python.exe"
    if sys.platform == "win32"
    else CAPTURE / ".venv" / "bin" / "python"
)
PORT = 8080
PATH = "/video"
TIMEOUT = 1.0


def read_ipconfig() -> str:
    try:
        return subprocess.run(
            ["ipconfig"], capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=20,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def wifi_subnet_and_gateway() -> tuple[str | None, str | None]:
    """Tra ve (subnet /24 cua Wi-Fi, gateway). Dung ipconfig."""
    import re

    name = ""
    addresses: list[str] = []
    gateway: str | None = None
    adapters: list[tuple[str, list[str], str | None]] = []

    def flush() -> None:
        if name and addresses:
            adapters.append((name, addresses, gateway))

    for raw in read_ipconfig().splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        if not line.startswith(" ") and line.endswith(":"):
            flush()
            name = line[:-1].strip()
            addresses, gateway = [], None
            continue
        if "IPv4" in line:
            m = __import__("re").search(r"(\d+\.\d+\.\d+\.\d+)", line)
            if m and "Autoconfiguration" not in line:
                addresses.append(m.group(1))
        elif "Gateway" in line:
            m = __import__("re").search(r"(\d+\.\d+\.\d+\.\d+)", line)
            if m:
                gateway = m.group(1)
    flush()

    # Uu tien adapter Wi-Fi co gateway.
    best = None
    for n, addrs, gw in adapters:
        if "wi-fi" in n.lower() or "wlan" in n.lower() or "wireless" in n.lower():
            if gw:
                best = (addrs[0], gw)
                break
    if best is None:
        for n, addrs, gw in adapters:
            if gw and not any(x in n.lower() for x in ("virtual", "docker", "wsl", "veth", "tailscale", "zerotier")):
                best = (addrs[0], gw)
                break
    if best is None:
        return None, None
    ip, gw = best
    parts = ip.split(".")
    return ".".join(parts[:3]) + ".0/24", gw


def test_stream(ip: str) -> str | None:
    """Thu mo luong MJPEG. Tra ve URL neu OK, None neu khong."""
    url = f"http://{ip}:{PORT}{PATH}"
    try:
        with urlopen(url, timeout=TIMEOUT) as resp:
            if resp.status != 200:
                return None
            ctype = resp.headers.get("Content-Type", "")
            # Doc mot vai byte de chac chan server dang gui frame.
            data = resp.read(64)
            if not data:
                return None
            if "multipart" in ctype.lower() or b"--" in data or b"Content-Type" in data:
                return url
            return url
    except (URLError, HTTPError, TimeoutError, socket.timeout, OSError):
        return None


def scan_subnet(subnet: str, concurrency: int = 64) -> list[str]:
    """Quet subnet /24 tim IP co cong 8080 mo."""
    base = subnet.split("/")[0].rsplit(".", 1)[0]
    ips = [f"{base}.{i}" for i in range(1, 255)]
    found: list[str] = []
    lock = threading.Lock()

    def worker(ip: str) -> None:
        url = test_stream(ip)
        if url:
            with lock:
                found.append(ip)

    with ThreadPoolExecutor(max_workers=concurrency) as ex:
        futures = [ex.submit(worker, ip) for ip in ips]
        for f in as_completed(futures):
            pass
    return found


def discover(ip_arg: str | None, scan_timeout: float) -> list[str]:
    if ip_arg:
        url = test_stream(ip_arg)
        return [ip_arg] if url else []

    subnet, gateway = wifi_subnet_and_gateway()
    candidates: list[str] = []
    if gateway:
        candidates.append(gateway)
    # Thu them dia chi thuong gap cua hotspot.
    for extra in ("10.248.13.245", "10.248.13.1", "192.168.43.1", "192.168.1.1"):
        if extra not in candidates:
            candidates.append(extra)

    found: list[str] = []
    for ip in candidates:
        if test_stream(ip):
            found.append(ip)
    if found:
        return found

    if subnet:
        print(f"[quet] quet {subnet} (cong {PORT})...", flush=True)
        found = scan_subnet(subnet)
    return found


def write_launchers(url: str, flip: str) -> None:
    ps = CAPTURE / "start-capture.ps1"
    sh = CAPTURE / "start-capture.sh"
    ps.write_text(
        '$env:CAMERA_SOURCE = "%s"\n$env:CAMERA_FLIP = "%s"\npython app.py\n' % (url, flip),
        encoding="utf-8",
    )
    sh.write_text(
        '#!/usr/bin/env bash\nexport CAMERA_SOURCE="%s"\nexport CAMERA_FLIP="%s"\npython app.py\n' % (url, flip),
        encoding="utf-8",
    )
    print(f"[ghi] {ps}")
    print(f"[ghi] {sh}")


def run_service(url: str, flip: str) -> int:
    python = str(VENV_PY) if VENV_PY.exists() else "python"
    env = dict(__import__("os").environ)
    env["CAMERA_SOURCE"] = url
    env["CAMERA_FLIP"] = flip
    log_path = ROOT / "tools" / "camera-service.log"
    log_file = log_path.open("ab")
    proc = subprocess.Popen(
        [python, "app.py"], cwd=str(CAPTURE), env=env,
        stdout=log_file, stderr=subprocess.STDOUT,
    )
    print(f"[chay] PID {proc.pid}, log: {log_path}")
    print("[chay] dung bang: taskkill /F /PID %d  (Windows) hoac kill %d" % (proc.pid, proc.pid))
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Do IP dien thoai chay IP Webcam va in lenh chay camera-service.",
    )
    parser.add_argument("--ip", default=None, help="kiem tra IP cu the, bo qua buoc do")
    parser.add_argument("--flip", default="none", help="chieu xoay anh: none, h, v, hv, cw, ccw")
    parser.add_argument("--run", action="store_true", help="do IP roi chay camera-service")
    parser.add_argument("--write-launcher", action="store_true", help="ghi file chay nhanh trong camera-service/")
    parser.add_argument("--scan-timeout", type=float, default=1.0, help="thoi gian cho moi IP (giay)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    global TIMEOUT
    args = parse_args(argv)
    TIMEOUT = args.scan_timeout

    found = discover(args.ip, args.scan_timeout)
    if not found:
        print("[loi] khong tim thay luong MJPEG. Kiem tra app IP Webcam da Start server chua.")
        print("      Hoac chi dinh tay: python tools/set_camera_host.py --ip 10.248.13.245")
        return 1

    url = f"http://{found[0]}:{PORT}{PATH}"
    print(f"[tim thay] {url}")
    if len(found) > 1:
        print("[luu y] nhieu IP co luong, dang dung IP dau tien:")
        for ip in found:
            print(f"  - http://{ip}:{PORT}{PATH}")

    print()
    print("Lenh chay (PowerShell):")
    print(f'  $env:CAMERA_SOURCE = "{url}"; $env:CAMERA_FLIP = "{args.flip}"; .\\.venv\\Scripts\\python.exe app.py')
    print("Lenh chay (Git Bash):")
    print(f'  CAMERA_SOURCE="{url}" CAMERA_FLIP="{args.flip}" camera-service/.venv/Scripts/python.exe camera-service/app.py')
    print()
    print(f"Kiem tra: curl http://localhost:8002/health  (flip={args.flip})")

    if args.write_launcher:
        write_launchers(url, args.flip)

    if args.run:
        return run_service(url, args.flip)
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nDa dung.")
        raise SystemExit(130)
