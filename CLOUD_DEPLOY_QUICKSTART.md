# 云服务器快速部署指南

## 🎯 为什么需要云服务器？

**问题**：本地电脑部署后，电脑关机就无法接收通知了！

**解决方案**：将服务部署到云服务器上，24小时运行，随时接收通知。

## 📋 5分钟快速部署

### 步骤1: 购买云服务器（2分钟）

#### 阿里云（推荐国内用户）

1. 访问：https://www.aliyun.com
2. 搜索：**轻量应用服务器**
3. 选择配置：
   - **1核1G**，20GB SSD
   - 系统：**Ubuntu 22.04**
   - 地域：选择最近的（如：华东1-杭州）
   - 价格：约 ¥30-50/月
4. 设置root密码
5. 购买并等待1-2分钟服务器启动

#### 腾讯云（备选）

1. 访问：https://cloud.tencent.com
2. 搜索：**轻量应用服务器**
3. 选择相同配置
4. 购买

#### DigitalOcean（海外用户）

1. 访问：https://www.digitalocean.com
2. 创建Droplet
3. 选择：Ubuntu 22.04，1GB RAM
4. 价格：约 $6/月

### 步骤2: 连接服务器（1分钟）

```bash
# Windows PowerShell
ssh root@your-server-ip

# 输入root密码
```

### 步骤3: 安装Docker（1分钟）

```bash
# 一键安装Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sh get-docker.sh

# 安装Docker Compose
apt install docker-compose -y

# 验证
docker --version
docker-compose --version
```

### 步骤4: 上传代码（1分钟）

#### 方法A: 使用Git（推荐）

```bash
# 安装Git
apt install git -y

# 克隆项目（如果是公开仓库）
git clone https://github.com/your-username/telegram-signal-bot.git
cd telegram-signal-bot
```

#### 方法B: 使用SCP上传

```bash
# 在本地电脑执行（Windows PowerShell）
scp -r E:\memeproject\telegram-signal-bot root@your-server-ip:/root/
```

### 步骤5: 配置并启动（1分钟）

```bash
# 进入项目目录
cd telegram-signal-bot

# 创建.env文件
nano .env
```

**填入以下内容**（替换为你的实际值）：

```bash
BOT_TOKEN=your_bot_token
HELIUS_API_KEY=your_helius_api_key
SIGNAL_CHAT_ID=your_signal_chat_id
TELEGRAM_API_ID=your_telegram_api_id
TELEGRAM_API_HASH=your_telegram_api_hash
TELEGRAM_PHONE_NUMBER=+8613800138000
RELAY_SOURCE_CHAT_ID=your_source_chat_id
RELAY_TARGET_CHAT_ID=your_target_chat_id
TZ=Asia/Shanghai
```

保存：`Ctrl+O`, `Enter`, `Ctrl+X`

```bash
# 启动服务
docker-compose up -d

# 查看日志
docker-compose logs -f signal-bot
```

### 步骤6: 验证（30秒）

```bash
# 查看运行状态
docker-compose ps

# 应该看到两个容器在运行：
# - telegram-signal-bot
# - telegram-signal-relay
```

在Telegram中发送 `/start` 或 `/status` 到Bot，应该能收到回复。

## ✅ 完成！

现在你的Bot已经部署在云服务器上，**24小时运行**，即使你的电脑关机，手机也能收到通知！

## 📊 常用命令

```bash
# 查看日志
docker-compose logs -f signal-bot
docker-compose logs -f signal-relay

# 重启服务
docker-compose restart

# 停止服务
docker-compose down

# 更新代码
git pull
docker-compose build
docker-compose up -d
```

## 💰 成本

- **阿里云/腾讯云**：约 ¥30-50/月
- **DigitalOcean**：约 $6/月（¥40/月）

## 🆘 遇到问题？

查看详细文档：`docs/CLOUD_DEPLOYMENT.md`
