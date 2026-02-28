# Helius适配器和API密钥传递优化

## 优化内容

### 1. HeliusAdapter初始化优化

**位置**: `src/adapters/helius.py`

**改进**:
- ✅ 添加严格的API密钥验证（如果未配置会抛出异常）
- ✅ 清理API密钥（去除首尾空格）
- ✅ 验证API密钥长度（至少10字符）
- ✅ 添加详细的初始化日志

**代码**:
```python
def __init__(self, api_key: Optional[str] = None):
    # 优先使用传入的API密钥
    if api_key:
        self.api_key = api_key.strip() if isinstance(api_key, str) else None
    else:
        # 从环境变量读取
        env_key = os.getenv("HELIUS_API_KEY")
        self.api_key = env_key.strip() if env_key else None
    
    # 验证API密钥
    if not self.api_key:
        logger.error("❌ Helius API密钥未配置！")
        raise ValueError("Helius API密钥未配置，适配器无法正常工作")
    elif len(self.api_key) < 10:
        logger.warning(f"⚠️  Helius API密钥长度异常（{len(self.api_key)}字符），可能配置错误")
    else:
        logger.info(f"✅ Helius适配器初始化成功，API密钥: {self.api_key[:8]}...{self.api_key[-4:]}")
```

### 2. main.py初始化优化

**位置**: `main.py`

**改进**:
- ✅ 验证API密钥存在且长度合理
- ✅ 清理API密钥（去除首尾空格）
- ✅ 在适配器初始化失败时抛出异常（防止Bot启动但无法工作）
- ✅ 添加详细的错误日志

**代码**:
```python
helius_api_key = os.getenv("HELIUS_API_KEY")

# 验证并清理API密钥
if helius_api_key:
    helius_api_key = helius_api_key.strip()
    if len(helius_api_key) < 10:
        logger.error(f"❌ Helius API密钥长度异常（{len(helius_api_key)}字符），可能配置错误")
        raise ValueError("Helius API密钥配置错误，长度不足")
    logger.info(f"✅ Helius API密钥已加载: {helius_api_key[:8]}...{helius_api_key[-4:]}")
else:
    logger.error("❌ 未配置HELIUS_API_KEY环境变量！")
    raise ValueError("HELIUS_API_KEY环境变量未配置，无法初始化Helius适配器")

# 初始化适配器（会验证API密钥）
try:
    helius_adapter = HeliusAdapter(api_key=helius_api_key)
    adapters = {
        "helius": helius_adapter,
        "dexscreener": DexScreenerAdapter()
    }
    logger.info("✅ 数据源适配器已初始化：Helius(Solana主要数据源) + DexScreener(回退数据源)")
except ValueError as e:
    logger.error(f"❌ Helius适配器初始化失败: {e}")
    raise
```

### 3. MessageListener适配器验证优化

**位置**: `src/bot/listener.py`

**改进**:
- ✅ 验证传入的Helius适配器是否配置了API密钥
- ✅ 如果自动创建适配器，验证环境变量是否存在
- ✅ 添加详细的验证日志

**代码**:
```python
if adapters:
    self.adapters = adapters
    # 验证Helius适配器的API密钥
    helius_adapter = adapters.get("helius")
    if helius_adapter and isinstance(helius_adapter, HeliusAdapter):
        if not helius_adapter.api_key:
            logger.error("❌ 传入的Helius适配器没有配置API密钥！")
            raise ValueError("Helius适配器API密钥未配置")
        logger.info(f"✅ 使用传入的数据源适配器，Helius API密钥: {helius_adapter.api_key[:8]}...{helius_adapter.api_key[-4:]}")
else:
    # 自动创建适配器时也验证API密钥
    helius_api_key = os.getenv("HELIUS_API_KEY")
    if not helius_api_key:
        logger.error("❌ 未配置HELIUS_API_KEY环境变量，无法创建Helius适配器")
        raise ValueError("HELIUS_API_KEY环境变量未配置")
    
    helius_api_key = helius_api_key.strip()
    try:
        helius_adapter = HeliusAdapter(api_key=helius_api_key)
        self.adapters = {
            "dexscreener": DexScreenerAdapter(),
            "helius": helius_adapter
        }
        logger.info(f"✅ 自动创建数据源适配器，Helius API密钥: {helius_api_key[:8]}...{helius_api_key[-4:]}")
    except ValueError as e:
        logger.error(f"❌ 自动创建Helius适配器失败: {e}")
        raise
```

### 4. get_data方法优化

**位置**: `src/adapters/helius.py`

**改进**:
- ✅ 双重验证API密钥（防止初始化后API密钥被意外清空）
- ✅ 验证API密钥格式（基本检查）
- ✅ 添加详细的错误日志

**代码**:
```python
# 双重验证API密钥（防止初始化后API密钥被意外清空）
if not self.api_key:
    logger.error("❌ Helius API密钥未配置，无法获取数据")
    logger.error(f"   当前适配器状态: api_key={self.api_key}, token={token}")
    return [] if mode == DataSourceMode.KLINE else None

# 验证API密钥格式（基本检查）
if len(self.api_key) < 10:
    logger.error(f"❌ Helius API密钥格式异常（长度{len(self.api_key)}），无法获取数据")
    return [] if mode == DataSourceMode.KLINE else None
```

## 优化效果

### 问题解决

1. **API密钥未配置问题**: ✅ 解决
   - 在初始化时严格验证，如果未配置会抛出异常
   - Bot无法启动，避免运行时错误

2. **API密钥传递问题**: ✅ 解决
   - 在多个层级验证API密钥是否正确传递
   - 添加详细的日志，便于排查问题

3. **API密钥格式问题**: ✅ 解决
   - 验证API密钥长度（至少10字符）
   - 清理API密钥（去除首尾空格）

### 错误处理改进

1. **初始化阶段**: 如果API密钥未配置，Bot无法启动（fail-fast）
2. **运行时阶段**: 双重验证API密钥，防止意外清空
3. **日志改进**: 添加详细的错误信息和排查建议

## 测试建议

1. **测试API密钥未配置**: 移除`HELIUS_API_KEY`环境变量，验证Bot是否无法启动
2. **测试API密钥格式错误**: 设置一个过短的API密钥，验证是否抛出异常
3. **测试API密钥正确配置**: 设置正确的API密钥，验证Bot正常启动并获取数据

## 注意事项

1. **不降级策略**: 如果Helius API密钥未配置，Bot无法启动（不降级到DexScreener）
2. **环境变量**: 确保`.env`文件或系统环境变量中正确设置`HELIUS_API_KEY`
3. **API密钥格式**: Helius API密钥通常是UUID格式（36字符），但至少需要10字符
