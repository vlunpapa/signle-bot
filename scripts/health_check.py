"""
健康检查脚本
每30分钟检查一次BOT和中继服务的运行状态
"""
import sys
import json
import subprocess
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, Optional, List

# 尝试导入loguru，如果没有则使用标准库logging
try:
    from loguru import logger
except ImportError:
    import logging
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)

# 添加项目路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

BASE_DIR = project_root
VENV_PYTHON = BASE_DIR / "venv" / "Scripts" / "python.exe"
LOG_DIR = BASE_DIR / "logs"
STATUS_FILE = BASE_DIR / "health_status.json"  # 状态文件，供控制面板读取


class HealthChecker:
    """健康检查器"""
    
    def __init__(self):
        self.bot_log = LOG_DIR / "bot.log"
        self.relay_log = LOG_DIR / "relay.log"
        self.status_file = STATUS_FILE
    
    def check_process_running(self, process_name: str) -> bool:
        """检查进程是否在运行"""
        try:
            # 在Windows上检查进程
            result = subprocess.run(
                ["tasklist", "/FI", f"IMAGENAME eq python.exe", "/FO", "CSV"],
                capture_output=True,
                text=True,
                timeout=5
            )
            
            if result.returncode == 0:
                output = result.stdout.lower()
                # 检查是否有相关的Python进程
                # 这里简化处理，实际应该检查进程的命令行参数
                return "python.exe" in output
            return False
        except Exception as e:
            logger.error(f"检查进程失败: {e}")
            return False
    
    def check_bot_health(self) -> Dict:
        """检查BOT健康状态"""
        status = {
            "healthy": True,
            "issues": [],
            "last_check": datetime.now().isoformat(),
            "last_log_time": None
        }
        
        if not self.bot_log.exists():
            status["healthy"] = False
            status["issues"].append("BOT日志文件不存在")
            return status
        
        try:
            # 读取日志最后几行
            with open(self.bot_log, 'r', encoding='utf-8', errors='ignore') as f:
                lines = f.readlines()
            
            if not lines:
                status["healthy"] = False
                status["issues"].append("BOT日志为空")
                return status
            
            # 检查最后100行日志
            recent_lines = lines[-100:] if len(lines) > 100 else lines
            
            # 查找最近的启动记录
            last_start = None
            last_error = None
            last_log_time = None
            
            for line in reversed(recent_lines):
                # 解析时间戳
                if "|" in line:
                    parts = line.split("|")
                    if len(parts) >= 2:
                        try:
                            time_str = parts[0].strip()
                            last_log_time = time_str
                            break
                        except:
                            pass
                
                # 查找启动记录
                if "🤖 信号机器人启动成功" in line or "✅ 轮询已启动" in line:
                    if not last_start:
                        last_start = line.strip()
                
                # 查找错误
                if "ERROR" in line or "CRITICAL" in line:
                    if not last_error:
                        last_error = line.strip()
            
            status["last_log_time"] = last_log_time
            
            # 检查是否有最近的错误（最近5分钟）
            if last_error:
                # 简单检查：如果有ERROR且日志时间很近，认为有问题
                # 这里简化处理，实际应该解析时间戳
                status["issues"].append(f"最近发现错误: {last_error[:100]}")
                # 不直接标记为不健康，因为可能是已恢复的错误
            
            # 检查日志是否太久没更新（超过10分钟）
            # 这里简化处理，实际应该解析时间戳并比较
            
        except Exception as e:
            status["healthy"] = False
            status["issues"].append(f"检查BOT日志失败: {e}")
        
        return status
    
    def check_relay_health(self) -> Dict:
        """检查中继服务健康状态"""
        status = {
            "healthy": True,
            "issues": [],
            "last_check": datetime.now().isoformat(),
            "last_log_time": None
        }
        
        if not self.relay_log.exists():
            status["healthy"] = False
            status["issues"].append("中继日志文件不存在")
            return status
        
        try:
            # 读取日志最后几行
            with open(self.relay_log, 'r', encoding='utf-8', errors='ignore') as f:
                lines = f.readlines()
            
            if not lines:
                status["healthy"] = False
                status["issues"].append("中继日志为空")
                return status
            
            # 检查最后100行日志
            recent_lines = lines[-100:] if len(lines) > 100 else lines
            
            # 查找最近的启动记录和错误
            last_start = None
            last_error = None
            last_log_time = None
            
            for line in reversed(recent_lines):
                # 解析时间戳
                if "|" in line:
                    parts = line.split("|")
                    if len(parts) >= 2:
                        try:
                            time_str = parts[0].strip()
                            last_log_time = time_str
                            break
                        except:
                            pass
                
                # 查找启动记录
                if "✅ 消息中继服务已启动" in line:
                    if not last_start:
                        last_start = line.strip()
                
                # 查找错误
                if "ERROR" in line or "CRITICAL" in line:
                    if not last_error:
                        last_error = line.strip()
                        # 检查是否是数据库锁定错误
                        if "database is locked" in line:
                            status["healthy"] = False
                            status["issues"].append("数据库锁定错误")
            
            status["last_log_time"] = last_log_time
            
            # 检查是否有数据库锁定错误
            if last_error and "database is locked" in last_error:
                status["healthy"] = False
                status["issues"].append("检测到数据库锁定错误")
            
        except Exception as e:
            status["healthy"] = False
            status["issues"].append(f"检查中继日志失败: {e}")
        
        return status
    
    def check_log_freshness(self, log_path: Path, service_name: str) -> Optional[str]:
        """检查日志是否新鲜（最近有更新）"""
        if not log_path.exists():
            return f"{service_name}日志文件不存在"
        
        try:
            # 获取文件修改时间
            mtime = log_path.stat().st_mtime
            from datetime import datetime, timedelta
            last_modified = datetime.fromtimestamp(mtime)
            now = datetime.now()
            age = now - last_modified
            
            # 如果超过10分钟没更新，认为有问题
            if age > timedelta(minutes=10):
                return f"{service_name}日志超过10分钟未更新（最后更新: {last_modified.strftime('%Y-%m-%d %H:%M:%S')}）"
        except Exception as e:
            return f"检查{service_name}日志时间失败: {e}"
        
        return None
    
    def run_check(self) -> Dict:
        """执行完整健康检查"""
        logger.info("开始健康检查...")
        
        result = {
            "timestamp": datetime.now().isoformat(),
            "bot": self.check_bot_health(),
            "relay": self.check_relay_health(),
            "overall_healthy": True
        }
        
        # 检查日志新鲜度
        bot_freshness = self.check_log_freshness(self.bot_log, "BOT")
        if bot_freshness:
            result["bot"]["issues"].append(bot_freshness)
            result["bot"]["healthy"] = False
        
        relay_freshness = self.check_log_freshness(self.relay_log, "中继")
        if relay_freshness:
            result["relay"]["issues"].append(relay_freshness)
            result["relay"]["healthy"] = False
        
        # 判断整体健康状态
        if not result["bot"]["healthy"] or not result["relay"]["healthy"]:
            result["overall_healthy"] = False
        
        # 保存状态到文件
        try:
            with open(self.status_file, 'w', encoding='utf-8') as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"保存状态文件失败: {e}")
        
        logger.info(f"健康检查完成: 整体状态={'健康' if result['overall_healthy'] else '异常'}")
        if result["bot"]["issues"]:
            logger.warning(f"BOT问题: {result['bot']['issues']}")
        if result["relay"]["issues"]:
            logger.warning(f"中继问题: {result['relay']['issues']}")
        
        return result


def main():
    """主函数 - 用于命令行调用"""
    import sys
    import io
    # 设置输出编码为UTF-8
    if sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
        try:
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
        except:
            pass
    
    checker = HealthChecker()
    result = checker.run_check()
    
    # 输出结果
    print("=" * 80)
    print("健康检查结果")
    print("=" * 80)
    print(f"检查时间: {result['timestamp']}")
    status_text = "健康" if result['overall_healthy'] else "异常"
    status_icon = "[OK]" if result['overall_healthy'] else "[ERROR]"
    print(f"整体状态: {status_icon} {status_text}")
    print()
    
    print("BOT状态:")
    bot_status = "[OK]" if result['bot']['healthy'] else "[ERROR]"
    print(f"  健康: {bot_status}")
    if result['bot']['issues']:
        print(f"  问题:")
        for issue in result['bot']['issues']:
            print(f"    - {issue}")
    print()
    
    print("中继状态:")
    relay_status = "[OK]" if result['relay']['healthy'] else "[ERROR]"
    print(f"  健康: {relay_status}")
    if result['relay']['issues']:
        print(f"  问题:")
        for issue in result['relay']['issues']:
            print(f"    - {issue}")
    print("=" * 80)


if __name__ == "__main__":
    main()
