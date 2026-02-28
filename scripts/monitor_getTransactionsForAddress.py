"""
监控 getTransactionsForAddress 的运行情况
"""
import time
import os
import sys
from datetime import datetime
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

def monitor_logs(log_file_path, duration_minutes=5):
    """监控日志文件，统计getTransactionsForAddress的使用情况"""
    log_file = Path(log_file_path)
    
    if not log_file.exists():
        print(f"❌ 日志文件不存在: {log_file_path}")
        return
    
    print("=" * 70)
    print(f"📊 监控 getTransactionsForAddress 运行情况")
    print("=" * 70)
    print(f"开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"监控时长: {duration_minutes} 分钟")
    print(f"日志文件: {log_file_path}")
    print("=" * 70)
    print()
    
    # 记录初始文件大小
    initial_size = log_file.stat().st_size
    last_position = initial_size
    
    # 统计信息
    stats = {
        'success_count': 0,
        'fallback_count': 0,
        'error_count': 0,
        'total_transactions': 0,
        'tokens_processed': set(),
        'recent_activities': []
    }
    
    start_time = time.time()
    end_time = start_time + (duration_minutes * 60)
    
    try:
        while time.time() < end_time:
            # 检查文件是否有新内容
            current_size = log_file.stat().st_size
            
            if current_size > last_position:
                # 读取新内容
                with open(log_file, 'r', encoding='utf-8', errors='ignore') as f:
                    f.seek(last_position)
                    new_lines = f.readlines()
                    last_position = f.tell()
                
                # 分析新日志
                for line in new_lines:
                    line_lower = line.lower()
                    
                    # 统计成功调用
                    if 'gettransactionsforaddress成功' in line_lower:
                        stats['success_count'] += 1
                        # 提取token和交易数
                        if 'token=' in line:
                            parts = line.split('token=')
                            if len(parts) > 1:
                                token = parts[1].split(',')[0].strip()
                                stats['tokens_processed'].add(token)
                        if '交易数=' in line:
                            try:
                                tx_count = int(line.split('交易数=')[1].split()[0])
                                stats['total_transactions'] += tx_count
                            except:
                                pass
                        stats['recent_activities'].append({
                            'time': datetime.now().strftime('%H:%M:%S'),
                            'type': 'success',
                            'line': line.strip()[:100]
                        })
                    
                    # 统计fallback
                    elif 'gettransactionsforaddress返回空' in line_lower or 'fallback到enhanced transactions' in line_lower:
                        stats['fallback_count'] += 1
                        stats['recent_activities'].append({
                            'time': datetime.now().strftime('%H:%M:%S'),
                            'type': 'fallback',
                            'line': line.strip()[:100]
                        })
                    
                    # 统计错误
                    elif 'gettransactionsforaddress失败' in line_lower or 'gettransactionsforaddress rpc错误' in line_lower:
                        stats['error_count'] += 1
                        stats['recent_activities'].append({
                            'time': datetime.now().strftime('%H:%M:%S'),
                            'type': 'error',
                            'line': line.strip()[:100]
                        })
                    
                    # 统计K线计算
                    elif '成功获取10根k线' in line_lower or '成功获取.*根k线' in line_lower:
                        stats['recent_activities'].append({
                            'time': datetime.now().strftime('%H:%M:%S'),
                            'type': 'kline',
                            'line': line.strip()[:100]
                        })
            
            # 每10秒显示一次统计
            elapsed = time.time() - start_time
            if int(elapsed) % 10 == 0:
                print(f"\r⏱️  运行时间: {int(elapsed)}秒 | "
                      f"✅ 成功: {stats['success_count']} | "
                      f"🔄 Fallback: {stats['fallback_count']} | "
                      f"❌ 错误: {stats['error_count']} | "
                      f"📊 总交易数: {stats['total_transactions']} | "
                      f"🪙 处理代币数: {len(stats['tokens_processed'])}", end='')
            
            time.sleep(1)
    
    except KeyboardInterrupt:
        print("\n\n⚠️  监控被用户中断")
    except Exception as e:
        print(f"\n\n❌ 监控出错: {e}")
    
    # 显示最终统计
    print("\n\n" + "=" * 70)
    print("📈 最终统计")
    print("=" * 70)
    print(f"✅ getTransactionsForAddress 成功调用: {stats['success_count']} 次")
    print(f"🔄 Fallback 到备用方式: {stats['fallback_count']} 次")
    print(f"❌ 错误次数: {stats['error_count']} 次")
    print(f"📊 总交易数: {stats['total_transactions']} 笔")
    print(f"🪙 处理的代币数: {len(stats['tokens_processed'])} 个")
    
    if stats['tokens_processed']:
        print(f"\n处理的代币列表（前10个）:")
        for i, token in enumerate(list(stats['tokens_processed'])[:10], 1):
            print(f"  {i}. {token}")
    
    # 显示最近活动
    if stats['recent_activities']:
        print(f"\n📋 最近活动（最后10条）:")
        for activity in stats['recent_activities'][-10:]:
            icon = {'success': '✅', 'fallback': '🔄', 'error': '❌', 'kline': '📊'}.get(activity['type'], '📝')
            print(f"  {icon} [{activity['time']}] {activity['line']}")
    
    print("=" * 70)


if __name__ == "__main__":
    log_file = project_root / "logs" / "bot.log"
    
    # 默认监控5分钟
    duration = 5
    if len(sys.argv) > 1:
        try:
            duration = int(sys.argv[1])
        except:
            pass
    
    monitor_logs(log_file, duration_minutes=duration)
