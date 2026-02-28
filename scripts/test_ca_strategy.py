"""
测试特定CA的K线数据是否能触发外源性爆发二段告警策略
"""
import asyncio
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from loguru import logger
from src.adapters.helius import HeliusAdapter
from src.strategies.engine import StrategyEngine, BuiltinStrategies
from src.core.datasource import DataSourceMode
from src.core.config import ConfigManager

# 配置日志
logger.remove()
logger.add(
    sys.stdout,
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>",
    level="INFO"
)


async def test_ca_strategy():
    """测试特定CA的策略触发"""
    
    # 测试CA
    ca_address = "BBSAW49Sru7jiSajWVKTSWs39psrjjHbMMtWGWTJBAGS"
    
    # 目标时间段：16:50-17:00
    target_end_str = "2026-01-16 17:00:00"
    target_start_str = "2026-01-16 16:50:00"
    target_end = datetime.strptime(target_end_str, "%Y-%m-%d %H:%M:%S")
    target_start = datetime.strptime(target_start_str, "%Y-%m-%d %H:%M:%S")
    
    # 计算需要获取多少分钟的数据（从目标开始时间到现在）
    now = datetime.now()
    minutes_needed = int((now - target_start).total_seconds() / 60) + 5  # 多获取5分钟作为缓冲
    
    logger.info(f"=" * 80)
    logger.info(f"测试CA: {ca_address}")
    logger.info(f"目标时间段: {target_start_str} 到 {target_end_str}")
    logger.info(f"当前时间: {now.strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info(f"需要获取过去 {minutes_needed} 分钟的数据")
    logger.info(f"=" * 80)
    
    # 初始化Helius适配器
    helius_api_key = os.getenv("HELIUS_API_KEY")
    if not helius_api_key:
        logger.error("❌ HELIUS_API_KEY环境变量未配置")
        return
    
    adapter = HeliusAdapter(api_key=helius_api_key)
    logger.info(f"✅ Helius适配器初始化成功")
    
    # 获取足够长的历史K线数据
    logger.info(f"\n📊 步骤1: 获取过去 {minutes_needed} 分钟的K线数据...")
    try:
        klines = await adapter.get_data(
            token=ca_address,
            mode=DataSourceMode.KLINE,
            intervals=["1m"],
            limit=minutes_needed
        )
        
        if not klines:
            logger.error("❌ 未获取到K线数据")
            return
        
        if not isinstance(klines, list):
            klines = [klines]
        
        logger.info(f"✅ 成功获取 {len(klines)} 根K线数据")
        
        # 按时间排序
        klines = sorted(klines, key=lambda x: x.timestamp)
        
        # 过滤出目标时间段（16:50-17:00）的K线数据
        target_klines = [
            k for k in klines
            if target_start <= k.timestamp <= target_end
        ]
        
        logger.info(f"\n📊 数据统计:")
        logger.info(f"  总K线数: {len(klines)}")
        logger.info(f"  目标时间段K线数: {len(target_klines)}")
        
        if klines:
            first_time = klines[0].timestamp
            last_time = klines[-1].timestamp
            logger.info(f"  实际时间范围: {first_time.strftime('%H:%M:%S')} 到 {last_time.strftime('%H:%M:%S')}")
        
        if not target_klines:
            logger.warning(f"\n⚠️  未找到目标时间段（16:50-17:00）的K线数据")
            logger.warning(f"   将使用所有可用的K线数据进行测试")
            target_klines = klines[:10]  # 使用前10根作为替代
        
        # 显示目标时间段的K线数据详情
        logger.info(f"\n📈 目标时间段（16:50-17:00）K线数据详情:")
        logger.info(f"{'序号':<6} {'时间':<20} {'开盘':<15} {'最高':<15} {'最低':<15} {'收盘':<15} {'成交量':<20}")
        logger.info("-" * 110)
        
        for i, kline in enumerate(target_klines, 1):
            time_str = kline.timestamp.strftime("%Y-%m-%d %H:%M:%S")
            logger.info(
                f"{i:<6} {time_str:<20} {kline.open:<15.8f} {kline.high:<15.8f} "
                f"{kline.low:<15.8f} {kline.close:<15.8f} {kline.volume:<20.2f}"
            )
        
        # 使用目标时间段的K线数据
        klines = target_klines
        
    except Exception as e:
        logger.error(f"❌ 获取K线数据失败: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return
    
    # 执行策略分析
    logger.info(f"\n🔍 步骤2: 执行外源性爆发二段告警策略分析...")
    try:
        # 直接使用BuiltinStrategies，不需要StrategyEngine
        # 调用外源性爆发二段告警策略
        result = await BuiltinStrategies.external_burst_phase2(
            klines=klines,
            m=3,
            k=1.8,
            min_volume_hits=1
        )
        
        if result:
            logger.info(f"\n🚀 策略触发成功！")
            logger.info(f"=" * 80)
            logger.info(f"策略名称: {result.strategy_name}")
            logger.info(f"代币: {result.token}")
            logger.info(f"信号强度: {result.signal_strength}")
            logger.info(f"\n消息内容:")
            logger.info(result.message)
            logger.info(f"\n策略参数:")
            logger.info(f"  - m (历史K线数量): {result.data.get('m', 'N/A')}")
            logger.info(f"  - k (成交量倍数): {result.data.get('k', 'N/A')}")
            logger.info(f"  - min_volume_hits (最小放量次数): {result.data.get('min_volume_hits', 'N/A')}")
            logger.info(f"  - window_size (窗口大小): {result.data.get('window_size', 'N/A')}")
            logger.info(f"  - used_klines (使用的K线数量): {result.data.get('used_klines', 'N/A')}")
            logger.info(f"=" * 80)
        else:
            logger.info(f"\n❌ 策略未触发")
            logger.info(f"=" * 80)
            logger.info(f"原因分析:")
            
            # 检查数据是否足够
            if len(klines) < 6:
                logger.warning(f"  - K线数据不足: 需要至少6根，实际{len(klines)}根")
            
            # 检查价格趋势
            if len(klines) >= 3:
                # 检查是否有连续3根上涨
                consecutive_rises = 0
                max_consecutive = 0
                for i in range(1, len(klines)):
                    if klines[i].close > klines[i-1].close:
                        consecutive_rises += 1
                        max_consecutive = max(max_consecutive, consecutive_rises)
                    else:
                        consecutive_rises = 0
                
                logger.info(f"  - 最大连续上涨K线数: {max_consecutive}")
                if max_consecutive < 3:
                    logger.warning(f"  - 价格条件不满足: 需要连续3根上涨K线")
            
            # 检查成交量
            if len(klines) >= 4:
                # 计算成交量放大情况
                m = 3
                k = 1.8
                volume_hits = 0
                
                for i in range(m, len(klines)):
                    # 计算前m根K线的平均成交量
                    prev_avg_volume = sum(klines[j].volume for j in range(i-m, i)) / m
                    current_volume = klines[i].volume
                    
                    if prev_avg_volume > 0 and current_volume > prev_avg_volume * k:
                        volume_hits += 1
                        logger.info(f"  - K线{i+1}成交量放大: {current_volume:.2f} > {prev_avg_volume * k:.2f} (前{m}根均量×{k})")
                
                logger.info(f"  - 成交量放大次数: {volume_hits}")
                if volume_hits < 1:
                    logger.warning(f"  - 成交量条件不满足: 需要至少1次成交量放大（>{m}根均量的{k}倍）")
            
            logger.info(f"=" * 80)
            
    except Exception as e:
        logger.error(f"❌ 策略分析失败: {e}")
        import traceback
        logger.error(traceback.format_exc())


if __name__ == "__main__":
    asyncio.run(test_ca_strategy())
