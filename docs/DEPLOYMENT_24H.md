# 24小时运行部署指南

本指南介绍如何将Telegram信号机器人部署为24小时运行的服务。

## 📋 部署方案

### 方案1: Docker部署（推荐）

**优点**：
- ✅ 自动重启
- ✅ 资源隔离
- ✅ 易于管理
- ✅ 跨平台

**步骤**：

1. **安装Docker Desktop**
   - 下载：https://www.docker.com/products/docker-desktop
   - 安装并启动Docker Desktop

2. **配置环境变量**
   ```bash
   # 在项目根目录创建 .env 文件
   cp .env.example .env
   # 编辑 .env 文件，填入所有必要的环境变量
   ```

3. **启动服务**
   ```bash
   # 构建并启动所有服务
   docker-compose up -d
   
   # 查看日志
   docker-compose logs -f signal-bot
   docker-compose logs -f signal-relay
   
   # 查看状态
   docker-compose ps
   
   # 停止服务
   docker-compose down
   
   # 重启服务
   docker-compose restart
   ```

4. **验证服务**
   ```bash
   # 检查容器状态
   docker ps
   
   # 查看Bot日志
   docker-compose logs signal-bot --tail 50
   
   # 查看Relay日志
   docker-compose logs signal-relay --tail 50
   ```

### 方案2: Windows服务（Windows系统）

**优点**：
- ✅ 开机自动启动
- ✅ 后台运行
- ✅ 自动重启

**步骤**：

1. **安装NSSM工具**
   ```powershell
   # 脚本会自动下载，或手动下载：
   # https://nssm.cc/release/nssm-2.24.zip
   ```

2. **安装服务（需要管理员权限）**
   ```powershell
   cd telegram-signal-bot\scripts
   .\install_windows_service.ps1 -Install
   ```

3. **启动服务**
   ```powershell
   .\install_windows_service.ps1 -Start
   ```

4. **管理服务**
   ```powershell
   # 查看状态
   .\install_windows_service.ps1 -Status
   
   # 停止服务
   .\install_windows_service.ps1 -Stop
   
   # 重启服务
   .\install_windows_service.ps1 -Restart
   
   # 卸载服务
   .\install_windows_service.ps1 -Uninstall
   ```

   或者使用Windows服务管理器：
   ```powershell
   # 打开服务管理器
   services.msc
   
   # 查找并管理以下服务：
   # - TelegramSignalBot
   # - TelegramSignalRelay
   ```

### 方案3: 后台进程（Linux/Mac）

**使用systemd（Linux）**：

1. **创建服务文件**
   ```bash
   sudo nano /etc/systemd/system/telegram-signal-bot.service
   ```

2. **配置服务文件**
   ```ini
   [Unit]
   Description=Telegram Signal Bot
   After=network.target

   [Service]
   Type=simple
   User=your-user
   WorkingDirectory=/path/to/telegram-signal-bot
   Environment="HELIUS_API_KEY=your-api-key"
   Environment="BOT_TOKEN=your-bot-token"
   Environment="PYTHONIOENCODING=utf-8"
   ExecStart=/path/to/telegram-signal-bot/venv/bin/python main.py
   Restart=always
   RestartSec=10

   [Install]
   WantedBy=multi-user.target
   ```

3. **创建Relay服务文件**
   ```bash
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
   Environment="TELEGRAM_API_ID=your-api-id"
   Environment="TELEGRAM_API_HASH=your-api-hash"
   Environment="TELEGRAM_PHONE_NUMBER=your-phone"
   Environment="RELAY_SOURCE_CHAT_ID=your-chat-id"
   Environment="RELAY_TARGET_CHAT_ID=your-chat-id"
   ExecStart=/path/to/telegram-signal-bot/venv/bin/python relay_main.py
   Restart=always
   RestartSec=10

   [Install]
   WantedBy=multi-user.target
   ```

4. **启动服务**
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable telegram-signal-bot
   sudo systemctl enable telegram-signal-relay
   sudo systemctl start telegram-signal-bot
   sudo systemctl start telegram-signal-relay
   
   # 查看状态
   sudo systemctl status telegram-signal-bot
   sudo systemctl status telegram-signal-relay
   
   # 查看日志
   sudo journalctl -u telegram-signal-bot -f
   sudo journalctl -u telegram-signal-relay -f
   ```

## 🔧 环境变量配置

### 必需的环境变量

```bash
# Bot配置
BOT_TOKEN=your_bot_token

