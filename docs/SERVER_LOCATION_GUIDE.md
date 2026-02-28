# 服务器位置选择指南

## 📊 网络需求分析

### 需要访问的服务

| 服务 | 访问需求 | 国内服务器 | 海外服务器 |
|------|---------|-----------|-----------|
| **Telegram Bot API** | 必需 | ⚠️ 需要代理 | ✅ 直接访问 |
| **Telegram Client API (Pyrogram)** | 必需 | ⚠️ 需要代理 | ✅ 直接访问 |
| **Helius API** | 必需 | ✅ 直接访问 | ✅ 直接访问 |
| **DexScreener API** | 备用 | ⚠️ 可能需要代理 | ✅ 直接访问 |

## 🎯 推荐方案

### 方案1: 海外服务器（推荐）⭐

**优点**：
- ✅ **无需配置代理**：Telegram API直接访问
- ✅ **更稳定**：不受国内网络波动影响
- ✅ **延迟更低**：访问Telegram服务器更快
- ✅ **配置简单**：开箱即用

**缺点**：
- ⚠️ 访问国内服务可能稍慢（但本项目主要访问海外服务）

**推荐服务商**：
- DigitalOcean（$6/月）
- Vultr（$6/月）
- Linode（$5/月）
- AWS（$10/月）

**适用场景**：
- ✅ 主要访问Telegram和海外API
- ✅ 希望配置简单
- ✅ 追求稳定性

### 方案2: 国内服务器 + 代理

**优点**：
- ✅ 访问国内服务快
- ✅ 价格可能更便宜（阿里云/腾讯云）

**缺点**：
- ⚠️ **需要配置代理**：Telegram API需要代理
- ⚠️ 代理可能不稳定
- ⚠️ 配置更复杂
- ⚠️ 代理可能产生额外费用

**推荐服务商**：
- 阿里云轻量应用服务器（¥30-50/月）
- 腾讯云轻量应用服务器（¥30-50/月）

**适用场景**：
- ✅ 已有稳定的代理服务
- ✅ 需要访问国内服务
- ✅ 预算有限

## 🔍 详细分析

### Telegram Bot API

**访问方式**：
- 使用 `python-telegram-bot` 库
- 支持代理配置：`TG_PROXY_URL`

**国内服务器**：
- ❌ 无法直接访问
- ✅ 需要配置代理（HTTP/HTTPS/SOCKS5）

**海外服务器**：
- ✅ 可以直接访问
- ✅ 无需代理配置

### Telegram Client API (Pyrogram)

**访问方式**：
- 使用 `pyrogram` 库
- 支持代理配置：`TG_PROXY_URL` 或 `RELAY_PROXY_URL`

**国内服务器**：
- ❌ 无法直接访问
- ✅ 需要配置代理

**海外服务器**：
- ✅ 可以直接访问
- ✅ 无需代理配置

### Helius API

**访问方式**：
- 直接HTTP请求到 `https://api.helius.xyz`
- 支持代理配置：`HELIUS_PROXY_URL`（可选）

**国内服务器**：
- ✅ **可以直接访问**（Solana链上数据，通常不受限制）
- ⚠️ 可选配置代理以提高稳定性

**海外服务器**：
- ✅ 可以直接访问
- ✅ 延迟可能更低

### DexScreener API

**访问方式**：
- 直接HTTP请求
- 支持代理配置：`DEX_PROXY_URL`

**国内服务器**：
- ⚠️ 可能需要代理（取决于网络环境）
- ✅ 可选配置代理

**海外服务器**：
- ✅ 可以直接访问

## 💡 我的建议

### 推荐：海外服务器

**理由**：
1. **本项目主要访问Telegram API**，这是核心功能
2. **Helius API可以直接访问**，不受服务器位置影响
3. **配置更简单**：无需配置代理
4. **更稳定**：不受国内网络波动影响
5. **成本相近**：海外服务器约$6/月（¥40），国内服务器+代理可能更贵

### 如果选择国内服务器

**需要配置**：
```bash
# .env 文件
TG_PROXY_URL=http://your-proxy:port
RELAY_PROXY_URL=http://your-proxy:port
DEX_PROXY_URL=http://your-proxy:port  # 可选
HELIUS_PROXY_URL=http://your-proxy:port  # 可选
```

**代理要求**：
- 支持HTTP/HTTPS代理
- 支持SOCKS5代理（推荐）
- 稳定可靠，24小时运行
- 延迟低（<100ms）

## 📋 决策树

```
需要访问Telegram API？
├─ 是
│  ├─ 有稳定的代理服务？
│  │  ├─ 是 → 国内服务器 + 代理
│  │  └─ 否 → 海外服务器（推荐）⭐
│  └─ 没有代理服务？
│     └─ 海外服务器（推荐）⭐
└─ 否
   └─ 国内服务器（但本项目需要Telegram）
```

## 🎯 最终推荐

### 首选：海外服务器（DigitalOcean/Vultr）

**原因**：
- ✅ 无需代理，配置简单
- ✅ 稳定可靠
- ✅ 成本合理（$6/月）
- ✅ 适合本项目的主要需求

### 备选：国内服务器（阿里云/腾讯云）+ 代理

**适用情况**：
- 已有稳定的代理服务
- 需要访问国内服务
- 预算有限

## 📝 配置示例

### 海外服务器配置（推荐）

```bash
# .env 文件 - 无需代理
BOT_TOKEN=your_bot_token
HELIUS_API_KEY=your_helius_api_key
SIGNAL_CHAT_ID=your_signal_chat_id
TELEGRAM_API_ID=your_api_id
TELEGRAM_API_HASH=your_api_hash
TELEGRAM_PHONE_NUMBER=+8613800138000
RELAY_SOURCE_CHAT_ID=your_source_chat_id
RELAY_TARGET_CHAT_ID=your_target_chat_id

# 不需要配置代理
# TG_PROXY_URL=  # 留空或不配置
```

### 国内服务器配置

```bash
# .env 文件 - 需要代理
BOT_TOKEN=your_bot_token
HELIUS_API_KEY=your_helius_api_key
SIGNAL_CHAT_ID=your_signal_chat_id
TELEGRAM_API_ID=your_api_id
TELEGRAM_API_HASH=your_api_hash
TELEGRAM_PHONE_NUMBER=+8613800138000
RELAY_SOURCE_CHAT_ID=your_source_chat_id
RELAY_TARGET_CHAT_ID=your_target_chat_id

# 必须配置代理
TG_PROXY_URL=http://your-proxy:port
RELAY_PROXY_URL=http://your-proxy:port
DEX_PROXY_URL=http://your-proxy:port  # 可选
```

## ⚠️ 注意事项

1. **代理稳定性**：
   - 如果使用国内服务器，代理必须稳定可靠
   - 代理断开会导致Bot无法工作

2. **代理成本**：
   - 稳定的代理服务可能需要额外费用
   - 考虑总成本（服务器+代理）

3. **延迟影响**：
   - 国内服务器+代理可能增加延迟
   - 海外服务器直接访问延迟更低

4. **合规性**：
   - 确保代理服务合规
   - 遵守相关法律法规

## 🎯 总结

**推荐：海外服务器（DigitalOcean/Vultr）**

- ✅ 配置简单，无需代理
- ✅ 稳定可靠
- ✅ 成本合理
- ✅ 适合本项目需求

**如果必须使用国内服务器**：
- ⚠️ 必须配置稳定的代理
- ⚠️ 增加配置复杂度
- ⚠️ 可能增加总成本
