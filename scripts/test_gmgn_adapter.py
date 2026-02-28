"""
测试GMGN适配器
"""
import asyncio
import sys
from pathlib import Path

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.adapters.gmgn import GMGNAdapter
from src.core.datasource import DataSourceMode


async def test():
    adapter = GMGNAdapter()
    token = "ukHH6c7mMyiWCf1b9pnWe25TSpkDDt3H5pQZgZ74J82"
    
    print("=" * 80)
    print(f"🧪 测试GMGN适配器: {token}")
    print("=" * 80)
    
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
    
    await adapter.close()


if __name__ == "__main__":
    asyncio.run(test())
