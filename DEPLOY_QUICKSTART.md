# 快速部署指南 - 24小时运行

## ⚠️ 重要提示

**本地电脑部署的局限性**：
- ❌ 电脑关机后服务停止，无法接收通知
- ❌ 需要电脑24小时开机
- ❌ 本地网络不稳定可能影响服务

**推荐方案**：
- ✅ **云服务器部署**（推荐）：24小时运行，随时接收通知
- ✅ 本地部署仅适合测试环境

## 🚀 方案对比

| 方案 | 优点 | 适用场景 | 24小时运行 |
|------|------|----------|-----------|
| **云服务器Docker** | 自动重启、资源隔离、稳定可靠 | ✅ **生产环境推荐** | ✅ 是 |
| **本地Docker** | 自动重启、资源隔离 | 测试环境 | ❌ 需电脑开机 |
| **Windows服务** | 开机自启、后台运行 | Windows服务器 | ❌ 需电脑开机 |
| **Linux systemd** | 开机自启、稳定可靠 | Linux服务器 | ✅ 是（云服务器） |

## 📦 方案1: Docker部署（推荐）

### 前置要求
- 安装 Docker Desktop
- 下载地址: https://www.docker.com/products/docker-desktop

### 快速开始

```bash
# 1. 配置环境变量
# 创建 .env 文件并填入以下变量：
BOT_TOKEN=your_bot_token
HELIUS_API_KEY=your_helius_api_key
SIGNAL_CHAT_ID=your_signal_chat_id
TELEGRAM_API_ID=your_telegram_api_id
TELEGRAM_API_HASH=your_telegram_api_hash
TELEGRAM_PHONE_NUMBER=+8613800138000
RELAY_SOURCE_CHAT_ID=your_source_chat_id
RELAY_TARGET_CHAT_ID=your_target_chat_id

# 2. 启动所有服务（后台运行）
docker-compose up -d

# 3. 查看日志
docker-compose logs -f signal-bot
docker-compose logs -f signal-relay

# 4. 查看状态
docker-compose ps

# 5. 停止服务
docker-compose down

# 6. 重启服务
docker-compose restart
```

### 常用命令

```bash
# 查看运行状态
docker ps

# 查看Bot日志（实时）
docker-compose logs -f signal-bot --tail 100

# 查看Relay日志（实时）
docker-compose logs -f signal-relay --tail 100

# 进入容器（调试用）
docker exec -it telegram-signal-bot bash

# 重启单个服务
docker-compose restart signal-bot
docker-compose restart signal-relay

# 更新代码后重建
git pull
docker-compose build
docker-compose up -d
```

## 🪟 方案2: Windows服务部署

### 前置要求
- Windows系统
- 管理员权限
- PowerShell 5.0+

### 快速开始

```powershell
# 1. 以管理员身份打开PowerShell
# 右键 PowerShell -> "以管理员身份运行"

# 2. 进入项目目录
cd telegram-signal-bot\scripts

# 3. 安装服务（自动下载NSSM工具）
.\install_windows_service.ps1 -Install

# 4. 启动服务
.\install_windows_service.ps1 -Start

# 5. 查看状态
.\install_windows_service.ps1 -Status

# 6. 停止服务
.\install_windows_service.ps1 -Stop

# 7. 重启服务
.\install_windows_service.ps1 -Restart

# 8. 卸载服务（如需要）
.\install_windows_service.ps1 -Uninstall
```

### 使用Windows服务管理器

```powershell
# 打开服务管理器
services.msc

# 查找以下服务并管理：
# - TelegramSignalBot
# - TelegramSignalRelay

# 可以设置：
# - 启动类型：自动（开机自启）
# - 失败操作：重新启动服务
```

## 🐧 方案3: Linux systemd部署

### 创建Bot服务

```bash
# 1. 创建服务文件
sudo nano /etc/systemd/system/telegram-signal-bot.service
```

```ini
[Unit]
Description=Telegram Signal Bot
After=network.target

[Service]
Type=simple
User=your-user
WorkingDirectory=/path/to/telegram-signal-bot
Environment="BOT_TOKEN=your_bot_token"
Environment="HELIUS_API_KEY=your_helius_api_key"
Environment="SIGNAL_CHAT_ID=your_signal_chat_id"
Environment="PYTHONIOENCODING=utf-8"
ExecStart=/path/to/telegram-signal-bot/venv/bin/python main.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

### 创建Relay服务

```bash
# 2. 创建Relay服务文件
sudo nano /etc/systemd/system/telegram-signal-relay.service
```

```ini
[Unit]
Description=Telegram Signal Relay
After=network.target

