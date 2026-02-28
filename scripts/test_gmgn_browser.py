"""
测试GMGN适配器的浏览器模式
使用Playwright通过浏览器获取K线数据，绕过Cloudflare保护
"""
import asyncio
import sys
from pathlib import Path

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.adapters.gmgn import GMGNAdapter
from src.core.datasource import DataSourceMode


async def test():
    # 创建GMGN适配器，启用浏览器模式
    adapter = GMGNAdapter(use_browser=True)
    
    # 从命令行参数获取token，如果没有则使用默认值
    token = sys.argv[1] if len(sys.argv) > 1 else "J948jWGHJsf13FWuZxWdajRuBXxPpgLy1hMCzisvBAGS"
    
    print("=" * 80)
    print(f"🧪 测试GMGN适配器（浏览器模式）: {token}")
    print("=" * 80)
    print()
    
    try:
        klines = await adapter.get_data(
            token=token,
            mode=DataSourceMode.KLINE,
            intervals=["1m"],
            limit=10
        )
        
        print(f"✅ 获取到 {len(klines)} 根K线\n")
        
        if klines:
            print("前5根K线数据：")
            print("-" * 80)
            for i, k in enumerate(klines[:5], 1):
                print(f"\nK线 #{i}:")
                print(f"  时间: {k.timestamp.strftime('%Y-%m-%d %H:%M:%S')}")
                print(f"  开盘: ${k.open:.10f}")
                print(f"  最高: ${k.high:.10f}")
                print(f"  最低: ${k.low:.10f}")
                print(f"  收盘: ${k.close:.10f}")
                print(f"  成交量(USD): ${k.volume:,.2f}")
                if k.quote_volume:
                    print(f"  成交额(USD): ${k.quote_volume:,.2f}")
            
            # 计算量价指标
            if len(klines) >= 2:
                print("\n" + "=" * 80)
                print("量价分析：")
                print("-" * 80)
                
                latest = klines[-1]
                prev = klines[-2]
                
                price_change = (latest.close - latest.open) / latest.open if latest.open > 0 else 0
                price_change_pct = price_change * 100
                
                avg_volume = sum(k.volume for k in klines[:-1]) / (len(klines) - 1) if len(klines) > 1 else latest.volume
                volume_change = (latest.volume - prev.volume) / prev.volume if prev.volume > 0 else 0
                volume_change_pct = volume_change * 100
                
                print(f"最新K线价格变化: {price_change_pct:+.2f}%")
                print(f"最新K线成交量: ${latest.volume:,.2f}")
                print(f"平均成交量: ${avg_volume:,.2f}")
                print(f"成交量变化: {volume_change_pct:+.2f}%")
                
                # 量增价升判断
                if latest.volume > avg_volume * 1.5 and price_change > 0:
                    print("\n🚀 检测到量增价升信号！")
                elif latest.volume > avg_volume * 2.0 and price_change < 0:
                    print("\n⚠️  检测到高量见顶信号！")
        else:
            print("❌ 未获取到K线数据")
    
    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        await adapter.close()


if __name__ == "__main__":
    asyncio.run(test())
