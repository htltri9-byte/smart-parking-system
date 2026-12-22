"""Sửa MQTT_HOST trong config.h của cả 2 board theo IP WiFi hiện tại của laptop.

Lý do: hotspot điện thoại cấp dải IP mới mỗi lần bật, nên IP laptop thay đổi.
Board cần biết IP đó để nối Mosquitto. Script này tự dò IP và sửa file cho bạn.

Chạy:
    python tools/set_mqtt_host.py                  # dò IP, sửa file, hỏi có nạp board không
    python tools/set_mqtt_host.py --dry-run        # chỉ in ra, không sửa
    python tools/set_mqtt_host.py --host 10.5.0.2  # ép IP, không dò
    python tools/set_mqtt_host.py --yes            # không hỏi, nạp luôn cả 2 board

Thoát mã:
    0  xong (file đã đúng hoặc đã sửa)
    1  không dò được IP / không thấy config.h
    130 người dùng dừng
"""
from __future__ import annotations

import argparse
import ipaddress
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

CONFIG_FILES = (
    Path("firmware/gates/include/config.h"),
    Path("firmware/slots/include/config.h"),
)
HOST_LINE = re.compile(r'^(\s*#define\s+MQTT_HOST\s+)"[^"]*"(.*)$')
SKIP_PREFIXES = (
    "vEthernet", "Docker", "WSL", "Loopback", "VirtualBox",
    "VMware", "Bluetooth", "Hyper-V",
    # VPN / mạng ảo: có IP và có gateway nhưng board WiFi không thấy được
    "ZeroTier", "Tailscale", "WireGuard", "OpenVPN", "NordLynx",
    "Proton", "TAP-", "TUN", "Hamachi", "Radmin",
)
WIFI_HINTS = ("Wi-Fi", "WLAN", "Wireless", "WiFi")
SKIP_NETS = (
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),   # APIPA: chưa có mạng
    ipaddress.ip_network("172.16.0.0/12"),    # Docker / WSL
    ipaddress.ip_network("10.0.42.0/24"),     # VirtualBox host-only
)


@dataclass
class Adapter:
    name: str
    addresses: list[str]
    gateway: str | None


