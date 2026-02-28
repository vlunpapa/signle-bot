# 云服务器部署指南

## ⚠️ 重要说明

**Docker部署在本地电脑上，电脑关机后服务会停止，无法接收通知！**

要实现24小时运行并随时接收通知，需要将服务部署到**云服务器**上。

## 🌐 云服务器部署方案

### 方案对比

| 云服务商 | 最低配置 | 月费用（约） | 推荐度 | 特点 |
|---------|---------|------------|--------|------|
| **阿里云** | 1核1G | ¥30-50 | ⭐⭐⭐⭐⭐ | 国内访问快，中文支持 |
| **腾讯云** | 1核1G | ¥30-50 | ⭐⭐⭐⭐⭐ | 国内访问快，中文支持 |
| **AWS** | t2.micro | $10-15 | ⭐⭐⭐⭐ | 全球可用，稳定可靠 |
| **DigitalOcean** | 1核1G | $6-12 | ⭐⭐⭐⭐ | 简单易用，性价比高 |
| **Vultr** | 1核1G | $6-12 | ⭐⭐⭐⭐ | 全球节点，按小时计费 |
| **Linode** | 1核1G | $5-10 | ⭐⭐⭐⭐ | 稳定可靠 |

### 推荐配置

**最低配置**（测试/小规模）：
- CPU: 1核
- 内存: 1GB
- 硬盘: 20GB
- 带宽: 1Mbps
- 系统: Ubuntu 22.04 LTS

**推荐配置**（生产环境）：
- CPU: 2核
- 内存: 2GB
- 硬盘: 40GB SSD
- 带宽: 3Mbps
- 系统: Ubuntu 22.04 LTS

## 🚀 快速部署步骤

### 1. 购买云服务器

#### 阿里云（推荐国内用户）

1. 访问：https://www.aliyun.com
2. 注册账号并实名认证
3. 购买ECS云服务器：
   - 选择：**轻量应用服务器**（性价比高）
   - 配置：1核1G，20GB SSD
   - 系统：Ubuntu 22.04
   - 地域：选择离你最近的（如：华东1-杭州）
4. 设置root密码或SSH密钥

#### 腾讯云（推荐国内用户）

1. 访问：https://cloud.tencent.com
2. 注册账号并实名认证
3. 购买轻量应用服务器：
   - 配置：1核1G，20GB SSD
   - 系统：Ubuntu 22.04
   - 地域：选择离你最近的

#### DigitalOcean（推荐海外用户）

1. 访问：https://www.digitalocean.com
2. 注册账号（需要信用卡）
3. 创建Droplet：
   - 选择：Ubuntu 22.04 LTS
   - 配置：1GB RAM / 1 vCPU
   - 地域：选择离你最近的

### 2. 连接服务器

```bash
# Windows使用PowerShell或CMD
ssh root@your-server-ip

# 或使用SSH密钥
ssh -i your-key.pem root@your-server-ip
```

### 3. 安装Docker

```bash
# 更新系统
apt update && apt upgrade -y

# 安装Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sh get-docker.sh

# 启动Docker服务
systemctl start docker
systemctl enable docker

# 验证安装
docker --version

# 安装Docker Compose
apt install docker-compose -y
# 或使用新版本
curl -L "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
chmod +x /usr/local/bin/docker-compose
docker-compose --version
```

### 4. 上传项目代码

#### 方法1: 使用Git（推荐）

```bash
# 在服务器上安装Git
apt install git -y

# 克隆项目（如果是私有仓库，需要配置SSH密钥）
git clone https://github.com/your-username/telegram-signal-bot.git
cd telegram-signal-bot
```

#### 方法2: 使用SCP上传

```bash
# 在本地电脑执行（Windows PowerShell）
scp -r E:\memeproject\telegram-signal-bot root@your-server-ip:/root/

# 或使用WinSCP等图形化工具
```

### 5. 配置环境变量

```bash
# 在服务器上创建.env文件
cd telegram-signal-bot
nano .env
```

填入以下内容：

```bash
# Bot配置
BOT_TOKEN=your_bot_token
HELIUS_API_KEY=your_helius_api_key
SIGNAL_CHAT_ID=your_signal_chat_id

# 中继服务配置
TELEGRAM_API_ID=your_telegram_api_id
TELEGRAM_API_HASH=your_telegram_api_hash
TELEGRAM_PHONE_NUMBER=+8613800138000
RELAY_SOURCE_CHAT_ID=your_source_chat_id
RELAY_TARGET_CHAT_ID=your_target_chat_id

# 代理配置（如果需要）
TG_PROXY_URL=http://your-proxy:port
DEX_PROXY_URL=http://your-proxy:port

# 其他配置
MAX_CONCURRENT_TOKENS=50
TZ=Asia/Shanghai
```

保存：`Ctrl+O`, `Enter`, `Ctrl+X`

### 6. 启动服务

```bash
# 构建并启动所有服务
docker-compose up -d

# 查看日志
docker-compose logs -f signal-bot
docker-compose logs -f signal-relay

# 查看运行状态
docker-compose ps
```

### 7. 验证部署

```bash
# 1. 检查容器状态
docker ps

# 2. 查看Bot日志
docker-compose logs signal-bot --tail 50

# 3. 在Telegram中测试
# 发送 /start 或 /status 命令到Bot
```

## 🔒 安全配置

