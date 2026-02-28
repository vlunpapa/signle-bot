"""
简单测试：使用GMGN适配器的浏览器模式获取K线数据
"""
import asyncio
import sys
from pathlib import Path

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.adapters.gmgn import GMGNAdapter
from src.core.datasource import DataSourceMode


async def test():
    token = sys.argv[1] if len(sys.argv) > 1 else "J948jWGHJsf13FWuZxWdajRuBXxPpgLy1hMCzisvBAGS"
    
    print("=" * 80)
    print(f"🧪 测试GMGN浏览器模式: {token}")
    print("=" * 80)
    
    # 创建适配器，启用浏览器模式
    adapter = GMGNAdapter(use_browser=True)
    
    try:
        klines = await adapter.get_data(
            token=token,
            mode=DataSourceMode.KLINE,
            intervals=["1m"],
            limit=10
        )
        
        print(f"\n✅ 获取到 {len(klines)} 根K线\n")
        
        for i, k in enumerate(klines[:5], 1):
            print(f"K线 #{i}:")
            print(f"  时间: {k.timestamp.strftime('%Y-%m-%d %H:%M:%S')}")
            print(f"  开盘: ${k.open:.10f}")
            print(f"  最高: ${k.high:.10f}")
            print(f"  最低: ${k.low:.10f}")
            print(f"  收盘: ${k.close:.10f}")
            print(f"  成交量(USD): ${k.volume:,.2f}")
            print()
        
        if len(klines) > 5:
            print(f"... 还有 {len(klines) - 5} 根K线未显示\n")
            
    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()
    finally:
        await adapter.close()


if __name__ == "__main__":
    print("\n💡 提示：")
    print("   1. 确保已安装Playwright: pip install playwright")
    print("   2. 安装浏览器: playwright install chromium")
    print("   3. 浏览器模式会自动绕过Cloudflare保护\n")
    
    asyncio.run(test())
