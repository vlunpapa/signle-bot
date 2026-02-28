"""
分析BOT和中继服务的运行时间
对比两者的工作时间，找出中断原因
"""
import re
from datetime import datetime
from pathlib import Path
from collections import defaultdict
from typing import List, Tuple, Dict


def parse_log_timestamp(line: str) -> Tuple[datetime, str]:
    """解析日志时间戳"""
    # 格式: 2026-01-19 15:24:04.846 | INFO | ...
    match = re.match(r'(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})', line)
    if match:
        try:
            dt = datetime.strptime(match.group(1), '%Y-%m-%d %H:%M:%S')
            return dt, line
        except:
            pass
    return None, line


def analyze_bot_log(log_path: Path) -> List[Dict]:
    """分析BOT日志"""
    events = []
    
    if not log_path.exists():
        print(f"[ERROR] BOT日志不存在: {log_path}")
        return events
    
    with open(log_path, 'r', encoding='utf-8', errors='ignore') as f:
        for line in f:
            dt, content = parse_log_timestamp(line)
            if not dt:
                continue
            
            # 查找启动事件
            if '🤖 信号机器人启动成功' in content or '✅ 轮询已启动' in content:
                events.append({
                    'time': dt,
                    'type': 'start',
                    'service': 'bot',
                    'message': 'BOT启动'
                })
            
            # 查找停止/错误事件
            if 'ERROR' in content or 'CRITICAL' in content:
                # 提取关键错误
                if 'Connection' in content or '连接' in content:
                    events.append({
                        'time': dt,
                        'type': 'error',
                        'service': 'bot',
                        'message': '连接错误'
                    })
                elif 'Exception' in content or 'Traceback' in content:
                    events.append({
                        'time': dt,
                        'type': 'error',
                        'service': 'bot',
                        'message': '异常错误'
                    })
    
    return events


def analyze_relay_log(log_path: Path) -> List[Dict]:
    """分析中继日志"""
    events = []
    
    if not log_path.exists():
        print(f"[ERROR] 中继日志不存在: {log_path}")
        return events
    
    with open(log_path, 'r', encoding='utf-8', errors='ignore') as f:
        for line in f:
            dt, content = parse_log_timestamp(line)
            if not dt:
                continue
            
            # 查找启动事件
            if '🚀 启动消息中继服务' in content:
                events.append({
                    'time': dt,
                    'type': 'start',
                    'service': 'relay',
                    'message': '中继启动'
                })
            
            if '✅ 消息中继服务已启动' in content:
                events.append({
                    'time': dt,
                    'type': 'started',
                    'service': 'relay',
                    'message': '中继已启动'
                })
            
            # 查找错误事件
            if 'ERROR' in content or 'CRITICAL' in content:
                if 'database is locked' in content:
                    events.append({
                        'time': dt,
                        'type': 'error',
                        'service': 'relay',
                        'message': '数据库锁定'
                    })
                elif 'FloodWait' in content or '429' in content or 'Too Many Requests' in content:
                    events.append({
                        'time': dt,
                        'type': 'error',
                        'service': 'relay',
                        'message': '限流错误'
                    })
                elif 'Connection' in content or '连接' in content:
                    events.append({
                        'time': dt,
                        'type': 'error',
                        'service': 'relay',
                        'message': '连接错误'
                    })
    
    return events


def calculate_uptime(events: List[Dict]) -> List[Tuple[datetime, datetime, str]]:
    """计算运行时间段"""
    uptimes = []
    start_time = None
    last_start = None
    
    for event in sorted(events, key=lambda x: x['time']):
        if event['type'] == 'start' or event['type'] == 'started':
            if start_time is None:
                start_time = event['time']
            last_start = event['time']
        elif event['type'] == 'error':
            # 如果错误发生在启动后，可能表示中断
            if start_time and event['time'] > start_time:
                # 检查是否是致命错误
                if 'database is locked' in event.get('message', ''):
                    # 数据库锁定通常会导致服务停止
                    if last_start:
                        uptimes.append((last_start, event['time'], event['message']))
                        start_time = None
                        last_start = None
    
    # 如果还有未结束的运行
    if start_time:
        uptimes.append((start_time, None, '运行中'))
    
    return uptimes