### 1. 配置防火墙

```bash
# Ubuntu使用ufw
ufw allow 22/tcp    # SSH
ufw allow 80/tcp    # HTTP（如需要）
ufw allow 443/tcp   # HTTPS（如需要）
ufw enable

# 查看状态
ufw status
```

### 2. 禁用root登录（可选但推荐）

```bash
# 创建新用户
adduser deploy
usermod -aG sudo deploy

# 配置SSH密钥登录
su - deploy
mkdir -p ~/.ssh
chmod 700 ~/.ssh
# 将你的公钥复制到 ~/.ssh/authorized_keys

# 编辑SSH配置
sudo nano /etc/ssh/sshd_config
# 设置：
# PermitRootLogin no
# PasswordAuthentication no

# 重启SSH服务
sudo systemctl restart sshd
```

### 3. 定期更新系统

```bash
# 设置自动更新
apt install unattended-upgrades -y
dpkg-reconfigure -plow unattended-upgrades
```

## 📊 监控和维护

### 查看日志

```bash
# 实时查看Bot日志
docker-compose logs -f signal-bot

# 实时查看Relay日志
docker-compose logs -f signal-relay

# 查看最近100行日志
docker-compose logs --tail 100 signal-bot
```

### 重启服务

```bash
# 重启所有服务
docker-compose restart

# 重启单个服务
docker-compose restart signal-bot
docker-compose restart signal-relay
```

### 更新代码

```bash
# 方法1: 使用Git
cd telegram-signal-bot
git pull
docker-compose build
docker-compose up -d

# 方法2: 重新上传代码
# 使用SCP上传新代码后
docker-compose build
docker-compose up -d
```

### 查看资源使用

```bash
# 查看容器资源使用
docker stats

# 查看系统资源
htop
# 或
top
```

## 🔄 自动备份

### 创建备份脚本

```bash
# 创建备份目录
mkdir -p /root/backups

# 创建备份脚本
nano /root/backup.sh
```

```bash
#!/bin/bash
BACKUP_DIR="/root/backups"
PROJECT_DIR="/root/telegram-signal-bot"
DATE=$(date +%Y%m%d_%H%M%S)

# 备份数据、配置和日志
tar -czf $BACKUP_DIR/backup_$DATE.tar.gz \
    $PROJECT_DIR/data \
    $PROJECT_DIR/config \
    $PROJECT_DIR/.env \
    $PROJECT_DIR/message_relay.session

# 删除7天前的备份
find $BACKUP_DIR -name "backup_*.tar.gz" -mtime +7 -delete

echo "备份完成: backup_$DATE.tar.gz"
```

```bash
# 设置执行权限
chmod +x /root/backup.sh

# 设置定时任务（每天凌晨2点备份）
crontab -e
# 添加：
0 2 * * * /root/backup.sh >> /root/backup.log 2>&1
```

## 💰 成本估算

### 阿里云/腾讯云（国内）

- **轻量应用服务器**：¥30-50/月
- **流量**：通常包含1TB/月，足够使用
- **总计**：约 ¥30-50/月

### DigitalOcean/Vultr（海外）

- **Droplet**：$6-12/月
- **流量**：通常包含1TB/月
- **总计**：约 $6-12/月（¥40-80/月）

## 🎯 推荐方案

### 国内用户
1. **首选**：阿里云轻量应用服务器
2. **备选**：腾讯云轻量应用服务器

### 海外用户
1. **首选**：DigitalOcean
2. **备选**：Vultr 或 Linode

## ⚠️ 注意事项

1. **服务器选择**：
   - 选择离你最近的区域（降低延迟）
   - 确保有足够的带宽（至少1Mbps）

2. **安全设置**：
   - 使用强密码或SSH密钥
   - 配置防火墙
   - 定期更新系统

3. **监控告警**：
   - 配置云服务商的监控告警
   - 设置CPU、内存、磁盘使用率告警

4. **备份策略**：
   - 定期备份配置和数据
   - 保留.env文件的安全备份

5. **成本控制**：
   - 选择按需付费或包年包月
   - 监控流量使用，避免超支

## 📝 快速检查清单

部署完成后，检查以下项目：

- [ ] 服务器可以SSH连接
- [ ] Docker和Docker Compose已安装
- [ ] 项目代码已上传
- [ ] .env文件已配置
- [ ] 容器正常运行（`docker ps`）
- [ ] Bot可以响应命令（/start, /status）
- [ ] 中继服务正常工作
- [ ] 日志文件正常生成
- [ ] 30分钟总结按时发送
- [ ] 防火墙已配置

## 🆘 故障排查

### 无法连接服务器

```bash
# 检查服务器IP是否正确
ping your-server-ip

# 检查SSH端口是否开放
telnet your-server-ip 22
```

### 容器无法启动

```bash
# 查看详细错误
docker-compose logs signal-bot

# 检查环境变量
docker-compose config

# 检查端口占用
netstat -tulpn | grep :port
```

### Bot无法响应

```bash
# 检查Bot Token是否正确
docker-compose logs signal-bot | grep "Bot Token"

# 检查网络连接
docker exec telegram-signal-bot ping 8.8.8.8
```

## 📚 相关文档

- 详细部署指南：`docs/DEPLOYMENT_24H.md`
- 快速开始：`DEPLOY_QUICKSTART.md`
- Docker配置：`docker-compose.yml`