[Service]
Type=simple
User=your-user
WorkingDirectory=/path/to/telegram-signal-bot
Environment="TELEGRAM_API_ID=your_api_id"
Environment="TELEGRAM_API_HASH=your_api_hash"
Environment="TELEGRAM_PHONE_NUMBER=+8613800138000"
Environment="RELAY_SOURCE_CHAT_ID=your_source_chat_id"
Environment="RELAY_TARGET_CHAT_ID=your_target_chat_id"
ExecStart=/path/to/telegram-signal-bot/venv/bin/python relay_main.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

### 启动服务

```bash
# 3. 重新加载systemd配置
sudo systemctl daemon-reload

# 4. 启用开机自启
sudo systemctl enable telegram-signal-bot
sudo systemctl enable telegram-signal-relay

# 5. 启动服务
sudo systemctl start telegram-signal-bot
sudo systemctl start telegram-signal-relay

# 6. 查看状态
sudo systemctl status telegram-signal-bot
sudo systemctl status telegram-signal-relay

# 7. 查看日志（实时）
sudo journalctl -u telegram-signal-bot -f
sudo journalctl -u telegram-signal-relay -f
```

## ✅ 验证部署

### 1. 检查服务状态

```bash
# Docker方式
docker-compose ps

# Windows服务方式
.\install_windows_service.ps1 -Status
# 或 services.msc

# Linux systemd方式
sudo systemctl status telegram-signal-bot
sudo systemctl status telegram-signal-relay
```

### 2. 检查Bot响应

```bash
# 在Telegram中发送以下命令：
/start
/status
/help
```

### 3. 检查日志

```bash
# Docker方式
docker-compose logs signal-bot --tail 50

# 文件方式
tail -f logs/bot.log
tail -f logs/relay.log

# Linux systemd方式
sudo journalctl -u telegram-signal-bot --tail 50
```

### 4. 测试消息处理

```bash
# 在中转群发送测试消息（包含Token地址）
# 检查：
# 1. 中继服务是否转发消息
# 2. Bot是否处理Token
# 3. 是否生成策略信号
```

### 5. 检查30分钟总结

```bash
# 等待准点（00分或30分）
# 检查告警群是否收到总结消息
```

## 🔧 环境变量配置

### 必需配置

| 变量名 | 说明 | 示例 |
|--------|------|------|
| `BOT_TOKEN` | Telegram Bot Token | `8501157386:AA...` |
| `HELIUS_API_KEY` | Helius API密钥 | `a683c6ef-...` |

### 可选配置

| 变量名 | 说明 | 默认值 |
|--------|------|--------|
| `SIGNAL_CHAT_ID` | 信号目标群组ID | 消息来源群组 |
| `TG_PROXY_URL` | Telegram代理 | 无 |
| `DEX_PROXY_URL` | DexScreener代理 | 无 |
| `MAX_CONCURRENT_TOKENS` | 最大并发Token数 | 50 |

### 中继服务配置

| 变量名 | 说明 | 必需 |
|--------|------|------|
| `TELEGRAM_API_ID` | Telegram API ID | ✅ |
| `TELEGRAM_API_HASH` | Telegram API Hash | ✅ |
| `TELEGRAM_PHONE_NUMBER` | 电话号码 | ✅ |
| `RELAY_SOURCE_CHAT_ID` | 源群组ID | ✅ |
| `RELAY_TARGET_CHAT_ID` | 目标群组ID | ✅ |

## 📊 监控和维护

### 日志位置

- **Docker**: `docker-compose logs`
- **Windows服务**: `logs\bot.log`, `logs\relay.log`
- **Linux systemd**: `journalctl -u service-name`

### 自动重启

所有方案都已配置自动重启：
- ✅ 服务崩溃时自动重启
- ✅ 系统重启后自动启动（启用后）

### 资源监控

```bash
# Docker方式
docker stats

# 系统方式
# Windows: 任务管理器
# Linux: htop 或 top
```

## 🐛 常见问题

### 1. 服务无法启动

**检查**：
- ✅ 环境变量是否配置正确
- ✅ 端口是否被占用
- ✅ 日志文件是否有错误信息

### 2. Bot无法响应

**检查**：
- ✅ Bot Token是否有效
- ✅ Bot是否已添加到群组
- ✅ 网络连接是否正常

### 3. 中继服务无法启动

**检查**：
- ✅ Pyrogram配置是否正确
- ✅ `.session`文件是否存在
- ✅ 是否已登录Telegram

### 4. 30分钟总结未发送

**检查**：
- ✅ 系统时区是否为 `Asia/Shanghai`
- ✅ `SIGNAL_CHAT_ID`是否配置
- ✅ 日志是否有错误信息

## 📝 下一步

1. ✅ 验证所有服务正常运行
2. ✅ 测试消息处理流程
3. ✅ 检查30分钟总结功能
4. ✅ 配置监控告警（可选）

详细文档请参考：`docs/DEPLOYMENT_24H.md`
