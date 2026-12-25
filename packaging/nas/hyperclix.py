#!/usr/bin/env python3
"""hyperclix — 诺诺的 HyperClix 小命令行（NAS 侧）

用法:
  hyperclix status                  看 daemon 状态 + 已连设备
  hyperclix discover [ip]           局域网扫小米互传设备
  hyperclix connect <ip> [port]     连手机（LAN）
  hyperclix send <文件>...          发文件给已连的设备（默认第一台）
  hyperclix stop|start|restart      管 systemd --user 的 hyperclixd
  hyperclix logs [行数]             看 daemon 日志尾巴

D-Bus: xyz.zeroform.HyperClix.Daemon @ /xyz/zeroform/HyperClix/Daemon
"""
import json
import os
import subprocess
import sys

DEST = "xyz.zeroform.HyperClix.Daemon"
PATH = "/xyz/zeroform/HyperClix/Daemon"
IFACE = "xyz.zeroform.HyperClix.Daemon"
LOG_DIR = os.path.expanduser("~/.local/state/hyperclix/logs")


def call(method, signature=None, *args):
    cmd = ["busctl", "--user", "call", DEST, PATH, IFACE, method]
    if signature:
        cmd.append(signature)
    cmd += [str(a) for a in args]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        err = (r.stderr or r.stdout).strip()
        raise SystemExit(f"busctl {method} 失败: {err}")
    return r.stdout.strip()


def call_str(method, signature=None, *args):
    out = call(method, signature, *args)
    # busctl 输出形如: s "json..."  /  as 3 "a" "b"
    if out.startswith("s "):
        return json.loads(out[2:])
    return out


def local_ip_for(peer_ip):
    r = subprocess.run(["ip", "-4", "route", "get", peer_ip], capture_output=True, text=True)
    for tok in r.stdout.split():
        if tok.startswith("src="):
            return tok[4:]
    return ""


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
    print(f"hyperclixd {ver} 在线")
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


def cmd_discover(argv):
    ip = argv[0] if argv else local_ip_for("192.168.31.1")
    out = call("DiscoverLan", "st", ip, "6")
    if out.startswith("s "):
        items = json.loads(out[2:])
        for it in items:
            print(f"  {it.get('name')}  {it.get('ip')}:{it.get('port')}  type={it.get('device_type')}")
        if not items:
            print("  （没扫到）")
    else:
        print(out)
    return 0


def cmd_connect(argv):
    if not argv:
        raise SystemExit("用法: hyperclix connect <ip> [port]")
    peer = argv[0]
    port = argv[1] if len(argv) > 1 else "59903"
    local = local_ip_for(peer)
    print(call_str("ConnectLan", "ssqss", local, peer, port, "NUONUO", ""))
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
    out = call("SendFiles", "sas", dev, str(len(files)), *files)
    print("transfer:", out.split()[-1] if out else "?")
    return 0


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
    if cmd == "status":
        return cmd_status(argv)
    if cmd == "discover":
        return cmd_discover(argv)
    if cmd == "connect":
        return cmd_connect(argv)
    if cmd == "send":
        return cmd_send(argv)
    if cmd in ("start", "stop", "restart"):
        return cmd_systemctl(cmd)
    if cmd == "logs":
        return cmd_logs(argv)
    print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
