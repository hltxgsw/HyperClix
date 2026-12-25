# NAS / 无头 Linux 部署（单向推送：NAS → 手机）

只装 `hyperclixd` 一个进程，不装桌面 UI、不装 `hyperclix-p2pd`、不动 polkit / NetworkManager。
面向「NAS 上常驻，把文件推到手机」这个用法。

## 1. 依赖

| 需要 | 版本 | 说明 |
|---|---|---|
| Rust | 1.100+（`rust-toolchain.toml` 用 `stable`，edition 2024） | 只有编译需要 |
| `protobuf-compiler` | 任意新版本（Debian 12 的 3.21 就行） | `hyperclix-proto` 的 build.rs 要 `protoc` |
| `pkg-config` | — | 编译期查库 |
| `python3` | 3.8+ | 只有 CLI 用 |
| `busctl`（systemd） | — | CLI 通过它和 daemon 说话 |
| 用户级 systemd | — | daemon 跑在 `systemctl --user` 下 |

```bash
# Debian 12 / Ubuntu 24.04
sudo apt-get install -y protobuf-compiler pkg-config
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh   # 若还没有 rust
```

## 2. 编译

```bash
cargo build --release -p hyperclixd --locked
```

只要 daemon，不用 `pnpm --dir ui build`，也不用编译整个 workspace（`hyperclixd` 约 4~5 分钟）。

## 3. 安装

```bash
./packaging/nas/install-nas.sh            # 找 target/release/hyperclixd
# 或 ./packaging/nas/install-nas.sh /path/to/hyperclixd
```

它会：

- 把 `hyperclixd` 装到 `~/.local/bin/hyperclixd`，CLI 装成 `~/.local/bin/hyperclix`
- 生成 `~/.config/systemd/user/hyperclixd.service`（`Type=simple`，挂 `default.target`，
  `Restart=on-failure` —— 上游那份是 `Type=dbus` + `graphical-session.target`，无头机起不来）
- 没有 `~/.config/hyperclix/config.json` 就写一份默认的（接收目录 `~/hyperclix-received`，
  `device_name` = 主机名，clipboard / relay / calling / 自动连接全关，只走 LAN）
- `loginctl enable-linger $USER`（没有它，退出登录后 user manager 会被收走，daemon 也就停了）
- `systemctl --user enable --now hyperclixd`

## 4. 首次登录 + 推送

```bash
export PATH="$HOME/.local/bin:$PATH"
hyperclix status      # 看 daemon 在线
hyperclix login       # 出二维码，拷到 ~/hyperclix-qr.png（0644），用小米互传 App 扫
hyperclix push 文件…  # 扫→连→发，一步到位
```

其它命令：`discover [ip]` / `connect <ip> [port]` / `send <文件>…` / `logs [n]` / `start|stop|restart`。
`push` 在没有已连设备时会先扫局域网——**手机端小米互传要开着**才扫得到（扫不到就手动
`connect <手机 ip> [port]`，端口看手机 mDNS 或上次的值，常见 5xxxx）。
CLI 从 `~/.config/hyperclix/config.json` 读 `device_name`，没写就用主机名；
`preferred_lan_ip` 只作兜底，正常靠 `ip route` 自己算。

## 5. 配置（`~/.config/hyperclix/config.json`）

`ApplySettings` 这个 D-Bus 方法只改内存、不落盘，所以直接改文件、然后
`systemctl --user restart hyperclixd`。默认值里已经关了不需要的东西：

```json
{
  "received_dir": "~/hyperclix-received",
  "received_flat": true,
  "notify_on_receive": false,
  "device_name": "<主机名>",
  "preferred_wifi_iface": "",
  "preferred_lan_iface": "",
  "preferred_lan_ip": "",
  "auto_enable_clipboard": false,
  "auto_enable_relay": false,
  "auto_enable_calling": false,
  "auto_connect_on_startup": false
}
```

账号和证书在 `~/.local/share/hyperclix/accounts/`（0700 / 0600），别进版本库。

## 6. 已知限制（实测：REDMI K90 Pro Max / HyperOS CN，2026-12-25）

- **NAS → 手机**：可用。`SendFiles` 走 MiExpress TCP，日志 `file complete` / `task completed`。
- **手机 → NAS**：不通。认证和 `ServiceRequest` 都能走完，但这台机型要
  `medium=32`（Wi-Fi 直连 P2P）才做媒体关联，纯 LAN 会 `LogicalClose(15006)`。
  要做双向得补 Wi-Fi Direct（Linux 侧上游未实现）。**本部署只做单向推送。**
- 需要 `PhysicalSync.wifi_proto` 里带 `WifiCapabilities`（`0x00601840`），
  否则手机认证后直接 `LogicalClose(36018)`。
- 只在上面那台机型 + Debian 12 上实测过；别的机型 / 发行版没验过。

## 7. 卸载

```bash
systemctl --user disable --now hyperclixd
rm -f ~/.config/systemd/user/hyperclixd.service ~/.local/bin/hyperclixd ~/.local/bin/hyperclix
rm -rf ~/.config/hyperclix ~/.local/share/hyperclix ~/.local/state/hyperclix
```
