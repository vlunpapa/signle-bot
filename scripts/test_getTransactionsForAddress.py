"""
测试 getTransactionsForAddress 功能
"""
import asyncio
import os
import sys
from datetime import datetime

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
    level="DEBUG"  # 改为DEBUG以查看详细信息
)


async def test_getTransactionsForAddress():
    """测试 getTransactionsForAddress 功能"""
    # 从环境变量获取API密钥
    api_key = os.getenv("HELIUS_API_KEY")
    if not api_key:
        logger.error("请设置HELIUS_API_KEY环境变量")
        return
    
    # 测试CA
    test_ca = "982rmGDwnrekE1QjdMFGn7y6cm8ajaU5Ziq5BrZtpump"
    
    logger.info("="*60)
    logger.info("测试 getTransactionsForAddress")
    logger.info("="*60)
    logger.info(f"测试CA: {test_ca}")
    logger.info(f"测试时间: {datetime.now()}")
    logger.info("="*60)
    
    # 创建适配器
    adapter = HeliusAdapter(api_key=api_key)
    
    try:
        # 测试获取10分钟交易数据
        logger.info("\n📊 测试1: 使用 getTransactionsForAddress 获取10分钟交易数据")
        logger.info("-" * 60)
        
        transactions = await adapter._get_transactions_via_getTransactionsForAddress(
            test_ca, 
            minutes=10
        )
        
        if transactions:
            logger.info(f"✅ 成功获取 {len(transactions)} 笔交易")
            
            # 显示前5笔交易的详细信息
            logger.info("\n📋 前5笔交易详情:")
            for i, tx in enumerate(transactions[:5], 1):
                logger.info(f"\n  交易 #{i}:")
                logger.info(f"    - 价格: {tx.get('price', 0):.8f}")
                logger.info(f"    - 交易量: {tx.get('volume', 0):.6f}")
                logger.info(f"    - 时间戳: {tx.get('timestamp', 0)}")
                if tx.get('signature'):
                    logger.info(f"    - 签名: {tx['signature'][:16]}...")
            
            # 计算统计信息
            total_volume = sum(tx.get('volume', 0) for tx in transactions)
            avg_price = sum(tx.get('price', 0) for tx in transactions) / len(transactions) if transactions else 0
            
            logger.info(f"\n📈 统计信息:")
            logger.info(f"    - 总交易数: {len(transactions)}")
            logger.info(f"    - 总交易量: {total_volume:.6f}")
            logger.info(f"    - 平均价格: {avg_price:.8f}")
            
        else:
            logger.warning("⚠️  未获取到交易数据")
        
        # 测试与现有方法的对比
        logger.info("\n📊 测试2: 对比 getTransactionsForAddress 和 RPC两步方式")
        logger.info("-" * 60)
        
        import time
        
        # 测试 getTransactionsForAddress
        start_time = time.time()
        tx1 = await adapter._get_transactions_via_getTransactionsForAddress(test_ca, minutes=10)
        time1 = time.time() - start_time
        
        # 测试 RPC两步方式
        start_time = time.time()
        tx2 = await adapter._get_transactions_via_rpc(test_ca, minutes=10)
        time2 = time.time() - start_time
        
        logger.info(f"\n⏱️  性能对比:")
        logger.info(f"    getTransactionsForAddress: {len(tx1)}笔, {time1:.2f}秒")
        logger.info(f"    RPC两步方式: {len(tx2)}笔, {time2:.2f}秒")
        logger.info(f"    性能提升: {((time2 - time1) / time2 * 100):.1f}%")
        
        # 测试数据一致性
        logger.info(f"\n🔍 数据一致性检查:")
        logger.info(f"    getTransactionsForAddress交易数: {len(tx1)}")
        logger.info(f"    RPC两步方式交易数: {len(tx2)}")
        
        if len(tx1) == len(tx2):
            logger.info("    ✅ 交易数量一致")
        else:
            logger.warning(f"    ⚠️  交易数量不一致，差异: {abs(len(tx1) - len(tx2))}")
        
    except Exception as e:
        logger.error(f"测试失败: {e}")
        import traceback
        logger.error(traceback.format_exc())
    finally:
        # 关闭会话
        if adapter.session and not adapter.session.closed:
            await adapter.session.close()


if __name__ == "__main__":
    asyncio.run(test_getTransactionsForAddress())
