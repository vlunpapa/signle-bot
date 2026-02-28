"""
检查特定CA的监控、数据获取、分析、信号告警情况
"""
import sys
import re
import io
from pathlib import Path
from datetime import datetime
from collections import defaultdict

# 设置UTF-8输出
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

def check_ca_status(ca_address, log_file_path="logs/bot.log"):
    """检查特定CA的完整状态"""
    log_file = Path(log_file_path)
    
    if not log_file.exists():
        print(f"❌ 日志文件不存在: {log_file_path}")
        return
    
    print("=" * 80)
    print(f"🔍 检查CA状态: {ca_address}")
    print("=" * 80)
    print(f"检查时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 80)
    print()
    
    # 读取日志文件
    with open(log_file, 'r', encoding='utf-8', errors='ignore') as f:
        lines = f.readlines()
    
    # 查找所有相关日志
    ca_logs = []
    for i, line in enumerate(lines, 1):
        if ca_address in line:
            ca_logs.append((i, line.strip()))
    
    if not ca_logs:
        print(f"❌ 未找到该CA的相关日志记录")
        print(f"   请确认CA地址是否正确，或该CA尚未被处理")
        return
    
    print(f"✅ 找到 {len(ca_logs)} 条相关日志记录\n")
    
    # 分类分析
    categories = {
        '数据获取': [],
        'K线计算': [],
        '策略分析': [],
        '告警触发': [],
        '其他': []
    }
    
    for line_num, line in ca_logs:
        line_lower = line.lower()
        
        if any(keyword in line_lower for keyword in ['gettransactionsforaddress', 'enhanced transactions', 'rpc方式', '获取交易', '交易数']):
            categories['数据获取'].append((line_num, line))
        elif any(keyword in line_lower for keyword in ['k线', 'kline', '计算', '窗口']):
            categories['K线计算'].append((line_num, line))
        elif any(keyword in line_lower for keyword in ['策略', 'strategy', '分析', '告警', '触发']):
            if '告警' in line_lower or '触发' in line_lower:
                categories['告警触发'].append((line_num, line))
            else:
                categories['策略分析'].append((line_num, line))
        else:
            categories['其他'].append((line_num, line))
    
    # 显示数据获取情况
    print("📊 数据获取情况:")
    print("-" * 80)
    if categories['数据获取']:
        for line_num, line in categories['数据获取'][-10:]:  # 显示最后10条
            # 提取关键信息
            if 'gettransactionsforaddress成功' in line:
                match = re.search(r'交易数=(\d+)', line)
                tx_count = match.group(1) if match else 'N/A'
                print(f"  ✅ [{line_num}] getTransactionsForAddress成功 - 交易数: {tx_count}")
            elif 'fallback' in line.lower():
                print(f"  🔄 [{line_num}] Fallback到备用方式")
            elif '失败' in line or '错误' in line:
                print(f"  ❌ [{line_num}] {line[:80]}")
            else:
                print(f"  📝 [{line_num}] {line[:80]}")
    else:
        print("  ⚠️  未找到数据获取相关日志")
    print()
    
    # 显示K线计算情况
    print("📈 K线计算情况:")
    print("-" * 80)
    if categories['K线计算']:
        for line_num, line in categories['K线计算'][-10:]:
            if '成功获取' in line and 'k线' in line:
                match = re.search(r'(\d+)根', line)
                kline_count = match.group(1) if match else 'N/A'
                print(f"  ✅ [{line_num}] 成功获取 {kline_count} 根K线")
            elif '窗口' in line:
                match = re.search(r'窗口(\d+)/(\d+):\s*(\d+:\d+:\d+)\s*->\s*(\d+:\d+:\d+).*交易数=(\d+)', line)
                if match:
                    win_num, total, start, end, tx_count = match.groups()
                    print(f"  📊 [{line_num}] K线窗口{win_num}/{total}: {start} -> {end}, 交易数={tx_count}")
                else:
                    print(f"  📊 [{line_num}] {line[:80]}")
            else:
                print(f"  📝 [{line_num}] {line[:80]}")
    else:
        print("  ⚠️  未找到K线计算相关日志")
    print()
    
    # 显示策略分析情况
    print("🔍 策略分析情况:")
    print("-" * 80)
    if categories['策略分析']:
        for line_num, line in categories['策略分析'][-10:]:
            if '外源性爆发' in line:
                print(f"  🎯 [{line_num}] {line[:80]}")
            elif '成交量' in line or 'volume' in line_lower:
                print(f"  📊 [{line_num}] {line[:80]}")
            else:
                print(f"  📝 [{line_num}] {line[:80]}")
    else:
        print("  ⚠️  未找到策略分析相关日志")
    print()
    
    # 显示告警触发情况
    print("🚨 告警触发情况:")
    print("-" * 80)
    if categories['告警触发']:
        for line_num, line in categories['告警触发']:
            print(f"  🚨 [{line_num}] {line[:80]}")
    else:
        print("  ℹ️  未触发任何告警")
    print()
    
    # 显示时间线（最近的活动）
    print("⏱️  最近活动时间线:")
    print("-" * 80)
    recent_logs = sorted(ca_logs[-20:], key=lambda x: x[0])  # 按行号排序
    for line_num, line in recent_logs:
        # 提取时间戳
        time_match = re.search(r'(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})', line)
        timestamp = time_match.group(1) if time_match else 'N/A'
        
        # 提取关键信息
        if '成功' in line:
            icon = '✅'
        elif '失败' in line or '错误' in line:
            icon = '❌'
        elif '告警' in line:
            icon = '🚨'
        else:
            icon = '📝'
        
        print(f"  {icon} [{timestamp}] {line[:70]}")
    
    print()
    print("=" * 80)
    print("检查完成")
    print("=" * 80)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python check_ca_status.py <CA地址> [日志文件路径]")
        print("示例: python check_ca_status.py HaL8cPcEZgwLaCbwyf6aAPh7rhw7iHck22zFXSNjpump")
        sys.exit(1)
    
    ca_address = sys.argv[1]
    log_file = sys.argv[2] if len(sys.argv) > 2 else "logs/bot.log"
    
    check_ca_status(ca_address, log_file)
