"""
测试GMGN风格的K线数据获取
"""
import asyncio
import sys
import os
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.adapters.helius import HeliusAdapter
from src.core.datasource import DataSourceMode


async def test_gmgn_kline(token: str):
    """测试GMGN风格的K线数据获取"""
    print("=" * 80)
    print(f"🧪 测试GMGN风格K线数据: {token}")
    print("=" * 80)
    
    # 获取API密钥
    api_key = os.getenv("HELIUS_API_KEY")
    if not api_key:
        print("❌ HELIUS_API_KEY 环境变量未设置")
        return
    
    # 创建适配器
    adapter = HeliusAdapter(api_key=api_key)
    
    try:
        print(f"\n📊 获取过去10分钟的10根K线数据（GMGN风格）...")
        print("-" * 80)
        
        # 使用GMGN风格获取数据
        klines = await adapter.get_data(
            token=token,
            mode=DataSourceMode.KLINE,
            intervals=["1m"],
            limit=10,
            gmgn_style=True
        )
        
        if not klines:
            print("❌ 未获取到K线数据")
            return
        
        print(f"✅ 成功获取 {len(klines)} 根K线数据\n")
        
        # 显示每根K线的详细信息
        for i, kline in enumerate(klines, 1):
            print(f"K线 #{i}:")
            print(f"  时间: {kline.timestamp.strftime('%Y-%m-%d %H:%M:%S')}")
            print(f"  开盘: ${kline.open:.10f}")
            print(f"  最高: ${kline.high:.10f}")
            print(f"  最低: ${kline.low:.10f}")
            print(f"  收盘: ${kline.close:.10f}")
            print(f"  成交量(USD): ${kline.volume:,.2f}")
            print(f"  成交额(USD): ${kline.quote_volume:,.2f}" if kline.quote_volume else "  成交额(USD): N/A")
            print()
        
        # 统计信息
        total_volume = sum(k.volume for k in klines)
        avg_price = sum(k.close for k in klines) / len(klines) if klines else 0
        min_price = min(k.low for k in klines) if klines else 0
        max_price = max(k.high for k in klines) if klines else 0
        
        print("-" * 80)
        print("📈 统计信息:")
        print(f"  总成交量(USD): ${total_volume:,.2f}")
        print(f"  平均价格: ${avg_price:.10f}")
        print(f"  最低价格: ${min_price:.10f}")
        print(f"  最高价格: ${max_price:.10f}")
        print(f"  价格区间: ${min_price:.10f} - ${max_price:.10f}")
        
        # 计算价格变化
        if len(klines) > 1:
            first_close = klines[0].close
            last_close = klines[-1].close
            price_change = last_close - first_close
            price_change_pct = (price_change / first_close * 100) if first_close > 0 else 0
            
            print(f"  价格变化: ${price_change:.10f} ({price_change_pct:+.2f}%)")
            print(f"  起始价格: ${first_close:.10f}")
            print(f"  结束价格: ${last_close:.10f}")
        
        print("=" * 80)
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
    finally:
        await adapter.close()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python test_gmgn_kline.py <CA地址>")
        sys.exit(1)
    
    token = sys.argv[1]
    asyncio.run(test_gmgn_kline(token))
