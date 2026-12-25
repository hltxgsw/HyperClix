#!/usr/bin/env bash
# 无头 Linux / NAS 一键安装：只装 hyperclixd（不装 UI、p2pd、polkit 那些桌面件）。
# 用法: ./install-nas.sh [hyperclixd 二进制路径]
#       不给路径就依次找：仓库 target/release/hyperclixd、$PATH 里的 hyperclixd。
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
BIN_DIR="$HOME/.local/bin"
UNIT_DIR="$HOME/.config/systemd/user"
CONF_DIR="$HOME/.config/hyperclix"
CONF="$CONF_DIR/config.json"

BIN="${1:-}"
if [[ -z "$BIN" ]]; then
    for cand in "$REPO/target/release/hyperclixd" \
                "${CARGO_TARGET_DIR:+$CARGO_TARGET_DIR/release/hyperclixd}" \
                "$REPO/../target/release/hyperclixd" \
                "$(command -v hyperclixd || true)"; do
        [[ -n "$cand" && -x "$cand" ]] && BIN="$cand" && break
    done
fi
if [[ -z "${BIN:-}" || ! -x "$BIN" ]]; then
    echo "找不到 hyperclixd 二进制。先构建：" >&2
    echo "  cargo build --release -p hyperclixd --locked" >&2
    echo "或者把二进制路径当参数传进来：$0 /path/to/hyperclixd" >&2
    exit 1
fi

echo "==> 安装二进制到 $BIN_DIR/hyperclixd"
install -Dm755 "$BIN" "$BIN_DIR/hyperclixd"
install -Dm755 "$HERE/hyperclix.py" "$BIN_DIR/hyperclix"

echo "==> 生成 systemd --user unit: $UNIT_DIR/hyperclixd.service"
install -d "$UNIT_DIR"
cat > "$UNIT_DIR/hyperclixd.service" <<EOF
[Unit]
Description=HyperClix daemon (headless, LAN file push)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart=$BIN_DIR/hyperclixd
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
EOF

if [[ ! -f "$CONF" ]]; then
    echo "==> 写默认配置 $CONF"
    install -d -m 700 "$CONF_DIR"
    cat > "$CONF" <<EOF
{
  "received_dir": "$HOME/hyperclix-received",
  "received_flat": true,
  "notify_on_receive": false,
  "language": "auto",
  "device_name": "$(hostname -s)",
  "preferred_wifi_iface": "",
  "preferred_lan_iface": "",
  "preferred_lan_ip": "",
  "auto_enable_clipboard": false,
  "auto_enable_relay": false,
  "auto_enable_calling": false,
  "auto_connect_on_startup": false,
  "known_devices": []
}
EOF
    chmod 600 "$CONF"
else
    echo "==> 已有 $CONF，没动它"
fi

echo "==> 开 linger（无桌面用户也要能开机自启）"
if command -v loginctl >/dev/null 2>&1; then
    loginctl enable-linger "$USER" 2>/dev/null || echo "  （enable-linger 失败，可能要 sudo；没有它重启后 daemon 起不来）"
fi

echo "==> 启动"
systemctl --user daemon-reload
systemctl --user enable --now hyperclixd
sleep 2
systemctl --user is-active hyperclixd

cat <<EOF

装好了。接下来：
  export PATH="$BIN_DIR:\$PATH"
  hyperclix status              # 看 daemon 在线
  hyperclix login               # 扫码登录（二维码存到 ~/hyperclix-qr.png）
  hyperclix push 某个文件       # 扫→连→发，一步到位
EOF
