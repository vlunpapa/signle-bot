# 信号机器人数据获取和策略分析执行情况分析

## 📊 执行流程概览

### 1. 消息接收与Token提取
- **位置**: `src/bot/listener.py` - `MessageListener.handle_message()`
- **功能**: 
  - 监听Telegram群组消息
  - 使用正则表达式提取Token（支持$TICKER、以太坊地址、Solana地址）
  - 记录检测到的CA（用于30分钟统计）
- **日志示例**: `检测到Token: ['96zMCM9nALK2cDv5p2CiDkGrgbJX9McCnQkxyBaoBAGS']`

### 2. 数据源适配器选择
- **位置**: `src/bot/listener.py` - `_select_adapter()`
- **选择逻辑**:
  1. **Solana地址** → 优先使用 **Helius适配器**（主要数据源）
  2. **非Solana地址** → 使用 **DexScreener适配器**（回退数据源）
- **日志示例**: `✅ 检测到Solana地址，使用Helius适配器（主要数据源）`

### 3. 数据获取策略（根据用户启用的策略）

#### 3.1 "外源性爆发二段告警"策略
- **数据获取方式**: 一次性获取过去10分钟的10根1分钟K线数据
- **位置**: `src/bot/listener.py` - `_process_token()` (252-348行)
- **流程**:
  1. 调用 `adapter.get_data(..., limit=10)` 获取10根K线
  2. 按时间排序（从旧到新）
  3. 使用滑动窗口判断是否符合策略条件
  4. 执行 `strategy_engine.builtin.external_burst_phase2()` 分析
- **日志示例**: `🚀 执行外源性爆发二段告警策略: {token}, 一次性获取过去10分钟K线数据`

#### 3.2 "5分钟交易量告警"策略
- **数据获取方式**: 启动连续监测任务，每分钟获取1根K线数据
- **位置**: `src/bot/listener.py` - `_process_token()` (350-469行)
- **流程**:
  1. 启动 `MonitoringManager.start_monitoring()` 任务
  2. 每分钟获取1根1分钟K线数据
  3. 累计5分钟交易量
  4. 如果超过阈值（默认$5K），触发告警回调
- **日志示例**: `🚀 启动连续监测: {token}, 策略=5分钟交易量告警`

#### 3.3 其他策略（量增价升、缩量新高、天量见顶）
- **数据获取方式**: 获取1根1分钟K线数据
- **位置**: `src/bot/listener.py` - `_process_token()` (471-524行)
- **流程**:
  1. 调用 `adapter.get_data(..., intervals=["1m"])` 获取1根K线
  2. 执行 `strategy_engine.execute_strategies()` 分析
  3. 发送信号通知

### 4. Helius适配器数据获取流程
- **位置**: `src/adapters/helius.py` - `_get_kline_data()`
- **步骤**:
  1. **获取代币元数据**: `_get_token_metadata()` (RPC API)
  2. **获取当前价格**: `_get_current_price()` (RPC API)
  3. **获取交易历史**: `_get_recent_transactions()` (Enhanced Transactions API)
  4. **计算K线数据**: 
     - 如果 `limit > 1`: 调用 `_calculate_multiple_klines()` 计算多根K线
     - 如果 `limit = 1`: 调用 `_calculate_kline()` 计算单根K线

### 5. 策略执行引擎
- **位置**: `src/strategies/engine.py`
- **功能**:
  - 执行内置策略（量增价升、缩量新高、天量见顶、5分钟交易量告警、外源性爆发二段告警）
  - 返回 `SignalResult` 对象（包含策略名称、信号强度、消息等）

### 6. 告警去重与统计
- **位置**: `src/core/alert_tracker.py`
- **功能**:
  - **10分钟去重**: 同一Token在10分钟内只告警一次
  - **24小时统计**: 记录近24小时的告警次数
  - **30分钟统计**: 用于定时总结报告

### 7. 信号发送
- **位置**: `src/bot/notifier.py` - `send_signal()`
- **功能**:
  - 格式化信号消息（包含策略名称、24小时告警统计、信号强度等）
  - 发送到目标群组（`SIGNAL_CHAT_ID`）

## ⚠️ 当前问题分析

### 1. Helius API密钥未配置
- **错误**: `Helius API密钥未配置`
- **位置**: `src/adapters/helius.py:109`
- **影响**: Solana地址无法获取数据
- **解决方案**: 确保 `.env` 文件中配置了 `HELIUS_API_KEY`

### 2. Bot启动失败
- **错误**: `ExtBot is not properly initialized. Call ExtBot.initialize before accessing this property.`
- **位置**: `main.py:208`
- **影响**: Bot无法正常启动
- **解决方案**: 已修复（在 `main.py` 中确保 `await self.application.initialize()` 在 `await self.application.start()` 之前调用）

### 3. 数据获取性能
- **并发限制**: 默认50个并发Token（受DexScreener API限制：60次/分钟）
- **Helius限流**: RPC 10 req/s, Enhanced Transactions 2 req/s
- **优化建议**: 
  - 使用缓存机制减少API调用
  - 优化并发控制，区分Helius和DexScreener的限流策略

## 📈 执行统计

### Token检测频率
- 从日志看，Bot正在频繁检测Token（每分钟多次）
- 检测到的Token主要是Solana地址（如 `96zMCM9nALK2cDv5p2CiDkGrgbJX9McCnQkxyBaoBAGS`）

### 策略执行情况
- **外源性爆发二段告警**: 需要10根K线数据，执行滑动窗口分析
- **5分钟交易量告警**: 需要连续监测5分钟，累计交易量
- **其他策略**: 基于单根K线数据执行

## 🔧 优化建议

1. **数据获取优化**:
   - 实现K线数据缓存（减少重复API调用）
   - 优化并发控制（区分不同数据源的限流策略）

2. **策略执行优化**:
   - 添加策略执行时间统计
   - 优化滑动窗口计算性能

3. **错误处理**:
   - 添加重试机制（API调用失败时）
   - 添加降级策略（Helius失败时自动切换到DexScreener）

4. **监控与日志**:
   - 添加性能指标（数据获取耗时、策略执行耗时）
   - 添加告警统计（每日/每小时告警次数）

## 📝 日志关键信息

### 成功案例
```
检测到Token: ['96zMCM9nALK2cDv5p2CiDkGrgbJX9McCnQkxyBaoBAGS']
✅ 检测到Solana地址，使用Helius适配器（主要数据源）
🚀 执行外源性爆发二段告警策略: {token}, 一次性获取过去10分钟K线数据
✅ 成功获取{len(klines)}根K线数据: {token}
```

### 错误案例
```
Helius API密钥未配置
ExtBot is not properly initialized
未获取到数据: {token}
```
