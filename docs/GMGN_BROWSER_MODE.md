# GMGN浏览器模式使用指南

## ✅ 功能说明

通过浏览器自动化（Playwright）访问GMGN K线页面，绕过Cloudflare保护，成功获取K线数据用于量价分析。

## 🚀 快速开始

### 1. 安装依赖

```bash
# 安装Playwright Python包
pip install playwright

# 安装Chromium浏览器（只需执行一次）
playwright install chromium
```

### 2. 启用浏览器模式

#### 方式一：环境变量（推荐）

在 `.env` 文件中添加：

```env
GMGN_USE_BROWSER=true
```

#### 方式二：代码中启用

```python
from src.adapters.gmgn import GMGNAdapter

# 创建适配器时启用浏览器模式
adapter = GMGNAdapter(use_browser=True)
```

### 3. 使用示例

```python
from src.adapters.gmgn import GMGNAdapter
from src.core.datasource import DataSourceMode

async def get_gmgn_klines():
    adapter = GMGNAdapter(use_browser=True)
    
    klines = await adapter.get_data(
        token="J948jWGHJsf13FWuZxWdajRuBXxPpgLy1hMCzisvBAGS",
        mode=DataSourceMode.KLINE,
        intervals=["1m"],
        limit=10
    )
    
    for k in klines:
        print(f"时间: {k.timestamp}, 收盘: ${k.close:.10f}, 成交量: ${k.volume:,.2f}")
    
    await adapter.close()
```

## 📊 测试结果

### 成功案例

测试CA: `J948jWGHJsf13FWuZxWdajRuBXxPpgLy1hMCzisvBAGS`

```
✅ 获取到 10 根K线

K线 #1:
  时间: 2026-01-20 11:07:00
  开盘: $0.0019907318
  最高: $0.0019907318
  最低: $0.0016929328
  收盘: $0.0017853547
  成交量(USD): $37,455.00
```

### 量价分析示例

```python
# 计算价格变化
price_change = (latest.close - latest.open) / latest.open

# 计算平均成交量
avg_volume = sum(k.volume for k in klines[:-1]) / (len(klines) - 1)

# 量增价升判断
if latest.volume > avg_volume * 1.5 and price_change > 0:
    print("🚀 检测到量增价升信号！")
```

## 🔧 工作原理

1. **启动浏览器**: 使用Playwright启动Chromium浏览器（headless模式）
2. **访问页面**: 导航到GMGN K线页面 `https://www.gmgn.cc/kline/sol/{token}`
3. **等待加载**: 等待页面完全加载，通过Cloudflare验证
4. **执行JavaScript**: 在浏览器中执行JavaScript代码，调用GMGN API
5. **提取数据**: 从API响应中提取K线数据并解析为`StandardKlineData`格式

## ⚙️ 配置选项

### 环境变量

| 变量名 | 说明 | 默认值 |
|--------|------|--------|
| `GMGN_USE_BROWSER` | 是否启用浏览器模式 | `false` |
| `GMGN_API_KEY` | GMGN API密钥（可选） | - |

### 代码参数

```python
GMGNAdapter(
    api_key=None,          # API密钥（可选）
    use_browser=False      # 是否使用浏览器模式
)
```

## 📈 性能考虑

### 优点

- ✅ **绕过Cloudflare**: 成功获取被保护的数据
- ✅ **数据准确**: 使用GMGN官方API数据
- ✅ **完整数据**: 包含所有链上操作产生的交易量

### 缺点

- ⚠️ **速度较慢**: 每次请求需要启动浏览器（约8-10秒）
- ⚠️ **资源消耗**: 需要安装Chromium浏览器（约170MB）
- ⚠️ **并发限制**: 浏览器实例有限，不适合高频请求

### 优化建议

1. **缓存数据**: 对相同token的请求进行缓存
2. **批量请求**: 一次获取更多K线数据（最多501根）
3. **异步处理**: 使用异步方式处理多个请求
4. **备用方案**: 浏览器模式失败时回退到GMGN风格实现

## 🔄 与GMGN风格实现的对比

| 特性 | 浏览器模式 | GMGN风格实现 |
|------|-----------|-------------|
| **数据源** | GMGN官方API | Helius链上数据 |
| **准确性** | ✅ 高（官方数据） | ⚠️ 中等（自行计算） |
| **速度** | ⚠️ 慢（8-10秒） | ✅ 快（1-2秒） |
| **Cloudflare** | ✅ 绕过 | ✅ 无需绕过 |
| **资源消耗** | ⚠️ 高（浏览器） | ✅ 低（HTTP请求） |

## 🎯 使用场景

### 适合使用浏览器模式

- ✅ 需要GMGN官方数据的准确对比
- ✅ 低频请求（每分钟<10次）
- ✅ 数据验证和校准
- ✅ 策略回测和历史数据分析

### 不适合使用浏览器模式

- ❌ 实时监控（需要快速响应）
- ❌ 高频请求（每秒多次）
- ❌ 资源受限的环境
- ❌ 需要低延迟的场景

## 📝 测试脚本

运行测试脚本：

```bash
python scripts/test_gmgn_browser.py
```

## 🐛 故障排除

### 问题1: `ModuleNotFoundError: No module named 'playwright'`

**解决方案**:
```bash
pip install playwright
playwright install chromium
```

### 问题2: 浏览器启动失败

**解决方案**:
- 检查系统是否支持Chromium
- 确保有足够的磁盘空间（至少200MB）
- 检查防火墙设置

### 问题3: 获取数据超时

**解决方案**:
- 增加超时时间（默认30秒）
- 检查网络连接
- 确认GMGN网站可访问

## 📚 相关文档

- [GMGN API使用指南](./GMGN_API_USAGE.md)
- [GMGN量价分析](./GMGN_VOLUME_PRICE_ANALYSIS.md)
- [数据源适配器设计](../ARCHITECTURE.md)