# Helius配置
HELIUS_API_KEY=your_helius_api_key

# 信号目标群组（可选）
SIGNAL_CHAT_ID=-1003535598231

# 代理配置（可选）
TG_PROXY_URL=http://127.0.0.1:7890
DEX_PROXY_URL=http://127.0.0.1:7890
```

### 中继服务配置

```bash
# Pyrogram配置
TELEGRAM_API_ID=your_api_id
TELEGRAM_API_HASH=your_api_hash
TELEGRAM_PHONE_NUMBER=+8613800138000

# 中继配置
RELAY_SOURCE_CHAT_ID=-5289715458
RELAY_TARGET_CHAT_ID=-5289715458
RELAY_BOT_TOKEN=your_relay_bot_token  # 可选，默认使用BOT_TOKEN
```

## 📊 监控和维护

### 日志监控

```bash
# Docker方式
docker-compose logs -f signal-bot
docker-compose logs -f signal-relay

# Windows服务方式
Get-Content telegram-signal-bot\logs\bot.log -Wait -Tail 50
Get-Content telegram-signal-bot\logs\relay.log -Wait -Tail 50

# Linux systemd方式
sudo journalctl -u telegram-signal-bot -f
sudo journalctl -u telegram-signal-relay -f
```

### 健康检查

1. **检查Bot是否运行**
   ```bash
   # 发送 /status 命令到Bot
   # 或检查日志中是否有轮询消息
   ```

2. **检查中继服务是否运行**
   ```bash
   # 在中转群发送测试消息
   # 检查是否被转发到处理群
   ```

3. **检查30分钟总结**
   ```bash
   # 等待准点（00分或30分）
   # 检查告警群是否收到总结消息
   ```

### 自动重启

所有部署方案都已配置自动重启：
- **Docker**: `restart: unless-stopped`
- **Windows服务**: NSSM自动重启配置
- **Linux systemd**: `Restart=always`

### 资源监控

```bash
# Docker方式
docker stats telegram-signal-bot
docker stats telegram-signal-relay

# 系统方式
# Windows: 任务管理器
# Linux: htop 或 top
```

## 🔄 更新和维护

### 更新代码

```bash
# Docker方式
git pull
docker-compose build
docker-compose up -d

# 其他方式
git pull
# 重启服务
```

### 备份数据

```bash
# 备份配置和数据
tar -czf backup-$(date +%Y%m%d).tar.gz data/ config/ .env
```

## ⚠️ 注意事项

1. **环境变量安全**
   - 不要将 `.env` 文件提交到Git
   - 使用环境变量或密钥管理服务

2. **日志管理**
   - 定期清理日志文件
   - 配置日志轮转（已配置）

3. **资源限制**
   - 监控内存和CPU使用
   - 必要时调整并发限制

4. **网络稳定性**
   - 确保网络连接稳定
   - 配置代理（如需要）

5. **时区设置**
   - 确保系统时区设置为 `Asia/Shanghai`
   - 30分钟总结按照北京时间发送

## 🐛 故障排查

### Bot无法启动

1. 检查环境变量是否配置
2. 检查Bot Token是否有效
3. 查看日志文件：`logs/bot.log`

### 中继服务无法启动

1. 检查Pyrogram配置（API_ID, API_HASH, PHONE_NUMBER）
2. 检查`.session`文件是否存在
3. 查看日志文件：`logs/relay.log`

### 服务自动重启

1. 查看错误日志
2. 检查资源使用情况
3. 检查网络连接

## 📝 推荐配置

### 最小配置（单机）

- **CPU**: 1核
- **内存**: 512MB
- **磁盘**: 1GB
- **网络**: 稳定互联网连接

### 推荐配置（生产环境）

- **CPU**: 2核
- **内存**: 2GB
- **磁盘**: 10GB（含日志）
- **网络**: 稳定互联网连接 + 代理（可选）

## 🎯 下一步

部署完成后：
1. 验证Bot响应 `/status` 命令
2. 测试策略触发功能
3. 检查30分钟总结是否按时发送
4. 配置监控告警（可选）
