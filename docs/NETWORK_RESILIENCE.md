# 网络中断与重连机制说明

## 📊 当前网络恢复能力

### ✅ 已实现的机制

#### 1. Telegram Bot API 自动重连

**机制**：
- `python-telegram-bot` 库的 `start_polling()` 方法**内置自动重连机制**
- 当网络中断时，轮询会自动停止
- 网络恢复后，轮询会**自动恢复**，无需手动干预

**行为**：
- ✅ 网络中断：轮询停止，但Bot进程继续运行
- ✅ 网络恢复：轮询自动恢复，继续接收消息
- ✅ 消息不丢失：Telegram服务器会保留未接收的消息（最多24小时）

**测试方法**：
```bash
# 1. 启动Bot
# 2. 断开网络（拔网线或禁用网络适配器）
# 3. 等待几秒
# 4. 恢复网络
# 5. 观察日志，应该看到轮询自动恢复
```

#### 2. 全局错误处理

**位置**：`main.py` 中的 `error_handler`

**处理**：
- `NetworkError`：记录警告，等待3秒
- `TimedOut`：记录警告，等待3秒
- `RetryAfter`：处理限流，等待指定时间

**限制**：
- ⚠️ 只处理已接收到的更新，不处理连接层面的错误
- ⚠️ 不会主动重连，依赖库的自动机制

#### 3. API调用超时

**位置**：`src/adapters/helius.py` 和 `src/adapters/dexscreener.py`

**设置**：
- Helius API：8-10秒超时
- DexScreener API：8秒超时

**行为**：
- ✅ 超时后快速失败，不会无限等待
- ⚠️ 没有自动重试机制
- ⚠️ 网络中断时请求会失败

### ⚠️ 潜在问题

#### 1. 监测任务网络中断

**问题**：
- 监测任务在获取K线数据时，如果网络中断，会记录错误但**不会重试**
- 如果网络中断时间较长，监测任务可能会丢失数据点
- 监测任务不会自动恢复，需要等待下一个Token触发新的监测

**影响**：
- 如果网络中断发生在监测过程中，该Token的监测可能不完整
- 但不会影响Bot的整体运行

#### 2. API调用无重试

**问题**：
- API调用失败后不会自动重试
- 网络短暂中断可能导致请求失败

**影响**：
- 可能导致某些Token的数据获取失败
- 但不会导致Bot崩溃

#### 3. 中继服务网络中断

**问题**：
- Pyrogram客户端在网络中断后需要重新连接
- 如果中断时间较长，可能需要重新登录

**影响**：
- 中继服务可能停止工作
- 需要手动重启或等待自动恢复

## 🔧 增强建议

### 方案1: 添加API重试机制（推荐）

**实现**：在API调用中添加重试逻辑

```python
async def get_data_with_retry(self, token, max_retries=3):
    for attempt in range(max_retries):
        try:
            return await self.get_data(token)
        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            if attempt < max_retries - 1:
                wait_time = 2 ** attempt  # 指数退避
                logger.warning(f"API调用失败，{wait_time}秒后重试 ({attempt+1}/{max_retries}): {e}")
                await asyncio.sleep(wait_time)
            else:
                raise
```

### 方案2: 监测任务重试

**实现**：在监测任务中添加网络错误重试

```python
# 在 monitor.py 中
for minute in range(1, self.duration_minutes + 1):
    retries = 3
    for retry in range(retries):
        try:
            data_list = await self.adapter.get_data(...)
            break  # 成功，退出重试循环
        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            if retry < retries - 1:
                await asyncio.sleep(5)  # 等待5秒后重试
            else:
                logger.error(f"获取数据失败，已重试{retries}次: {e}")
```

### 方案3: 连接健康检查

**实现**：定期检查网络连接和API可用性

```python
async def health_check():
    while True:
        try:
            # 检查Telegram连接
            await bot.get_me()
            # 检查API连接
            await adapter.get_data("test_token")
        except Exception as e:
            logger.error(f"健康检查失败: {e}")
        await asyncio.sleep(60)  # 每分钟检查一次
```

## 📋 当前状态总结

### ✅ 可以自动恢复的部分

1. **Telegram Bot轮询**：
   - ✅ 网络恢复后自动重连
   - ✅ 消息不丢失（最多24小时）
   - ✅ 无需手动干预

2. **Bot命令和消息处理**：
   - ✅ 网络恢复后自动恢复
   - ✅ 不影响已接收的消息处理

### ⚠️ 可能需要手动干预的部分

1. **监测任务**：
   - ⚠️ 网络中断期间的监测可能不完整
   - ⚠️ 不会自动重试失败的数据获取
   - ✅ 但不会影响后续的监测任务

2. **中继服务**：
   - ⚠️ 长时间网络中断可能需要重新登录
   - ⚠️ 可能需要手动重启

3. **API调用**：
   - ⚠️ 网络中断时请求会失败
   - ⚠️ 不会自动重试
   - ✅ 但不会导致Bot崩溃

## 🎯 实际使用建议

### 短期网络中断（< 1分钟）

**行为**：
- ✅ Bot会自动恢复
- ✅ 轮询自动重连
- ⚠️ 中断期间的监测任务可能丢失数据点
- ✅ 不影响后续运行

### 中期网络中断（1-10分钟）

**行为**：
- ✅ Bot会自动恢复
- ✅ 轮询自动重连
- ⚠️ 中断期间的监测任务会失败
- ⚠️ 可能需要等待新的Token触发新的监测
- ✅ 不影响后续运行

### 长期网络中断（> 10分钟）

**行为**：
- ✅ Bot会自动恢复
- ✅ 轮询自动重连
- ⚠️ 中断期间的监测任务会失败
- ⚠️ 中继服务可能需要重新登录
- ⚠️ 建议手动检查服务状态
- ✅ 不影响后续运行

## 🔍 监控建议

### 检查Bot是否正常运行

```bash
# 查看日志
tail -f logs/bot.log

# 检查是否有错误
grep -i "error\|网络\|timeout" logs/bot.log

# 检查轮询状态
grep "轮询已启动\|轮询" logs/bot.log | tail -5
```

### 检查中继服务

```bash
# 查看日志
tail -f logs/relay.log

# 检查连接状态
grep "已启动\|连接\|错误" logs/relay.log | tail -5
```

## 💡 最佳实践

1. **使用云服务器部署**：
   - 云服务器网络更稳定
   - 减少网络中断的可能性

2. **配置监控告警**：
   - 监控Bot进程状态
   - 监控网络连接
   - 设置告警通知

3. **定期检查日志**：
   - 查看是否有频繁的网络错误
   - 检查服务是否正常运行

4. **使用进程管理器**：
   - systemd（Linux）
   - Windows服务
   - Docker（自动重启）

## 📝 总结

**当前状态**：
- ✅ **Telegram Bot轮询有自动重连**，网络恢复后可以正常工作
- ⚠️ **监测任务和API调用没有重试机制**，网络中断时可能失败
- ⚠️ **中继服务长时间中断可能需要重新登录**

**建议**：
- 对于**短期网络中断**（< 1分钟），当前机制已经足够
- 对于**长期网络中断**，建议添加重试机制和健康检查
- 使用**云服务器部署**可以减少网络中断的影响

**结论**：
- ✅ Bot在网络恢复后**可以正常运转**
- ⚠️ 但中断期间的监测任务可能不完整
- ✅ 不会影响Bot的整体运行和后续功能
