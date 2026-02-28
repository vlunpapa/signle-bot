"""
检查指定代币是否被机器人处理，并显示分析结果
"""
import asyncio
import sys
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from loguru import logger
from dotenv import load_dotenv
import os

# 加载环境变量
env_path = project_root / ".env"
try:
    load_dotenv(dotenv_path=env_path, override=True)
except Exception as e:
    print(f"加载.env失败: {e}")

from src.adapters.helius import HeliusAdapter
from src.strategies.engine import StrategyEngine
from src.core.config import ConfigManager
from src.core.alert_tracker import get_alert_tracker
from src.core.datasource import DataSourceMode

# 配置日志
logger.remove()
logger.add(sys.stdout, level="INFO", format="{time:HH:mm:ss} | {level} | {message}")


async def check_token(token_address: str):
    """检查代币并显示分析结果"""
    logger.info(f"🔍 检查代币: {token_address}")
    
    # 获取Helius API密钥
    helius_api_key = os.getenv("HELIUS_API_KEY")
    if not helius_api_key:
        logger.error("❌ HELIUS_API_KEY 未配置")
        return
    
    logger.info(f"✅ Helius API密钥已加载: {helius_api_key[:20]}...")
    
    # 初始化适配器
    adapter = HeliusAdapter(api_key=helius_api_key)
    
    # 1. 检查代币是否存在
    logger.info("\n📊 步骤1: 检查代币基本信息...")
    try:
        is_available = await adapter.is_available(token_address)
        if is_available:
            logger.info(f"✅ 代币存在且可用")
            
            # 获取元数据
            metadata = await adapter._get_token_metadata(token_address)
            if metadata:
                logger.info(f"   符号: {metadata.get('symbol', 'N/A')}")
                logger.info(f"   名称: {metadata.get('name', 'N/A')}")
                logger.info(f"   小数位数: {metadata.get('decimals', 'N/A')}")
        else:
            logger.warning("⚠️ 代币不可用或不存在")
            return
    except Exception as e:
        logger.error(f"❌ 获取代币信息失败: {e}")
        import traceback
        traceback.print_exc()
        return
    
    # 2. 获取当前价格
    logger.info("\n💰 步骤2: 获取当前价格...")
    try:
        price = await adapter._get_current_price(token_address)
        if price:
            logger.info(f"✅ 当前价格: ${price:,.10f}")
        else:
            logger.warning("⚠️ 无法获取价格信息")
    except Exception as e:
        logger.error(f"❌ 获取价格失败: {e}")
        import traceback
        traceback.print_exc()
    
    # 3. 获取K线数据（10分钟，1分钟K线）
    logger.info("\n📈 步骤3: 获取K线数据（最近10分钟，1分钟K线）...")
    try:
        kline_data = await adapter.get_data(
            token=token_address,
            mode=DataSourceMode.KLINE,
            intervals=["1m"]
        )
        if kline_data and len(kline_data) > 0:
            logger.info(f"✅ 获取到 {len(kline_data)} 根K线")
            for i, kline in enumerate(kline_data[-5:], 1):  # 只显示最后5根
                logger.info(
                    f"   K线{i}: O={kline.open:.8f}, H={kline.high:.8f}, "
                    f"L={kline.low:.8f}, C={kline.close:.8f}, V={kline.volume:.2f}"
                )
        else:
            logger.warning("⚠️ 无法获取K线数据")
            kline_data = []
    except Exception as e:
        logger.error(f"❌ 获取K线数据失败: {e}")
        kline_data = []
    
    # 4. 策略分析
    if kline_data and len(kline_data) >= 5:
        logger.info("\n🎯 步骤4: 执行策略分析...")
        try:
            config = ConfigManager()
            strategy_engine = StrategyEngine(config)
            
            # 模拟用户策略（启用所有策略）
            user_strategies = ["量增价升", "5分钟交易量告警", "外源性爆发二段告警"]
            
            # 执行策略
            results = strategy_engine.analyze(
                token=token_address,
                kline_data=kline_data,
                strategies=user_strategies
            )
            
            if results:
                logger.info(f"✅ 策略分析完成，共 {len(results)} 个结果")
                for result in results:
                    logger.info(f"\n📢 策略: {result.strategy_name}")
                    logger.info(f"   信号强度: {result.signal_strength}")
                    logger.info(f"   触发条件: {result.trigger_condition}")
                    logger.info(f"   消息: {result.message}")
            else:
                logger.info("ℹ️ 没有策略被触发")
        except Exception as e:
            logger.error(f"❌ 策略分析失败: {e}")
            import traceback
            traceback.print_exc()
    else:
        logger.warning("⚠️ K线数据不足，跳过策略分析（需要至少5根K线）")
    
    # 5. 检查告警历史
    logger.info("\n📋 步骤5: 检查告警历史...")
    try:
        alert_tracker = get_alert_tracker()
        alert_count = alert_tracker.get_24h_alert_count(token_address)
        logger.info(f"✅ 近24小时告警次数: {alert_count}次")
        
        # 检查是否应该告警（去重检查）
        should_alert, seconds_since = alert_tracker.should_alert(token_address)
        if should_alert:
            logger.info(f"✅ 可以发送告警（距离上次告警已超过10分钟）")
        else:
            logger.info(f"⚠️ 不能发送告警（距离上次告警仅 {seconds_since:.0f} 秒，需等待10分钟）")
    except Exception as e:
        logger.error(f"❌ 检查告警历史失败: {e}")
        import traceback
        traceback.print_exc()
    
    # 6. 关闭适配器
    try:
        await adapter.close()
    except:
        pass
    
    logger.info("\n✅ 检查完成！")


if __name__ == "__main__":
    # 从命令行参数获取代币地址，如果没有则使用默认值
    if len(sys.argv) > 1:
        token = sys.argv[1]
    else:
        token = "CSgZAeiJzhJaxRtJw1kLADwc17NSvBB8LMBhYhfpBAGS"
    
    asyncio.run(check_token(token))
