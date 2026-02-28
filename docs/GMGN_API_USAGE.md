# GMGN API 使用说明

## API 端点分析

根据对 GMGN K线页面的分析，发现了以下API端点：

### 1. 价格K线数据
**端点**: `https://www.gmgn.cc/api/v1/token_candles/sol/{token}`

**参数**:
- `pool_type`: 交易池类型，固定值 `tpool`
- `resolution`: 时间周期，支持 `1m`, `5m`, `15m`, `1H`, `4H`, `1D` 等
- `limit`: 返回数量，最大 `501`

**响应格式**:
```json
{
  "code": 0,
  "reason": "",
  "message": "success",
  "data": {
    "list": [
      {
        "time": 1768873380000,        // 时间戳（毫秒）
        "open": "0.00060755982",      // 开盘价
        "high": "0.00060755982",      // 最高价
        "low": "0.00060695117",       // 最低价
        "close": "0.00060695117",     // 收盘价
        "volume": "3891.87281863",    // 成交量（USD）
        "source": "",
        "amount": "6412167.893397"   // 代币数量
      }
    ]
  }
}
```

### 2. 市值K线数据
**端点**: `https://www.gmgn.cc/api/v1/token_mcap_candles/sol/{token}`

**参数**: 与价格K线相同

**响应格式**: 与价格K线相同

## 使用限制

⚠️ **Cloudflare保护**: GMGN API受到Cloudflare保护，直接调用可能返回403错误

**解决方案**:
1. **使用代理**: 配置代理服务器绕过Cloudflare
2. **IP白名单**: 联系GMGN申请IP白名单（参考官方文档）
3. **浏览器环境**: 在浏览器环境中调用（包含完整的cookies和headers）

## 当前实现状态

✅ **已实现**: GMGN适配器框架代码
⚠️ **待完善**: 
- Cloudflare绕过机制
- 错误处理和重试逻辑
- 多周期支持（需要多次请求）

## 使用示例

```python
from src.adapters.gmgn import GMGNAdapter
from src.core.datasource import DataSourceMode

adapter = GMGNAdapter()

# 获取10根1分钟K线
klines = await adapter.get_data(
    token="ukHH6c7mMyiWCf1b9pnWe25TSpkDDt3H5pQZgZ74J82",
    mode=DataSourceMode.KLINE,
    intervals=["1m"],
    limit=10
)
```

## 参考文档

- GMGN官方文档: https://docs.gmgn.ai/cn/he-zuo-api-ji-cheng-gmgn-shi-shi-jia-ge-tu-biao
- GMGN K线页面: https://www.gmgn.cc/kline/sol/{token}
