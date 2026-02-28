# K线数据源切换说明

## ✅ 已完成的修改

### 1. K线数据获取方案切换

**之前**: 使用Helius链上数据计算K线（`gmgn_style=True`）
**现在**: 使用GMGN浏览器模式获取K线数据

### 2. 修改的文件

#### `main.py`
- ✅ 添加GMGN适配器初始化（浏览器模式）
- ✅ 保留Helius适配器（用于资金分析，暂时搁置）

#### `src/bot/listener.py`
- ✅ 修改`_select_adapter`方法，K线数据优先使用GMGN适配器
- ✅ 移除所有`gmgn_style=True`参数（不再需要）
- ✅ 更新日志信息

#### `src/strategies/monitor.py`
- ✅ 移除`gmgn_style=True`参数

### 3. 适配器选择逻辑

```python
# K线模式：优先使用GMGN适配器（浏览器模式）
if mode == DataSourceMode.KLINE:
    gmgn_adapter = self.adapters.get("gmgn")
    if gmgn_adapter and HeliusAdapter._is_solana_address(token):
        return gmgn_adapter  # 使用GMGN浏览器模式
    
    # 回退：使用DexScreener
    return dexscreener_adapter

# 链上模式：使用Helius（用于资金分析，暂时搁置）
elif mode == DataSourceMode.ONCHAIN:
    helius_adapter = self.adapters.get("helius")
    if helius_adapter and HeliusAdapter._is_solana_address(token):
        return helius_adapter
    return None
```

## 📊 数据源用途

| 数据源 | 用途 | 状态 |
|--------|------|------|
| **GMGN（浏览器模式）** | K线数据获取 | ✅ 已启用 |
| **Helius** | 链上数据、资金分析 | ⏸️ 暂时搁置 |
| **DexScreener** | 回退数据源 | ✅ 已启用 |

## 🔧 配置要求

### 环境变量

```env
# GMGN浏览器模式（自动启用）
GMGN_USE_BROWSER=true

# Helius API（保留，用于资金分析）
HELIUS_API_KEY=your_helius_api_key
```

### 依赖安装

```bash
# 安装Playwright（如果尚未安装）
pip install playwright

# 安装Chromium浏览器（只需执行一次）
playwright install chromium
```

## 📝 使用说明

### K线数据获取

现在所有K线数据获取都会自动使用GMGN浏览器模式：

```python
# 自动使用GMGN适配器
klines = await adapter.get_data(
    token=token,
    mode=DataSourceMode.KLINE,
    intervals=["1m"],
    limit=10
)
```

### 链上数据分析（暂时搁置）

Helius适配器保留，但暂时不用于K线获取：

```python
# 链上数据（用于资金分析，暂时搁置）
onchain_data = await helius_adapter.get_data(
    token=token,
    mode=DataSourceMode.ONCHAIN
)
```

## ⚠️ 注意事项

1. **性能**: GMGN浏览器模式每次请求需要8-10秒（启动浏览器）
2. **并发**: 受浏览器实例限制，不适合高频请求
3. **回退**: 如果GMGN不可用，会自动回退到DexScreener
4. **Helius保留**: Helius适配器代码保留，用于后续资金分析功能

## 🎯 后续计划

- [ ] 实现Helius链上数据的资金分析功能
- [ ] 优化GMGN浏览器模式的性能（缓存、批量请求）
- [ ] 添加数据源切换配置选项
