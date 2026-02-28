"""
检查BOT和中继服务的运行状态
"""
import sys
import subprocess
from pathlib import Path
from datetime import datetime, timedelta

# 添加项目路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

BASE_DIR = project_root
LOG_DIR = BASE_DIR / "logs"

def check_log_active(log_path: Path, service_name: str) -> tuple[bool, str]:
    """检查日志文件是否活跃"""
    if not log_path.exists():
        return False, f"{service_name}日志文件不存在"
    
    try:
        mtime = log_path.stat().st_mtime
        last_modified = datetime.fromtimestamp(mtime)
        now = datetime.now()
        age = now - last_modified
        
        if age < timedelta(minutes=5):
            return True, f"{service_name}日志最近更新: {last_modified.strftime('%Y-%m-%d %H:%M:%S')} ({age.total_seconds():.0f}秒前)"
        else:
            return False, f"{service_name}日志超过5分钟未更新: {last_modified.strftime('%Y-%m-%d %H:%M:%S')} ({age.total_seconds()/60:.1f}分钟前)"
    except Exception as e:
        return False, f"检查{service_name}日志失败: {e}"

def check_process_by_name(script_name: str) -> tuple[bool, list]:
    """检查进程是否在运行"""
    running_pids = []
    script_basename = Path(script_name).stem
    
    try:
        import psutil
        for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                if proc.info['name'] and 'python' in proc.info['name'].lower():
                    cmdline = proc.info.get('cmdline', [])
                    if cmdline and any(script_basename in str(arg) for arg in cmdline):
                        # 检查进程路径是否在项目目录下
                        try:
                            cwd = proc.cwd()
                            if str(BASE_DIR) in cwd or any(str(BASE_DIR) in str(arg) for arg in cmdline):
                                running_pids.append(proc.info['pid'])
                        except:
                            if any(str(BASE_DIR) in str(arg) for arg in cmdline):
                                running_pids.append(proc.info['pid'])
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
    except ImportError:
        # 如果没有psutil，使用tasklist
        try:
            result = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq python.exe", "/FO", "CSV"],
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0 and "python.exe" in result.stdout.lower():
                # tasklist不显示完整命令行，所以只检查是否有python进程
                # 这里简化处理，返回True表示可能有相关进程
                return True, ["无法获取PID（需要psutil）"]
        except:
            pass
    
    return len(running_pids) > 0, running_pids

def main():
    import sys
    import io
    # 设置输出编码为UTF-8
    if sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
        try:
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
        except:
            pass
    
    print("=" * 80)
    print("BOT和中继服务运行状态检查")
    print("=" * 80)
    print()
    
    # 检查BOT
    print("[1] 检查主信号BOT (main.py)")
    bot_log = LOG_DIR / "bot.log"
    bot_log_active, bot_log_msg = check_log_active(bot_log, "BOT")
    bot_process_running, bot_pids = check_process_by_name("main.py")
    
    bot_status = "[OK] 活跃" if bot_log_active else "[ERROR] 不活跃"
    print(f"  日志状态: {bot_status}")
    print(f"    {bot_log_msg}")
    bot_proc_status = "[OK] 运行中" if bot_process_running else "[ERROR] 未运行"
    print(f"  进程状态: {bot_proc_status}")
    if bot_pids:
        print(f"    进程PID: {', '.join(map(str, bot_pids))}")
    print()
    
    # 检查中继
    print("[2] 检查中继服务 (relay_main.py)")
    relay_log = LOG_DIR / "relay.log"
    relay_log_active, relay_log_msg = check_log_active(relay_log, "中继")
    relay_process_running, relay_pids = check_process_by_name("relay_main.py")
    
    relay_status = "[OK] 活跃" if relay_log_active else "[ERROR] 不活跃"
    print(f"  日志状态: {relay_status}")
    print(f"    {relay_log_msg}")
    relay_proc_status = "[OK] 运行中" if relay_process_running else "[ERROR] 未运行"
    print(f"  进程状态: {relay_proc_status}")
    if relay_pids:
        print(f"    进程PID: {', '.join(map(str, relay_pids))}")
    print()
    
    # 总结
    print("=" * 80)
    print("总结:")
    if bot_log_active or bot_process_running:
        print("  [OK] 主信号BOT: 运行中")
    else:
        print("  [ERROR] 主信号BOT: 未运行")
    
    if relay_log_active or relay_process_running:
        print("  [OK] 中继服务: 运行中")
    else:
        print("  [ERROR] 中继服务: 未运行")
    print("=" * 80)
    
    # 建议
    if not bot_log_active and not bot_process_running:
        print("\n建议: 使用控制面板启动主信号BOT")
    if not relay_log_active and not relay_process_running:
        print("建议: 使用控制面板启动中继服务")

if __name__ == "__main__":
    main()
