"""
调试CA的时间戳分布，检查时间过滤是否正确
"""
import sys
import os
import re
from datetime import datetime
from pathlib import Path

def analyze_timestamps(ca_address, log_file="logs/bot.log"):
    """分析CA的时间戳分布"""
    log_file_path = Path(log_file)
    
    if not log_file_path.exists():
        print(f"日志文件不存在: {log_file}")
        return
    
    print("=" * 80)
    print(f"分析CA时间戳分布: {ca_address}")
    print("=" * 80)
    
    with open(log_file_path, 'r', encoding='utf-8', errors='ignore') as f:
        lines = f.readlines()
    
    # 查找相关日志
    relevant_lines = []
    for i, line in enumerate(lines, 1):
        if ca_address in line:
            relevant_lines.append((i, line))
    
    # 提取时间戳信息
    timestamps = []
    block_times = []
    
    for line_num, line in relevant_lines:
        # 查找blockTime值
        if 'blockTime值:' in line:
            match = re.search(r'blockTime值:\s*(\d+)', line)
            if match:
                block_time = int(match.group(1))
                block_times.append(block_time)
                dt = datetime.fromtimestamp(block_time)
                timestamps.append((block_time, dt))
        
        # 查找K线窗口信息
        if 'K线窗口' in line and '交易数=' in line:
            match = re.search(r'K线窗口(\d+)/(\d+):\s*(\d+:\d+:\d+)\s*->\s*(\d+:\d+:\d+).*交易数=(\d+)', line)
            if match:
                win_num, total, start, end, tx_count = match.groups()
                print(f"  K线窗口{win_num}/{total}: {start} -> {end}, 交易数={tx_count}")
    
    print(f"\n找到 {len(block_times)} 个blockTime值")
    
    if block_times:
        print(f"\n时间戳范围:")
        print(f"  最早: {datetime.fromtimestamp(min(block_times))}")
        print(f"  最晚: {datetime.fromtimestamp(max(block_times))}")
        print(f"  时间跨度: {(max(block_times) - min(block_times)) / 60:.1f} 分钟")
        
        # 检查是否都在最近2分钟内
        now = datetime.now().timestamp()
        recent_2min = [bt for bt in block_times if (now - bt) < 120]
        print(f"\n最近2分钟内的交易数: {len(recent_2min)} / {len(block_times)}")
        
        if len(recent_2min) == len(block_times):
            print("  ⚠️  所有交易都在最近2分钟内！")
            print("  可能原因:")
            print("  1. getTransactionsForAddress返回的数据都是最新的")
            print("  2. 时间过滤参数未生效，API返回了所有最新交易")
            print("  3. 分页逻辑提前停止，没有获取完10分钟的数据")
    
    # 查找获取交易的日志
    print(f"\n数据获取详情:")
    for line_num, line in relevant_lines:
        if 'getTransactionsForAddress第' in line and '次请求' in line:
            print(f"  {line}")
        if 'getTransactionsForAddress成功' in line and '原始交易数' in line:
            print(f"  {line}")
        if '时间过滤后' in line:
            print(f"  {line}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python debug_ca_timestamps.py <CA地址>")
        sys.exit(1)
    
    ca_address = sys.argv[1]
    analyze_timestamps(ca_address)
