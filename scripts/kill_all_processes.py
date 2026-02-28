"""
彻底关闭所有BOT和中继进程
"""
import sys
import subprocess
from pathlib import Path

# 添加项目路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

BASE_DIR = project_root

def kill_all_processes():
    """关闭所有相关的Python进程"""
    killed_pids = []
    
    # 尝试使用psutil
    try:
        import psutil
        script_names = ["main.py", "relay_main.py"]
        
        for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                if proc.info['name'] and 'python' in proc.info['name'].lower():
                    cmdline = proc.info.get('cmdline', [])
                    if cmdline:
                        # 检查是否是项目相关的进程
                        is_project_process = False
                        for script_name in script_names:
                            if any(script_name in str(arg) for arg in cmdline):
                                # 检查进程路径是否在项目目录下
                                try:
                                    cwd = proc.cwd()
                                    if str(BASE_DIR) in cwd or any(str(BASE_DIR) in str(arg) for arg in cmdline):
                                        is_project_process = True
                                        break
                                except:
                                    if any(str(BASE_DIR) in str(arg) for arg in cmdline):
                                        is_project_process = True
                                        break
                        
                        if is_project_process:
                            pid = proc.info['pid']
                            try:
                                proc.terminate()
                                try:
                                    proc.wait(timeout=3)
                                except psutil.TimeoutExpired:
                                    proc.kill()
                                killed_pids.append(pid)
                                print(f"已终止进程 PID: {pid}")
                            except (psutil.NoSuchProcess, psutil.AccessDenied) as e:
                                print(f"无法终止进程 PID {pid}: {e}")
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
    except ImportError:
        # 如果没有psutil，使用taskkill（Windows）
        print("未安装psutil，使用taskkill...")
        try:
            # 获取所有Python进程
            result = subprocess.run(
                ["wmic", "process", "where", "name='python.exe'", "get", "processid,commandline", "/format:csv"],
                capture_output=True,
                text=True,
                timeout=10
            )
            
            if result.returncode == 0:
                lines = result.stdout.strip().split('\n')
                for line in lines[1:]:  # 跳过标题行
                    if not line.strip():
                        continue
                    parts = line.split(',')
                    if len(parts) >= 2:
                        cmdline = ','.join(parts[:-1])  # 命令行参数
                        pid = parts[-1].strip()  # PID
                        
                        # 检查是否是项目相关的进程
                        if str(BASE_DIR) in cmdline and ("main.py" in cmdline or "relay_main.py" in cmdline):
                            try:
                                subprocess.run(["taskkill", "/F", "/PID", pid], timeout=5, check=False)
                                killed_pids.append(int(pid))
                                print(f"已终止进程 PID: {pid}")
                            except Exception as e:
                                print(f"无法终止进程 PID {pid}: {e}")
        except Exception as e:
            print(f"使用taskkill失败: {e}")
            # 最后尝试：直接使用taskkill终止所有python.exe（危险，但用户要求彻底关闭）
            print("尝试终止所有项目相关的Python进程...")
            try:
                result = subprocess.run(
                    ["tasklist", "/FI", "IMAGENAME eq python.exe", "/FO", "CSV"],
                    capture_output=True,
                    text=True,
                    timeout=5
                )
                if result.returncode == 0:
                    # 这里简化处理：如果用户明确要求彻底关闭，可以终止所有python进程
                    # 但为了安全，我们只终止明确在项目目录下的进程
                    print("警告：无法精确识别进程，请手动检查并关闭")
            except:
                pass
    
    return killed_pids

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
    print("彻底关闭所有BOT和中继进程")
    print("=" * 80)
    print()
    
    killed = kill_all_processes()
    
    print()
    print("=" * 80)
    if killed:
        print(f"已关闭 {len(killed)} 个进程: {', '.join(map(str, killed))}")
    else:
        print("未找到需要关闭的进程，或所有进程已关闭")
    print("=" * 80)
    
    # 再次检查确认
    print("\n正在验证进程是否已关闭...")
    try:
        import psutil
        remaining = []
        for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                if proc.info['name'] and 'python' in proc.info['name'].lower():
                    cmdline = proc.info.get('cmdline', [])
                    if cmdline and any(str(BASE_DIR) in str(arg) for arg in cmdline):
                        if any("main.py" in str(arg) or "relay_main.py" in str(arg) for arg in cmdline):
                            remaining.append(proc.info['pid'])
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        
        if remaining:
            print(f"警告：仍有 {len(remaining)} 个进程在运行: {', '.join(map(str, remaining))}")
        else:
            print("✓ 所有进程已成功关闭")
    except ImportError:
        print("（需要psutil来验证，跳过验证步骤）")

if __name__ == "__main__":
    main()
