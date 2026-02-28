# GMGN K线数据用于量价分析

## ✅ 完全可以！

根据GMGN提供的K线数据格式和您当前的策略实现，**GMGN的K线数据完全可以用于量价分析**。

## GMGN K线数据格式 vs 策略需求

### GMGN API返回的数据格式

```json
{
  "time": 1768873380000,        // 时间戳（毫秒）
  "open": "0.00060755982",      // 开盘价 ✅
  "high": "0.00060755982",      // 最高价 ✅
  "low": "0.00060695117",       // 最低价 ✅
  "close": "0.00060695117",     // 收盘价 ✅
  "volume": "3891.87281863",    // 成交量（USD）✅
  "amount": "6412167.893397"   // 代币数量
}
```

### 策略需要的StandardKlineData格式

```python
@dataclass
class StandardKlineData:
    symbol: str
    interval: str              # ✅ GMGN支持: 1m, 5m, 15m, 1H, 4H, 1D
    timestamp: datetime        # ✅ GMGN提供: time字段（毫秒时间戳）
    open: float               # ✅ GMGN提供: open字段
    high: float               # ✅ GMGN提供: high字段
    low: float                # ✅ GMGN提供: low字段
    close: float              # ✅ GMGN提供: close字段
    volume: float             # ✅ GMGN提供: volume字段（USD）
    quote_volume: float       # ✅ GMGN提供: volume字段（相同）
    token_address: str        # ✅ 可以从URL参数获取
```

**结论：格式完全匹配！** ✅

## 当前策略如何使用K线数据进行量价分析

### 1. **外源性爆发二段告警** (`external_burst_phase2`)
- **使用数据**: 多根1分钟K线（至少6根）
- **分析内容**:
  - 价格连续上涨检测
  - 成交量放大检测（与历史均值对比）
  - 寻找最佳时间窗口
- **GMGN数据适用性**: ✅ 完全适用

### 2. **量增价升策略** (`volume_price_rise`)
- **使用数据**: 单根K线数据
- **分析内容**:
  - 成交量 > 平均成交量 × 倍数
  - 价格上涨
- **GMGN数据适用性**: ✅ 完全适用

### 3. **5分钟交易量告警** (`volume_alert_5k`)
- **使用数据**: 5分钟K线数据
- **分析内容**:
  - 5分钟累计成交量 > 阈值（默认5K USD）
- **GMGN数据适用性**: ✅ 完全适用（可获取5m周期数据）

### 4. **高量见顶策略** (`high_volume_top`)
- **使用数据**: 多根K线数据
- **分析内容**:
  - 成交量异常放大
  - 价格下跌
  - 卖出占比分析
- **GMGN数据适用性**: ✅ 完全适用

## 量价分析的关键指标

使用GMGN K线数据可以计算以下量价指标：

### 基础指标
1. **价格变化**: `(close - open) / open`
2. **价格波动**: `(high - low) / open`
3. **成交量**: `volume` (USD)
4. **成交额**: `volume` (与volume相同)

### 高级指标
1. **量价比**: `volume / price_change`
2. **平均成交量**: `sum(volumes) / count`
3. **成交量变化率**: `(current_volume - prev_volume) / prev_volume`
4. **价格趋势**: 多根K线的价格走势
5. **成交量趋势**: 多根K线的成交量走势

## 集成方案

### 方案一：直接使用GMGN API（推荐，如果可绕过Cloudflare）

```python
from src.adapters.gmgn import GMGNAdapter
from src.core.datasource import DataSourceMode

# 创建GMGN适配器
gmgn_adapter = GMGNAdapter()

# 获取10根1分钟K线数据
klines = await gmgn_adapter.get_data(
    token="B525Qu5U81EB68AkMV981RjaK1oJBwAf8cCFXCsEeyz5",
    mode=DataSourceMode.KLINE,
    intervals=["1m"],
    limit=10
)

# 直接用于策略分析
signals = await strategy_engine.execute_strategies(
    token=token,
    data=klines,  # GMGN的K线数据
    user_id=user_id,
    mode=DataSourceMode.KLINE
)
```

### 方案二：使用当前GMGN风格实现（已实现，无需API）

```python
from src.adapters.helius import HeliusAdapter

# 使用Helius适配器，启用GMGN风格
klines = await helius_adapter.get_data(
    token=token,
    mode=DataSourceMode.KLINE,
    intervals=["1m"],
    limit=10,
    gmgn_style=True  # 使用GMGN风格（从链上数据计算）
)
```

## 量价分析示例

### 示例1：检测量增价升

```python
# 使用GMGN的K线数据
klines = await gmgn_adapter.get_data(token, DataSourceMode.KLINE, ["1m"], 10)

# 计算平均成交量
avg_volume = sum(k.volume for k in klines[:-1]) / (len(klines) - 1)

# 最新K线
latest = klines[-1]

# 量增价升判断
if latest.volume > avg_volume * 1.5 and latest.close > latest.open:
    price_change = (latest.close - latest.open) / latest.open
    print(f"量增价升！成交量: ${latest.volume:,.2f}, 涨幅: {price_change*100:.2f}%")
```

### 示例2：检测成交量放大

```python
# 获取多根K线
klines = await gmgn_adapter.get_data(token, DataSourceMode.KLINE, ["1m"], 10)

# 计算每根K线的成交量放大倍数
for i in range(3, len(klines)):
    prev_avg = sum(k.volume for k in klines[i-3:i]) / 3
    current_volume = klines[i].volume
    
    if current_volume > prev_avg * 1.8:
        print(f"第{i+1}根K线成交量放大: {current_volume/prev_avg:.2f}倍")
```

## 优势对比

| 特性 | GMGN API | 当前GMGN风格实现 |
|------|----------|-----------------|
| **数据准确性** | ✅ 高（官方数据） | ⚠️ 中等（自行计算） |
| **数据完整性** | ✅ 完整 | ✅ 完整（包含所有链上操作） |
| **可用性** | ⚠️ 需要绕过Cloudflare | ✅ 立即可用 |
| **实时性** | ✅ 实时 | ✅ 实时 |
| **成本** | 免费（可能有限制） | 免费（使用Helius API） |

## 建议

1. **短期**: 继续使用当前的GMGN风格实现（`gmgn_style=True`），已能满足量价分析需求
2. **长期**: 如果发现数据差异较大，可以：
   - 配置代理绕过Cloudflare，使用GMGN官方API
   - 或联系GMGN申请IP白名单
   - 两种数据源并行使用，对比验证

## 总结

✅ **GMGN的K线数据格式完全符合您的量价分析需求**

✅ **所有现有策略都可以直接使用GMGN的K线数据**

✅ **GMGN适配器已实现，配置代理后即可使用**

✅ **当前GMGN风格实现已能满足大部分分析需求**
