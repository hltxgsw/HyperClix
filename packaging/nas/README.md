# NAS (headless Linux) 部署

无桌面、无 P2P 适配器的 Linux 主机（例如 NAS）上的最小部署：只走 LAN。

## 文件

- `hyperclixd.service` —— systemd `--user` unit（`Type=simple`，挂在 `default.target`，
  不依赖 `graphical-session.target`）。按实际路径改 `WorkingDirectory` / `ExecStart`。
- `hyperclix.py` —— 小 CLI（`busctl` 包一层）：`status` / `discover` / `connect` / `send` / `logs` / `start|stop|restart`。

## 装

```bash
mkdir -p ~/.config/systemd/user
cp hyperclixd.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now hyperclixd
cp hyperclix.py ~/.hermes/scripts/   # 或任意 PATH 里
```

## 账号与配置

- 首次登录：`busctl --user call xyz.zeroform.HyperClix.Daemon /xyz/zeroform/HyperClix/Daemon \
  xyz.zeroform.HyperClix.Daemon BeginQrLogin sss pc cn zh-CN`，二维码在返回的 `image_path`。
- 配置：`~/.config/hyperclix/config.json`（`ApplySettings` 不落盘，手写即可）。
- 账号目录：`~/.local/share/hyperclix/accounts/`（0700 / 0600）。

## 已知限制（2026-12-25 实测，REDMI K90 Pro Max / HyperOS CN）

- **NAS → 手机**：可用（`SendFiles`，MiExpress TCP 8 lane）。
- **手机 → NAS**：认证与 `ServiceRequest` 都能走完，但部分机型要求
  `medium=32`（Wi-Fi 直连 P2P）才做媒体关联；纯 LAN 会 `LogicalClose(15006)`。
  这台 K90 Pro Max 就是这种。要做双向得补 Wi-Fi Direct。
- 需要 `PhysicalSync.wifi_proto` 里带 `WifiCapabilities`（`0x00601840`），否则手机在认证后
  直接 `LogicalClose(36018)`。
