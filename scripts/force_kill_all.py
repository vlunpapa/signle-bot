"""
强制关闭所有BOT和中继进程（循环检查直到全部关闭）
"""
import sys
import subprocess
import time
from pathlib import Path

BASE_DIR = Path(__file__).parent.parent

def kill_all_processes_force():
    """强制关闭所有相关进程，循环检查直到全部关闭"""
    max_attempts = 10
    killed_count = 0
    
    for attempt in range(max_attempts):
        print(f"\n第 {attempt + 1} 次尝试关闭进程...")
        
        # 使用wmic查找所有相关进程
        try:
            result = subprocess.run(
                ["wmic", "process", "where", 
                 "CommandLine like '%main.py%' or CommandLine like '%relay_main.py%'", 
                 "get", "ProcessId", "/format:value"],
                capture_output=True,
                text=True,
                timeout=10
            )
            
            pids = []
            if result.returncode == 0:
                for line in result.stdout.split('\n'):
                    line = line.strip()
                    if line.startswith('ProcessId='):
                        try:
                            pid = int(line.split('=')[1])
                            pids.append(pid)
                        except:
                            pass
            
            if not pids:
                print("✓ 未找到相关进程，所有进程已关闭")
                break
            
            print(f"找到 {len(pids)} 个进程: {pids}")
            
            # 终止所有找到的进程
            for pid in pids:
                try:
                    subprocess.run(
                        ["taskkill", "/F", "/PID", str(pid)],
                        capture_output=True,
                        timeout=5
                    )
                    print(f"  已终止进程 PID: {pid}")
                    killed_count += 1
                except Exception as e:
                    print(f"  终止进程 PID {pid} 失败: {e}")
            
            # 等待进程完全关闭
            time.sleep(2)
            
        except Exception as e:
            print(f"查找进程时出错: {e}")
            break
    
    return killed_count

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
    print("强制关闭所有BOT和中继进程")
    print("=" * 80)
    
    killed = kill_all_processes_force()
    
    print("\n" + "=" * 80)
    print(f"总共关闭了 {killed} 个进程")
    
    # 最终验证
    print("\n最终验证...")
    try:
        result = subprocess.run(
            ["wmic", "process", "where", 
             "CommandLine like '%main.py%' or CommandLine like '%relay_main.py%'", 
             "get", "ProcessId", "/format:value"],
            capture_output=True,
            text=True,
            timeout=10
        )
        
        remaining_pids = []
        if result.returncode == 0:
            for line in result.stdout.split('\n'):
                line = line.strip()
                if line.startswith('ProcessId='):
                    try:
                        pid = int(line.split('=')[1])
                        # 排除wmic自身的进程
                        if pid > 1000:  # 通常系统进程PID较小
                            remaining_pids.append(pid)
                    except:
                        pass
        
        if remaining_pids:
            print(f"⚠ 警告：仍有 {len(remaining_pids)} 个进程在运行: {remaining_pids}")
            print("   这些可能是系统进程或无法终止的进程")
        else:
            print("✓ 所有相关进程已成功关闭")
    except Exception as e:
        print(f"验证时出错: {e}")
    
    print("=" * 80)

if __name__ == "__main__":
    main()