def read_ipconfig() -> str:
    """Đọc cấu hình mạng của Windows (ipconfig)."""
    try:
        return subprocess.run(
            ["ipconfig"], capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=20,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def parse_ipconfig(text: str) -> list[Adapter]:
    """Tách ipconfig thành danh sách adapter kèm IPv4 và gateway."""
    adapters: list[Adapter] = []
    name = ""
    addresses: list[str] = []
    gateway: str | None = None

    def flush() -> None:
        if name and addresses:
            adapters.append(Adapter(name, addresses, gateway))

    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        if not line.startswith(" ") and line.endswith(":"):
            flush()
            name = line[:-1].strip()
            addresses, gateway = [], None
            continue
        if "IPv4" in line:
            match = re.search(r"(\d+\.\d+\.\d+\.\d+)", line)
            if match and "Autoconfiguration" not in line:
                addresses.append(match.group(1))
        elif "Default Gateway" in line or "Gateway" in line:
            match = re.search(r"(\d+\.\d+\.\d+\.\d+)", line)
            if match:
                gateway = match.group(1)
    flush()
    return adapters


def usable(adapter: Adapter, address: str) -> bool:
    """Bỏ qua adapter ảo và địa chỉ không dùng được cho LAN."""
    if any(prefix.lower() in adapter.name.lower() for prefix in SKIP_PREFIXES):
        return False
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    if ip.is_loopback or ip.is_link_local:
        return False
    return not any(ip in net for net in SKIP_NETS)


def candidates(adapters: list[Adapter]) -> list[tuple[str, Adapter, bool]]:
    """Trả về (ip, adapter, có gateway) — ưu tiên adapter có gateway."""
    found = []
    for adapter in adapters:
        for address in adapter.addresses:
            if usable(adapter, address):
                found.append((address, adapter, adapter.gateway is not None))
    # Ưu tiên: card WiFi, rồi adapter có gateway. Tailscale/ZeroTier đã bị loại ở trên.
    found.sort(key=lambda item: (not any(h in item[1].name for h in WIFI_HINTS), not item[2]))
    return found


def choose(found: list[tuple[str, Adapter, bool]], force: str | None) -> str | None:
    if force:
        return force
    if not found:
        return None
    if len(found) == 1:
        ip, adapter, has_gw = found[0]
        print(f"[chọn] {ip}  ({adapter.name}, gateway={'có' if has_gw else 'không'})")
        return ip
    print("Thấy nhiều IP. Chọn số:")
    for index, (ip, adapter, has_gw) in enumerate(found, start=1):
        print(f"  {index}. {ip}  ({adapter.name}, gateway={'có' if has_gw else 'không'})")
    try:
        if not sys.stdin.isatty():
            raise EOFError
        answer = input("Số (Enter = 1): ").strip() or "1"
    except EOFError:
        # Chạy trong script/CI: không hỏi được, lấy mục 1 và nói rõ.
        print(f"[tự chọn] {found[0][0]} (không có bàn phím để hỏi; dùng --host để chỉ định)")
        return found[0][0]
    try:
        return found[int(answer) - 1][0]
    except (ValueError, IndexError):
        print("Số không hợp lệ.")
        return None


def patch_config(path: Path, ip: str, dry_run: bool) -> bool | None:
    """Sửa dòng MQTT_HOST. True = có thay đổi, False = đã đúng, None = không sửa được."""
    if not path.exists():
        print(f"[lỗi] không thấy {path} (sao chép từ config.example.h trước)")
        return None
    # newline="" để giữ nguyên kiểu xuống dòng (file gốc dùng CRLF).
    with path.open("r", encoding="utf-8", newline="") as handle:
        old_text = handle.read()
    new_text = old_text
    old_values: list[str] = []
    changed = False
    lines = old_text.splitlines(keepends=True)
    for index, line in enumerate(lines):
        match = HOST_LINE.match(line)
        if not match:
            continue
        old_values.append(line.split('"')[1] if '"' in line else "?")
        newline = "" if line.endswith(("\r", "\n")) else "\n"
        replacement = f'{match.group(1)}"{ip}"{match.group(2)}'
        if line.endswith("\r\n"):
            replacement += "\r\n"
        elif line.endswith("\n"):
            replacement += "\n"
        else:
            replacement += newline
        if replacement != line:
            lines[index] = replacement
            changed = True
    new_text = "".join(lines)
    name = path.as_posix()
    if not old_values:
        print(f"[lỗi] {name}: không có dòng '#define MQTT_HOST'")
        return None
    if not changed:
        print(f"[giữ] {name}: MQTT_HOST đã là {ip}")
        return False
    print(f"[sửa] {name}: {old_values[0]} -> {ip}")
    if dry_run:
        return True
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(new_text)
    return True


def platformio_command() -> list[str]:
    """Tìm lệnh PlatformIO trên máy."""
    if shutil.which("platformio"):
        return ["platformio"]
    for launcher in (["py", "-3.12"], ["python"], ["python3"]):
        try:
            probe = subprocess.run(
                [*launcher, "-m", "platformio", "--version"],
                capture_output=True, timeout=30,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        if probe.returncode == 0:
            return [*launcher, "-m", "platformio"]
    raise SystemExit("Không tìm thấy PlatformIO. Cài: py -3.12 -m pip install platformio")


def upload(project: str) -> int:
    """Nạp firmware cho một board. Cần rút Serial Monitor trước."""
    cmd = [*platformio_command(), "run", "-d", project, "-t", "upload"]
    print("[nạp] " + " ".join(cmd))
    try:
        return subprocess.run(cmd, timeout=600).returncode
    except subprocess.SubprocessError as exc:
        print(f"[lỗi] nạp {project}: {exc}")
        return 1


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Dò IP WiFi của laptop và sửa MQTT_HOST trong config.h của 2 board.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--host", default=None, help="ép IP, bỏ qua bước dò")
    parser.add_argument("--dry-run", action="store_true", help="chỉ in, không ghi file")
    parser.add_argument("--yes", action="store_true", help="không hỏi, nạp lại cả 2 board")
    parser.add_argument("--no-upload", action="store_true", help="chỉ sửa file, không nạp board")
    parser.add_argument(
        "--only", choices=["gates", "slots"], default=None,
        help="chỉ sửa/nạp một board",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    adapters = parse_ipconfig(read_ipconfig())
    found = candidates(adapters)
    ip = choose(found, args.host)
    if not ip:
        print("[lỗi] không dò được IP WiFi. Kiểm tra đã bật hotspot chưa, rồi chạy lại.")
        print("       Hoặc ép tay: python tools/set_mqtt_host.py --host 10.248.13.67")
        return 1
    try:
        ipaddress.ip_address(ip)
    except ValueError:
        print(f"[lỗi] IP không hợp lệ: {ip}")
        return 1
    print(f"[ip] dùng {ip}")

    if found and found[0][2] is False:
        print("[cảnh báo] không adapter nào có gateway — hotspot có thể đang tắt.")
        print("           Board sẽ không nối được WiFi cho tới khi bật hotspot.")

    targets = [path for path in CONFIG_FILES if args.only is None or args.only in path.as_posix()]
    results = [patch_config(path, ip, args.dry_run) for path in targets]
    if any(result is None for result in results):
        return 1
    changed = any(results)
    if args.dry_run:
        print("[xong] dry-run: chưa ghi file")
        return 0

    projects = [path.as_posix().split("/include/")[0] for path in targets]
    if args.no_upload or not changed:
        if not changed:
            print("[xong] file đã đúng, không cần nạp lại board")
        else:
            print("[xong] đã sửa file. Nạp board bằng:")
            for project in projects:
                print(f"  py -3.12 -m platformio run -d {project} -t upload")
        return 0

    if not args.yes:
        answer = input("Nạp lại firmware cho board đã sửa? (y/N): ").strip().lower()
        if answer not in ("y", "yes", "c", "co", "có"):
            print("[xong] chưa nạp. Nhớ nạp trước khi test.")
            return 0
    print("[nhắc] đóng Serial Monitor trước khi nạp (Ctrl+C), nếu không cổng COM sẽ bận.")
    for project in projects:
        code = upload(project)
        print(f"[{'ok' if code == 0 else 'lỗi'}] nạp {project} (mã {code})")
        if code != 0:
            return code
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nĐã dừng.")
        raise SystemExit(130)
