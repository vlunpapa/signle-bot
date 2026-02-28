"""
调试GMGN风格的交易解析
"""
import asyncio
import sys
import os
from pathlib import Path
from datetime import datetime

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.adapters.helius import HeliusAdapter
from src.core.datasource import DataSourceMode


async def debug_gmgn_transactions(token: str):
    """调试GMGN风格的交易解析"""
    print("=" * 80)
    print(f"🔍 调试GMGN风格交易解析: {token}")
    print("=" * 80)
    
    # 获取API密钥
    api_key = os.getenv("HELIUS_API_KEY")
    if not api_key:
        print("❌ HELIUS_API_KEY 环境变量未设置")
        return
    
    # 创建适配器
    adapter = HeliusAdapter(api_key=api_key)
    
    try:
        print(f"\n📊 获取过去10分钟的交易数据（GMGN风格）...")
        print("-" * 80)
        
        # 获取交易历史
        transactions = await adapter._get_transactions_via_getTransactionsForAddress_gmgn_style(token, minutes=10)
        
        print(f"✅ 成功获取 {len(transactions)} 笔交易\n")
        
        if not transactions:
            print("❌ 没有获取到交易数据")
            return
        
        # 统计交易信息
        total_volume = sum(tx.get("volume", 0) for tx in transactions)
        volume_gt_zero = sum(1 for tx in transactions if tx.get("volume", 0) > 0)
        volume_zero = sum(1 for tx in transactions if tx.get("volume", 0) == 0)
        
        print(f"📈 交易统计:")
        print(f"  总交易数: {len(transactions)}")
        print(f"  有成交量的交易: {volume_gt_zero}")
        print(f"  volume=0的交易: {volume_zero}")
        print(f"  总成交量: {total_volume:.2f}")
        print()
        
        # 显示前10笔交易的详细信息
        print("前10笔交易详情:")
        print("-" * 80)
        for i, tx in enumerate(transactions[:10], 1):
            price = tx.get("price", 0)
            volume = tx.get("volume", 0)
            timestamp = tx.get("timestamp", 0)
            signature = tx.get("signature", "")[:16] + "..."
            
            tx_time = datetime.fromtimestamp(timestamp) if timestamp else None
            time_str = tx_time.strftime("%H:%M:%S") if tx_time else "N/A"
            
            quote_volume = volume * price if price > 0 else 0
            
            print(f"交易 #{i}:")
            print(f"  时间: {time_str} (timestamp: {timestamp})")
            print(f"  价格: ${price:.10f}")
            print(f"  成交量: {volume:.2f}")
            print(f"  成交额(USD): ${quote_volume:.2f}")
            print(f"  签名: {signature}")
            print()
        
        # 按时间窗口分组
        print("\n📊 按时间窗口分组:")
        print("-" * 80)
        now = datetime.now()
        window_counts = {}
        window_volumes = {}
        
        for tx in transactions:
            timestamp = tx.get("timestamp", 0)
            if not timestamp:
                continue
            
            tx_time = datetime.fromtimestamp(timestamp)
            
            # 计算属于哪个1分钟窗口
            window_minute = tx_time.replace(second=0, microsecond=0)
            window_key = window_minute.strftime("%H:%M")
            
            if window_key not in window_counts:
                window_counts[window_key] = 0
                window_volumes[window_key] = 0.0
            
            window_counts[window_key] += 1
            volume = tx.get("volume", 0)
            price = tx.get("price", 0)
            window_volumes[window_key] += volume * price if price > 0 else 0
        
        # 按时间排序显示
        sorted_windows = sorted(window_counts.items())
        for window_key, count in sorted_windows:
            volume = window_volumes[window_key]
            print(f"  {window_key}: {count}笔交易, 成交量=${volume:,.2f}")
        
        print()
        print("=" * 80)
        
    except Exception as e:
        print(f"❌ 调试失败: {e}")
        import traceback
        traceback.print_exc()
    finally:
        await adapter.close()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python debug_gmgn_tx.py <CA地址>")
        sys.exit(1)
    
    token = sys.argv[1]
    asyncio.run(debug_gmgn_transactions(token))
