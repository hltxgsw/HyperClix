#!/usr/bin/env python3
"""hyperclix — 无头 Linux（NAS）上的 HyperClix 小命令行，只做 LAN 单向推送。

用法:
  hyperclix status                 daemon 状态 + 已连设备
  hyperclix login                 首次扫码登录（打印二维码图片路径）
  hyperclix discover [ip]         局域网扫小米互传设备
  hyperclix connect <ip> [port]   连手机（LAN）
  hyperclix send <文件>...        发文件给已连的设备
  hyperclix push <文件>...        一步：扫→连→发
  hyperclix logs [行数]           daemon 日志尾巴
  hyperclix start|stop|restart    管 systemd --user 的 hyperclixd

环境变量: HYPERCLIX_CONFIG（默认 ~/.config/hyperclix/config.json）
D-Bus: xyz.zeroform.HyperClix.Daemon @ /xyz/zeroform/HyperClix/Daemon
"""
import json
import os
import shutil
import subprocess
import sys
import time

DEST = "xyz.zeroform.HyperClix.Daemon"
PATH = "/xyz/zeroform/HyperClix/Daemon"
IFACE = "xyz.zeroform.HyperClix.Daemon"
LOG_DIR = os.path.expanduser("~/.local/state/hyperclix/logs")
CONFIG = os.environ.get("HYPERCLIX_CONFIG", os.path.expanduser("~/.config/hyperclix/config.json"))


def cfg():
    try:
        with open(CONFIG) as fh:
            return json.load(fh)
    except Exception:
        return {}


def device_name():
    return cfg().get("device_name") or os.uname().nodename


def call_raw(method, signature=None, *args):
    cmd = ["busctl", "--user", "--json=short", "call", DEST, PATH, IFACE, method]
    if signature:
        cmd.append(signature)
    cmd += [str(a) for a in args]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        err = (r.stderr or r.stdout).strip()
        raise SystemExit(f"busctl {method} 失败: {err}")
    return json.loads(r.stdout).get("data") or []


def call_str(method, signature=None, *args):
    data = call_raw(method, signature, *args)
    return data[0] if data else ""


def local_ip_for(peer_ip):
    r = subprocess.run(["ip", "-4", "route", "get", peer_ip], capture_output=True, text=True)
    for tok in r.stdout.split():
        if tok.startswith("src="):
            return tok[4:]
    return cfg().get("preferred_lan_ip", "")


def default_scan_ip():
    r = subprocess.run(["ip", "-4", "route", "show", "default"], capture_output=True, text=True)
    for tok in r.stdout.split():
        if tok.count(".") == 3:
            return tok
    return cfg().get("preferred_lan_ip", "")


def devices():
    try:
        return json.loads(call_str("ListSessions") or "[]")
    except SystemExit:
        return []


def cmd_status(_):
    try:
        ver = call_str("DaemonVersion")
    except SystemExit as e:
        print(e)
        return 1
    print(f"hyperclixd {ver} 在线（{device_name()}）")
    ds = devices()
    if not ds:
        print("  （没有已连设备）")
    for d in ds:
        print(f"  {d.get('display_name')}  {d.get('device_id')}  {d.get('state')}  "
              f"{d.get('local_ip')} → {d.get('peer_ip')}:{d.get('peer_port')}")
    try:
        print("接收目录:", call_str("GetReceivedDir"))
    except SystemExit:
        pass
    return 0


def cmd_login(argv):
    profile = argv[0] if len(argv) > 0 else "pc"
    region = argv[1] if len(argv) > 1 else "cn"
    locale = argv[2] if len(argv) > 2 else "zh-CN"
    info = json.loads(call_str("BeginQrLogin", "sss", profile, region, locale) or "{}")
    src = info.get("image_path") or ""
    if not src:
        print("登录返回:", json.dumps(info, ensure_ascii=False))
        return 1
    # 二维码文件在 0600 的 staging 目录里，拷一份 0644 的出来方便看
    dst = os.path.expanduser("~/hyperclix-qr.png")
    shutil.copyfile(src, dst)
    os.chmod(dst, 0o644)
    print(f"二维码: {dst}")
    print(f"过期: {info.get('expires_in_secs', '?')} 秒；用小米互传 App 扫它")
    return 0


def cmd_discover(argv):
    ip = argv[0] if argv else default_scan_ip()
    if not ip:
        raise SystemExit("不知道扫哪个网段，给一个 ip：hyperclix discover <ip>")
    items = json.loads(call_str("DiscoverLan", "st", ip, "6") or "[]")
    for it in items:
        print(f"  {it.get('name')}  {it.get('ip')}:{it.get('port')}  type={it.get('device_type')}")
    if not items:
        print("  （没扫到）")
    return items


def cmd_connect(argv):
    if not argv:
        raise SystemExit("用法: hyperclix connect <ip> [port]")
    peer = argv[0]
    port = argv[1] if len(argv) > 1 else "59903"
    local = local_ip_for(peer)
    print(call_str("ConnectLan", "ssqss", local, peer, port, device_name(), ""))
    return 0


def cmd_send(argv):
    if not argv:
        raise SystemExit("用法: hyperclix send <文件>...")
    ds = devices()
    if not ds:
        raise SystemExit("没有已连设备，先 hyperclix connect <ip>")
    dev = ds[0]["device_id"]
    files = [os.path.abspath(f) for f in argv]
    for f in files:
        if not os.path.exists(f):
            raise SystemExit(f"文件不存在: {f}")
    tid = call_str("SendFiles", "sas", dev, str(len(files)), *files)
    print("transfer:", tid)
    return 0


def cmd_push(argv):
    """一步到位：没连设备就扫一遍、连上、发。"""
    if not argv:
        raise SystemExit("用法: hyperclix push <文件>...")
    ds = devices()
    if not ds:
        items = cmd_discover([])
        if not items:
            raise SystemExit("没扫到设备——手机确认和小米互传开着、和 NAS 同一个 Wi-Fi")
        it = items[0]
        cmd_connect([it["ip"], str(it["port"])])
        for _ in range(20):
            time.sleep(1)
            ds = [d for d in devices() if d.get("state") == "LAN link active"]
            if ds:
                break
        else:
            raise SystemExit("连上了但没进入 LAN link active")
    return cmd_send(argv)


def cmd_systemctl(action):
    r = subprocess.run(["systemctl", "--user", action, "hyperclixd"])
    return r.returncode


def cmd_logs(argv):
    n = int(argv[0]) if argv else 20
    files = sorted(
        (os.path.join(LOG_DIR, f) for f in os.listdir(LOG_DIR) if f.startswith("app-")),
        key=os.path.getmtime,
    )
    if not files:
        print("没有日志")
        return 0
    with open(files[-1]) as fh:
        lines = fh.readlines()
    print("".join(lines[-n:]), end="")
    return 0


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 0
    cmd, argv = sys.argv[1], sys.argv[2:]
    table = {
        "status": cmd_status,
        "login": cmd_login,
        "discover": cmd_discover,
        "connect": cmd_connect,
        "send": cmd_send,
        "push": cmd_push,
        "logs": cmd_logs,
    }
    if cmd in table:
        return table[cmd](argv)
    if cmd in ("start", "stop", "restart"):
        return cmd_systemctl(cmd)
    print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