def find_gaps(bot_events: List[Dict], relay_events: List[Dict]) -> List[Dict]:
    """找出BOT和中继服务的时间差"""
    gaps = []
    
    # 合并所有事件并按时间排序
    all_events = sorted(bot_events + relay_events, key=lambda x: x['time'])
    
    bot_last = None
    relay_last = None
    
    for event in all_events:
        if event['service'] == 'bot' and event['type'] == 'start':
            if relay_last and relay_last > event['time']:
                gap = (relay_last - event['time']).total_seconds() / 60
                if gap > 5:  # 超过5分钟认为有问题
                    gaps.append({
                        'time': event['time'],
                        'gap_minutes': gap,
                        'issue': 'BOT启动时，中继已运行了一段时间'
                    })
            bot_last = event['time']
        
        elif event['service'] == 'relay' and event['type'] == 'start':
            if bot_last and bot_last > event['time']:
                gap = (bot_last - event['time']).total_seconds() / 60
                if gap > 5:
                    gaps.append({
                        'time': event['time'],
                        'gap_minutes': gap,
                        'issue': '中继启动时，BOT已运行了一段时间'
                    })
            relay_last = event['time']
    
    return gaps


def main():
    """主函数"""
    import sys
    import io
    # 设置输出编码为UTF-8
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    
    script_dir = Path(__file__).parent
    project_dir = script_dir.parent
    log_dir = project_dir / 'logs'
    
    bot_log = log_dir / 'bot.log'
    relay_log = log_dir / 'relay.log'
    
    print("=" * 80)
    print("BOT和中继服务运行时间分析")
    print("=" * 80)
    
    # 分析日志
    print("\n[1/4] 分析BOT日志...")
    bot_events = analyze_bot_log(bot_log)
    print(f"   找到 {len(bot_events)} 个BOT事件")
    
    print("\n[2/4] 分析中继日志...")
    relay_events = analyze_relay_log(relay_log)
    print(f"   找到 {len(relay_events)} 个中继事件")
    
    # 显示最近的启动记录
    print("\n[3/4] 最近的BOT启动记录:")
    bot_starts = [e for e in bot_events if e['type'] == 'start']
    for event in bot_starts[-10:]:
        print(f"   {event['time'].strftime('%Y-%m-%d %H:%M:%S')} - {event['message']}")
    
    print("\n[3/4] 最近的中继启动记录:")
    relay_starts = [e for e in relay_events if e['type'] == 'start']
    for event in relay_starts[-10:]:
        print(f"   {event['time'].strftime('%Y-%m-%d %H:%M:%S')} - {event['message']}")
    
    # 找出时间差
    print("\n[4/4] 查找时间差问题...")
    gaps = find_gaps(bot_events, relay_events)
    if gaps:
        print(f"   发现 {len(gaps)} 个时间差问题:")
        for gap in gaps[-10:]:
            print(f"   {gap['time'].strftime('%Y-%m-%d %H:%M:%S')} - {gap['issue']} (差距: {gap['gap_minutes']:.1f}分钟)")
    else:
        print("   ✅ 未发现明显的时间差问题")
    
    # 统计错误
    print("\n[统计] 错误统计:")
    bot_errors = [e for e in bot_events if e['type'] == 'error']
    relay_errors = [e for e in relay_events if e['type'] == 'error']
    print(f"   BOT错误: {len(bot_errors)} 次")
    print(f"   中继错误: {len(relay_errors)} 次")
    
    # 显示最近的错误
    if bot_errors:
        print("\n   最近的BOT错误:")
        for error in bot_errors[-5:]:
            print(f"      {error['time'].strftime('%Y-%m-%d %H:%M:%S')} - {error['message']}")
    
    if relay_errors:
        print("\n   最近的中继错误:")
        for error in relay_errors[-5:]:
            print(f"      {error['time'].strftime('%Y-%m-%d %H:%M:%S')} - {error['message']}")
    
    print("\n" + "=" * 80)
    print("分析完成")
    print("=" * 80)


if __name__ == '__main__':
    main()
