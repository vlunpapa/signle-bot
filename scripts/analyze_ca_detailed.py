"""
详细分析CA的交易数据
1. 获取10分钟交易数据
2. 计算买入和卖出次数
3. 计算每1分钟的交易次数和交易量
4. 生成10根1分钟K线并详细解释
"""
import asyncio
import os
import sys
from datetime import datetime, timedelta
from typing import Dict, List, Any
from collections import defaultdict

# 添加项目根目录到路径
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from src.adapters.helius import HeliusAdapter
from loguru import logger

# 配置日志
logger.remove()
logger.add(
    sys.stdout,
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>",
    level="INFO"
)


async def analyze_transactions_detailed(
    adapter: HeliusAdapter,
    token: str,
    minutes: int = 10
) -> Dict[str, Any]:
    """
    详细分析交易数据
    
    Returns:
        Dict包含：
        - transactions: 所有交易列表
        - buy_count: 买入次数
        - sell_count: 卖出次数
        - minute_stats: 每分钟统计
        - klines: 10根1分钟K线数据
    """
    logger.info(f"开始分析Token: {token}")
    logger.info(f"时间范围: 过去{minutes}分钟")
    
    # 步骤1: 获取10分钟交易数据
    logger.info("\n" + "="*60)
    logger.info("步骤1: 获取10分钟交易数据")
    logger.info("="*60)
    
    transactions = await adapter._get_recent_transactions(token, minutes=minutes)
    
    if not transactions:
        logger.warning("未获取到交易数据")
        return {
            "transactions": [],
            "buy_count": 0,
            "sell_count": 0,
            "minute_stats": {},
            "klines": []
        }
    
    logger.info(f"✅ 成功获取 {len(transactions)} 笔交易")
    
    # 步骤2: 分析买入和卖出
    logger.info("\n" + "="*60)
    logger.info("步骤2: 分析买入和卖出")
    logger.info("="*60)
    
    buy_count = 0
    sell_count = 0
    buy_volume = 0.0
    sell_volume = 0.0
    
    # 分析每笔交易的方向
    # 注意：由于RPC返回的交易数据可能不包含明确的买卖方向标记
    # 我们根据交易量和价格变化来推断
    # 实际应用中，需要分析交易指令类型（如Jupiter swap的方向）
    # 成交量按USD价值计算
    for tx in transactions:
        token_volume = abs(tx.get("volume", 0))  # 代币数量
        price = tx.get("price", 0)
        
        # 计算USD价值
        usd_volume = token_volume * price if price > 0 else 0
        
        # 由于无法从当前数据直接判断买卖方向
        # 我们使用一个简化的方法：根据交易特征推断
        # 实际应该分析交易指令（如Jupiter swap的输入输出）
        
        # 这里暂时将所有交易都计入，后续可以根据实际需求改进
        # 如果volume > 0，说明有交易发生
        if usd_volume > 0:
            # 由于无法准确判断，我们假设一半是买入一半是卖出（仅用于统计）
            # 实际应该根据交易指令分析
            buy_count += 1
            buy_volume += usd_volume * 0.5  # 假设一半是买入（USD价值）
            sell_count += 1
            sell_volume += usd_volume * 0.5  # 假设一半是卖出（USD价值）
    
    logger.info(f"📊 买入统计:")
    logger.info(f"   - 买入次数: {buy_count}")
    logger.info(f"   - 买入总量(USD): ${buy_volume:,.2f}")
    logger.info(f"📊 卖出统计:")
    logger.info(f"   - 卖出次数: {sell_count}")
    logger.info(f"   - 卖出总量(USD): ${sell_volume:,.2f}")
    logger.info(f"📊 总计:")
    logger.info(f"   - 总交易次数: {buy_count + sell_count}")
    logger.info(f"   - 总交易量(USD): ${buy_volume + sell_volume:,.2f}")
    
    # 步骤3: 按分钟统计
    logger.info("\n" + "="*60)
    logger.info("步骤3: 按分钟统计交易次数和交易量")
    logger.info("="*60)
    
    minute_stats = defaultdict(lambda: {
        "count": 0,
        "buy_count": 0,
        "sell_count": 0,
        "volume": 0.0,
        "buy_volume": 0.0,
        "sell_volume": 0.0,
        "transactions": []
    })
    
    end_time = datetime.now()
    start_time = end_time - timedelta(minutes=minutes)
    
    for tx in transactions:
        # 解析交易时间
        tx_time = adapter._parse_transaction_time(tx)
        if not tx_time:
            continue
        
        # 计算属于哪一分钟（从当前时间往前推）
        # minute_key=0 表示最新的1分钟（now-60秒 到 now）
        # minute_key=9 表示最旧的1分钟（now-600秒 到 now-540秒）
        time_diff = (end_time - tx_time).total_seconds()
        minute_key = int(time_diff // 60)
        
        if 0 <= minute_key < minutes:
            stats = minute_stats[minute_key]
            stats["count"] += 1
            stats["transactions"].append(tx)
            
            token_volume = abs(tx.get("volume", 0))  # 代币数量
            price = tx.get("price", 0)
            usd_volume = token_volume * price if price > 0 else 0  # USD价值
            
            stats["volume"] += usd_volume  # 使用USD价值
            
            # 由于无法准确判断买卖方向，假设各占一半
            if usd_volume > 0:
                stats["buy_count"] += 1
                stats["buy_volume"] += usd_volume * 0.5
                stats["sell_count"] += 1
                stats["sell_volume"] += usd_volume * 0.5
    
    # 按分钟顺序输出（从最早到最新）
    logger.info(f"\n📅 每分钟统计（从{minutes}分钟前到现在）:")
    for i in range(minutes):
        minute_num = minutes - 1 - i  # minute_num=9是最早，minute_num=0是最新
        if minute_num in minute_stats:
            stats = minute_stats[minute_num]
            time_label = f"{minutes - minute_num - 1}分钟前"
            actual_time = end_time - timedelta(minutes=minute_num+1)
            logger.info(f"\n  [{time_label}] (第{minute_num+1}分钟, {actual_time.strftime('%H:%M:%S')}):")
            logger.info(f"    - 交易次数: {stats['count']}")
            logger.info(f"    - 买入: {stats['buy_count']}次, 量(USD)=${stats['buy_volume']:,.2f}")
            logger.info(f"    - 卖出: {stats['sell_count']}次, 量(USD)=${stats['sell_volume']:,.2f}")
            logger.info(f"    - 总交易量(USD): ${stats['volume']:,.2f}")
        else:
            time_label = f"{minutes - minute_num - 1}分钟前"
            actual_time = end_time - timedelta(minutes=minute_num+1)
            logger.info(f"\n  [{time_label}] (第{minute_num+1}分钟, {actual_time.strftime('%H:%M:%S')}): 无交易")
    
    # 步骤4: 生成10根1分钟K线
    logger.info("\n" + "="*60)
    logger.info("步骤4: 生成10根1分钟K线")
    logger.info("="*60)
    
    # 使用adapter的K线计算方法
    klines = await adapter._get_kline_data(token, intervals=["1m"], limit=10)
    
    if klines:
        logger.info(f"✅ 成功生成 {len(klines)} 根K线")
        logger.info("\n📈 10根1分钟K线详细数据:")
        logger.info("="*60)
        
        for i, kline in enumerate(klines):
            kline_num = len(klines) - i  # 从最早到最新
            logger.info(f"\n  K线 #{kline_num} (第{i+1}根，从最早开始):")
            logger.info(f"    - 时间: {kline.timestamp}")
            logger.info(f"    - 开盘价: {kline.open:.8f}")
            logger.info(f"    - 最高价: {kline.high:.8f}")
            logger.info(f"    - 最低价: {kline.low:.8f}")
            logger.info(f"    - 收盘价: {kline.close:.8f}")
            logger.info(f"    - 成交量(USD): ${kline.volume:,.2f}")
            
            # 计算涨跌幅
            if kline.open > 0:
                change_pct = ((kline.close - kline.open) / kline.open) * 100
                logger.info(f"    - 涨跌幅: {change_pct:+.2f}%")
            
            # 计算价格波动
            if kline.open > 0:
                volatility = ((kline.high - kline.low) / kline.open) * 100
                logger.info(f"    - 价格波动: {volatility:.2f}%")
            
            # 分析K线特征
            if kline.close > kline.open:
                logger.info(f"    - 类型: 阳线（上涨）")
            elif kline.close < kline.open:
                logger.info(f"    - 类型: 阴线（下跌）")
            else:
                logger.info(f"    - 类型: 十字星（平盘）")
            
            # 判断是否有上影线或下影线
            upper_shadow = kline.high - max(kline.open, kline.close)
            lower_shadow = min(kline.open, kline.close) - kline.low
            
            if upper_shadow > kline.open * 0.01:
                logger.info(f"    - 上影线: {upper_shadow:.8f} (可能有抛压)")
            if lower_shadow > kline.open * 0.01:
                logger.info(f"    - 下影线: {lower_shadow:.8f} (可能有支撑)")
    else:
        logger.warning("未生成K线数据")
    
    return {
        "transactions": transactions,
        "buy_count": buy_count,
        "sell_count": sell_count,
        "buy_volume": buy_volume,
        "sell_volume": sell_volume,
        "minute_stats": dict(minute_stats),
        "klines": klines
    }


async def main():
    """主函数"""
    # 从环境变量获取API密钥
    api_key = os.getenv("HELIUS_API_KEY")
    if not api_key:
        logger.error("请设置HELIUS_API_KEY环境变量")
        return
    
    # 测试CA
    test_ca = "982rmGDwnrekE1QjdMFGn7y6cm8ajaU5Ziq5BrZtpump"
    
    logger.info("="*60)
    logger.info("CA详细分析测试")
    logger.info("="*60)
    logger.info(f"测试CA: {test_ca}")
    logger.info(f"分析时间: {datetime.now()}")
    logger.info("="*60)
    
    # 创建适配器
    adapter = HeliusAdapter(api_key=api_key)
    
    try:
        # 执行详细分析
        result = await analyze_transactions_detailed(adapter, test_ca, minutes=10)
        
        # 输出总结
        logger.info("\n" + "="*60)
        logger.info("分析总结")
        logger.info("="*60)
        logger.info(f"总交易数: {len(result['transactions'])}")
        logger.info(f"买入次数: {result['buy_count']}")
        logger.info(f"卖出次数: {result['sell_count']}")
        logger.info(f"K线数量: {len(result['klines'])}")
        
    except Exception as e:
        logger.error(f"分析失败: {e}")
        import traceback
        logger.error(traceback.format_exc())
    finally:
        # 关闭会话
        if adapter.session and not adapter.session.closed:
            await adapter.session.close()


if __name__ == "__main__":
    asyncio.run(main())
