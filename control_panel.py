"""
本地可视化控制面板

功能：
- 启动 / 终止 / 重启：主信号 Bot（main.py）
- 启动 / 终止 / 重启：中继 Relay（relay_main.py）
- 监控状态：Bot / Relay / 数据获取（GMGN）/ 数据分析（策略引擎）

说明：
- “暂停” 在 Windows 下没有优雅的进程级挂起，这里等价于“终止”，后续可通过“启动 / 重启”恢复。
- 该面板只监控 / 管理由它自己启动的进程，不会强制接管你手动开的终端。
"""

import subprocess
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
import os
import sys
import time
import json
import threading
from datetime import datetime, timedelta
from typing import Optional, List, Dict

# 尝试导入psutil用于更好的进程检测
try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

# 尝试导入loguru，如果没有则使用标准库logging
try:
    from loguru import logger
except ImportError:
    import logging
    logging.basicConfig(level=logging.INFO, format='%(asctime)s | %(levelname)s | %(name)s:%(funcName)s:%(lineno)d - %(message)s')
    logger = logging.getLogger(__name__)


BASE_DIR = Path(__file__).resolve().parent  # telegram-signal-bot 目录
VENV_PYTHON = BASE_DIR / "venv" / "Scripts" / "python.exe"
# 如果没有虚拟环境，使用当前Python解释器
if not VENV_PYTHON.exists():
    VENV_PYTHON = Path(sys.executable)
LOG_DIR = BASE_DIR / "logs"
HEALTH_CHECK_SCRIPT = BASE_DIR / "scripts" / "health_check.py"
STATUS_FILE = BASE_DIR / "health_status.json"  # 健康状态文件


class ProcessHandle:
    """简单封装一个子进程和对应日志文件句柄"""

    def __init__(self, script_name: str = "") -> None:
        self.proc: Optional[subprocess.Popen] = None
        self.log_file = None
        self.script_name = script_name  # 脚本名称，用于检测进程

    def is_running(self) -> bool:
        # 首先检查控制面板启动的进程
        if self.proc is not None and self.proc.poll() is None:
            return True
        
        # 如果没有通过控制面板启动，检查是否有相关进程在运行
        if self.script_name:
            return self._check_process_by_script()
        
        return False
    
    def _check_process_by_script(self) -> bool:
        """通过脚本名称检查进程是否在运行"""
        script_basename = Path(self.script_name).stem  # 例如 "main" 或 "relay_main"
        
        if HAS_PSUTIL:
            try:
                # 使用 ad_value 避免 psutil 因权限问题卡住
                for proc in psutil.process_iter(['pid', 'name', 'cmdline'], ad_value=None):
                    try:
                        if proc.info.get('name') and 'python' in str(proc.info.get('name', '')).lower():
                            cmdline = proc.info.get('cmdline') or []
                            if not cmdline:
                                continue
                            # 必须包含完整脚本名（如 relay_main.py）
                            if not any(script_basename in str(arg) for arg in cmdline):
                                continue
                            # 必须包含项目路径，避免误匹配其他项目
                            if not any(str(BASE_DIR) in str(arg) for arg in cmdline):
                                continue
                            return True
                    except (psutil.NoSuchProcess, psutil.AccessDenied, AttributeError):
                        continue
            except Exception as e:
                logger.debug(f"使用psutil检查进程失败: {e}")
        
        # 如果没有psutil或psutil检查失败，使用日志文件检查
        return self._check_log_active()
    
    def _check_log_active(self) -> bool:
        """通过检查日志文件是否在更新来判断进程是否运行"""
        if self.script_name == "main.py":
            log_path = LOG_DIR / "bot.log"
        elif self.script_name == "relay_main.py":
            log_path = LOG_DIR / "relay.log"
        else:
            return False
        
        if not log_path.exists():
            return False
        
        try:
            # 检查文件修改时间（2分钟内更新过认为在运行，避免误判已崩溃进程）
            mtime = log_path.stat().st_mtime
            last_modified = datetime.fromtimestamp(mtime)
            now = datetime.now()
            age = now - last_modified
            
            return age < timedelta(minutes=2)
        except:
            return False

    def stop(self) -> None:
        if self.proc is None:
            return
        if self.proc.poll() is not None:
            return
        try:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except Exception:
                self.proc.kill()
        except Exception:
            pass
        finally:
            self.proc = None
            if self.log_file and not self.log_file.closed:
                try:
                    self.log_file.close()
                except Exception:
                    pass
            self.log_file = None


class ControlPanel:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Telegram Control Center")
        # 获取屏幕尺寸，设置合适的窗口大小
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        window_width = min(600, screen_width - 100)
        window_height = min(900, screen_height - 100)
        self.root.geometry(f"{window_width}x{window_height}")
        self.root.minsize(580, 600)  # 设置最小尺寸，允许更小的窗口

        self.bot = ProcessHandle(script_name="main.py")
        self.relay = ProcessHandle(script_name="relay_main.py")
        
        # 状态刷新：后台线程避免阻塞 UI
        self._refresh_lock = threading.Lock()
        self._refresh_interval_ms = 2000  # 2 秒刷新一次，减轻主线程压力
        
        # 健康检查相关
        self.health_status: Dict = {}
        self.health_check_thread: Optional[threading.Thread] = None
        self.health_check_running = False

        self._ensure_env()
        self._build_ui()
        self._schedule_status_refresh()
        self._start_health_check_loop()  # 启动健康检查循环

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ----------------- 环境与启动封装 -----------------

    def _ensure_env(self) -> bool:
        """检查虚拟环境与日志目录"""
        # 检查Python解释器是否存在
        if not VENV_PYTHON.exists():
            # 如果使用系统Python，检查是否安装了必要的依赖
            try:
                import tkinter  # tkinter通常是Python自带的
            except ImportError:
                messagebox.showerror(
                    "错误",
                    "未找到 tkinter 模块\n\n"
                    "请安装Python的tkinter支持，或使用虚拟环境。",
                )
                return False
            # 警告用户使用系统Python
            logger.warning("未找到虚拟环境，使用系统Python。建议使用虚拟环境以避免依赖冲突。")
        
        LOG_DIR.mkdir(exist_ok=True)
        return True

    def _open_config_wizard(self) -> None:
        """打开配置向导（换群组/账号/设备时使用）"""
        config_script = BASE_DIR / "config_panel.py"
        if not config_script.exists():
            messagebox.showerror("错误", f"未找到 config_panel.py：{config_script}")
            return
        try:
            subprocess.Popen(
                [str(VENV_PYTHON), str(config_script)],
                cwd=str(BASE_DIR),
                creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0) if sys.platform == "win32" else 0,
            )
            messagebox.showinfo("已启动", "配置向导已在新窗口打开。")
        except Exception as e:
            messagebox.showerror("启动失败", str(e))

    def _start_bot(self) -> None:
        if not self._ensure_env():
            return
        if self.bot.is_running():
            messagebox.showinfo("提示", "主 Bot 已在运行（检测到进程或日志在更新）。")
            return
        try:
            log_path = LOG_DIR / "bot.log"
            self.bot.log_file = open(log_path, "a", encoding="utf-8", buffering=1)
            self.bot.proc = subprocess.Popen(
                [str(VENV_PYTHON), "main.py"],
                cwd=str(BASE_DIR),
                stdout=self.bot.log_file,
                stderr=self.bot.log_file,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},  # 设置UTF-8编码
            )
        except Exception as e:
            self.bot.stop()
            messagebox.showerror("启动 Bot 失败", f"无法启动 main.py：\n{e}")

    def _stop_bot(self) -> None:
        self.bot.stop()

    def _restart_bot(self) -> None:
        self._stop_bot()
        self._start_bot()

    def _start_relay(self) -> None:
        if not self._ensure_env():
            return
        # 如果已经在运行，先停止旧进程
        if self.relay.is_running():
            # 如果进程不是控制面板启动的，询问用户是否要停止
            if self.relay.proc is None:
                if not messagebox.askyesno("提示", "检测到中继服务已在运行（可能是手动启动的）。\n\n是否要停止并重新启动？"):
                    return
            logger.info("检测到旧的中继进程，正在关闭...")
            self._stop_relay()
            # 等待进程完全退出并释放 session 数据库锁（最多 12 秒）
            for _ in range(24):
                if not self.relay.is_running():
                    time.sleep(0.5)  # 额外等待 0.5 秒确保数据库解锁
                    break
                time.sleep(0.5)
            time.sleep(2)  # 停止后额外等待 2 秒，避免 database is locked
        try:
            log_path = LOG_DIR / "relay.log"
            self.relay.log_file = open(log_path, "a", encoding="utf-8", buffering=1)
            self.relay.proc = subprocess.Popen(
                [str(VENV_PYTHON), "relay_main.py"],
                cwd=str(BASE_DIR),
                stdout=self.relay.log_file,
                stderr=self.relay.log_file,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},  # 设置UTF-8编码
            )
        except Exception as e:
            self.relay.stop()
            messagebox.showerror("启动 Relay 失败", f"无法启动 relay_main.py：\n{e}")

    def _stop_relay(self) -> None:
        self.relay.stop()

    def _restart_relay(self) -> None:
        self._stop_relay()
        self._start_relay()

    # ----------------- UI 构建 -----------------

    def _build_ui(self) -> None:
        # 设置现代化配色方案
        self.colors = {
            'bg': '#f8fafc',  # 浅灰背景
            'card_bg': '#ffffff',  # 白色卡片
            'primary': '#3b82f6',  # 蓝色主色
            'success': '#10b981',  # 绿色成功
            'danger': '#ef4444',  # 红色危险
            'text_primary': '#1e293b',  # 深灰文字
            'text_secondary': '#64748b',  # 浅灰文字
            'border': '#e2e8f0',  # 边框色
            'hover': '#f1f5f9',  # 悬停色
        }
        
        self.root.configure(bg=self.colors['bg'])
        
        # 创建可滚动的Canvas
        canvas = tk.Canvas(self.root, bg=self.colors['bg'], highlightthickness=0)
        scrollbar = tk.Scrollbar(self.root, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas, bg=self.colors['bg'])
        
        # 配置滚动区域
        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        
        # 创建窗口
        canvas_window = canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        
        # 配置Canvas大小
        def configure_canvas(event):
            canvas_width = event.width
            canvas.itemconfig(canvas_window, width=canvas_width)
        canvas.bind('<Configure>', configure_canvas)
        
        # 鼠标滚轮支持（Windows和Linux）
        def on_mousewheel(event):
            # Windows使用delta，Linux使用delta/120
            if event.num == 4 or event.delta > 0:
                canvas.yview_scroll(-1, "units")
            elif event.num == 5 or event.delta < 0:
                canvas.yview_scroll(1, "units")
        # Windows
        canvas.bind_all("<MouseWheel>", on_mousewheel)
        # Linux
        canvas.bind_all("<Button-4>", on_mousewheel)
        canvas.bind_all("<Button-5>", on_mousewheel)
        
        # 布局
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        canvas.configure(yscrollcommand=scrollbar.set)
        
        # 使用scrollable_frame作为主容器
        frame = scrollable_frame
        frame.configure(padx=24, pady=24)
        
        # 保存canvas引用，用于后续更新滚动区域
        self.canvas = canvas
        self.scrollable_frame = scrollable_frame

        # 现代化标题
        title_frame = tk.Frame(frame, bg=self.colors['bg'])
        title_frame.pack(fill="x", pady=(0, 24))
        
        title = tk.Label(
            title_frame,
            text="Telegram Control",
            font=("Segoe UI", 28, "bold"),
            bg=self.colors['bg'],
            fg=self.colors['text_primary'],
        )
        title.pack(side="left")
        
        title_accent = tk.Label(
            title_frame,
            text="Center",
            font=("Segoe UI", 28, "bold"),
            bg=self.colors['bg'],
            fg=self.colors['primary'],
        )
        title_accent.pack(side="left", padx=(4, 0))
        
        subtitle = tk.Label(
            title_frame,
            text="Real-time signal management system",
            font=("Segoe UI", 11),
            bg=self.colors['bg'],
            fg=self.colors['text_secondary'],
        )
        subtitle.pack(side="left", padx=(12, 0), pady=(8, 0))

        # 配置向导入口
        config_wizard_btn = tk.Button(
            title_frame,
            text="⚙ 配置向导",
            font=("Segoe UI", 10),
            command=self._open_config_wizard,
            bg=self.colors['primary'],
            fg="white",
            relief="flat",
            padx=16,
            pady=6,
            cursor="hand2",
        )
        config_wizard_btn.pack(side="right", padx=4)

        # 全局控制卡片 - 现代化设计
        global_card = tk.Frame(
            frame,
            bg=self.colors['card_bg'],
            relief="flat",
            bd=0,
            padx=24,
            pady=20,
        )
        global_card.pack(fill="x", pady=(0, 16))
        
        # 添加圆角效果（通过背景色和边框模拟）
        global_label = tk.Label(
            global_card,
            text="MASTER CONTROL",
            font=("Segoe UI", 9, "bold"),
            bg=self.colors['card_bg'],
            fg=self.colors['text_secondary'],
            anchor="w",
        )
        global_label.pack(anchor="w", pady=(0, 12))
        
        btn_frame = tk.Frame(global_card, bg=self.colors['card_bg'])
        btn_frame.pack(fill="x")
        
        # 现代化按钮样式
        btn_start_all = tk.Button(
            btn_frame,
            text="START ALL",
            font=("Segoe UI", 11, "bold"),
            command=lambda: (self._start_bot(), self._start_relay()),
            bg=self.colors['success'],
            fg="white",
            relief="flat",
            bd=0,
            padx=24,
            pady=12,
            cursor="hand2",
            activebackground="#059669",
            activeforeground="white",
        )
        btn_start_all.pack(side="left", padx=(0, 8))
        
        btn_stop_all = tk.Button(
            btn_frame,
            text="STOP ALL",
            font=("Segoe UI", 11, "bold"),
            command=lambda: (self._stop_bot(), self._stop_relay()),
            bg=self.colors['danger'],
            fg="white",
            relief="flat",
            bd=0,
            padx=24,
            pady=12,
            cursor="hand2",
            activebackground="#dc2626",
            activeforeground="white",
        )
        btn_stop_all.pack(side="left", padx=(0, 8))
        
        btn_restart_all = tk.Button(
            btn_frame,
            text="RESTART ALL",
            font=("Segoe UI", 11, "bold"),
            command=lambda: (self._restart_bot(), self._restart_relay()),
            bg=self.colors['hover'],
            fg=self.colors['text_primary'],
            relief="flat",
            bd=0,
            padx=24,
            pady=12,
            cursor="hand2",
            activebackground="#e2e8f0",
            activeforeground=self.colors['text_primary'],
        )
        btn_restart_all.pack(side="left")

        # Bot 控制卡片 - 现代化设计
        bot_card = tk.Frame(
            frame,
            bg=self.colors['card_bg'],
            relief="flat",
            bd=0,
            padx=24,
            pady=20,
        )
        bot_card.pack(fill="x", pady=(0, 12))
        
        # Bot 标题行
        bot_header = tk.Frame(bot_card, bg=self.colors['card_bg'])
        bot_header.pack(fill="x", pady=(0, 16))
        
        bot_title_frame = tk.Frame(bot_header, bg=self.colors['card_bg'])
        bot_title_frame.pack(side="left")
        
        bot_name = tk.Label(
            bot_title_frame,
            text="主信号 Bot",
            font=("Segoe UI", 16, "bold"),
            bg=self.colors['card_bg'],
            fg=self.colors['text_primary'],
        )
        bot_name.pack(anchor="w")
        
        bot_filename = tk.Label(
            bot_title_frame,
            text="main.py",
            font=("Consolas", 9),
            bg=self.colors['card_bg'],
            fg=self.colors['text_secondary'],
        )
        bot_filename.pack(anchor="w", pady=(2, 0))
        
        # 状态徽章
        self.bot_status_badge = tk.Label(
            bot_header,
            text="STOPPED",
            font=("Segoe UI", 8, "bold"),
            bg="#fee2e2",
            fg="#dc2626",
            padx=8,
            pady=4,
        )
        self.bot_status_badge.pack(side="right")
        
        self.bot_status = tk.Label(
            bot_card,
            text="状态：未知",
            font=("Segoe UI", 10),
            bg=self.colors['card_bg'],
            fg=self.colors['text_secondary'],
        )
        self.bot_status.pack(anchor="w", pady=(0, 12))

        # 现代化按钮网格
        bot_btn_grid = tk.Frame(bot_card, bg=self.colors['card_bg'])
        bot_btn_grid.pack(fill="x")
        
        btn_configs = [
            ("START", self._start_bot, self.colors['hover'], self.colors['text_primary']),
            ("PAUSE", self._stop_bot, self.colors['hover'], self.colors['text_primary']),
            ("RESTART", self._restart_bot, self.colors['hover'], self.colors['text_primary']),
            ("TERMINATE", self._stop_bot, "#fee2e2", "#dc2626"),
        ]
        
        for i, (text, cmd, bg_color, fg_color) in enumerate(btn_configs):
            btn = tk.Button(
                bot_btn_grid,
                text=text,
                font=("Segoe UI", 9, "bold"),
                command=cmd,
                bg=bg_color,
                fg=fg_color,
                relief="flat",
                bd=0,
                padx=16,
                pady=10,
                cursor="hand2",
                activebackground=bg_color,
                activeforeground=fg_color,
            )
            btn.grid(row=i//2, column=i%2, padx=4, pady=4, sticky="ew")
            bot_btn_grid.grid_columnconfigure(i%2, weight=1)

        # Relay 控制卡片 - 现代化设计
        relay_card = tk.Frame(
            frame,
            bg=self.colors['card_bg'],
            relief="flat",
            bd=0,
            padx=24,
            pady=20,
        )
        relay_card.pack(fill="x", pady=(0, 12))
        
        # Relay 标题行
        relay_header = tk.Frame(relay_card, bg=self.colors['card_bg'])
        relay_header.pack(fill="x", pady=(0, 16))
        
        relay_title_frame = tk.Frame(relay_header, bg=self.colors['card_bg'])
        relay_title_frame.pack(side="left")
        
        relay_name = tk.Label(
            relay_title_frame,
            text="中继 Relay",
            font=("Segoe UI", 16, "bold"),
            bg=self.colors['card_bg'],
            fg=self.colors['text_primary'],
        )
        relay_name.pack(anchor="w")
        
        relay_filename = tk.Label(
            relay_title_frame,
            text="relay_main.py",
            font=("Consolas", 9),
            bg=self.colors['card_bg'],
            fg=self.colors['text_secondary'],
        )
        relay_filename.pack(anchor="w", pady=(2, 0))
        
        # 状态徽章
        self.relay_status_badge = tk.Label(
            relay_header,
            text="STOPPED",
            font=("Segoe UI", 8, "bold"),
            bg="#fee2e2",
            fg="#dc2626",
            padx=8,
            pady=4,
        )
        self.relay_status_badge.pack(side="right")
        
        self.relay_status = tk.Label(
            relay_card,
            text="状态：未知",
            font=("Segoe UI", 10),
            bg=self.colors['card_bg'],
            fg=self.colors['text_secondary'],
        )
        self.relay_status.pack(anchor="w", pady=(0, 12))
        
        # 现代化按钮网格
        relay_btn_grid = tk.Frame(relay_card, bg=self.colors['card_bg'])
        relay_btn_grid.pack(fill="x")
        
        relay_btn_configs = [
            ("START", self._start_relay, self.colors['hover'], self.colors['text_primary']),
            ("PAUSE", self._stop_relay, self.colors['hover'], self.colors['text_primary']),
            ("RESTART", self._restart_relay, self.colors['hover'], self.colors['text_primary']),
            ("TERMINATE", self._stop_relay, "#fee2e2", "#dc2626"),
        ]
        
        for i, (text, cmd, bg_color, fg_color) in enumerate(relay_btn_configs):
            btn = tk.Button(
                relay_btn_grid,
                text=text,
                font=("Segoe UI", 9, "bold"),
                command=cmd,
                bg=bg_color,
                fg=fg_color,
                relief="flat",
                bd=0,
                padx=16,
                pady=10,
                cursor="hand2",
                activebackground=bg_color,
                activeforeground=fg_color,
            )
            btn.grid(row=i//2, column=i%2, padx=4, pady=4, sticky="ew")
            relay_btn_grid.grid_columnconfigure(i%2, weight=1)

        # 内部模块状态卡片 - 深色现代化设计
        module_card = tk.Frame(
            frame,
            bg="#1e293b",  # 深色背景
            relief="flat",
            bd=0,
            padx=32,
            pady=32,
        )
        module_card.pack(fill="x", pady=(0, 12))
        
        module_title = tk.Label(
            module_card,
            text="INTERNAL SYSTEMS ARCHITECTURE",
            font=("Segoe UI", 9, "bold"),
            bg="#1e293b",
            fg="#94a3b8",
            anchor="w",
        )
        module_title.pack(anchor="w", pady=(0, 20))
        
        # 模块网格
        module_grid = tk.Frame(module_card, bg="#1e293b")
        module_grid.pack(fill="x")
        
        # 数据获取模块
        module_bg = "#0f172a"  # 深色模块背景
        fetch_module = tk.Frame(
            module_grid,
            bg=module_bg,
            relief="flat",
            bd=0,
            padx=20,
            pady=20,
        )
        fetch_module.pack(side="left", fill="both", expand=True, padx=(0, 8))
        
        fetch_header = tk.Frame(fetch_module, bg=module_bg)
        fetch_header.pack(fill="x", pady=(0, 12))
        
        fetch_icon = tk.Label(
            fetch_header,
            text="D",
            font=("Segoe UI", 18, "bold"),
            bg=self.colors['primary'],
            fg="white",
            width=3,
            height=1,
        )
        fetch_icon.pack(side="left", padx=(0, 12))
        
        fetch_info = tk.Frame(fetch_header, bg=module_bg)
        fetch_info.pack(side="left", fill="x", expand=True)
        
        fetch_name = tk.Label(
            fetch_info,
            text="数据获取",
            font=("Segoe UI", 14, "bold"),
            bg=module_bg,
            fg="white",
            anchor="w",
        )
        fetch_name.pack(anchor="w")
        
        fetch_subtype = tk.Label(
            fetch_info,
            text="(GMGN K线)",
            font=("Segoe UI", 10),
            bg=module_bg,
            fg="#94a3b8",
            anchor="w",
        )
        fetch_subtype.pack(anchor="w", pady=(2, 0))
        
        self.fetch_status = tk.Label(
            fetch_module,
            text="● 运行中 (随主 Bot)",
            font=("Consolas", 9),
            bg=module_bg,
            fg="#10b981",
            anchor="w",
        )
        self.fetch_status.pack(anchor="w", pady=(12, 0))
        
        fetch_divider = tk.Frame(fetch_module, bg="#334155", height=1)
        fetch_divider.pack(fill="x", pady=(12, 0))
        
        fetch_label = tk.Label(
            fetch_module,
            text="LAST LOG ENTRY",
            font=("Segoe UI", 7, "bold"),
            bg=module_bg,
            fg="#64748b",
            anchor="w",
        )
        fetch_label.pack(anchor="w", pady=(8, 4))
        
        self.fetch_detail = tk.Label(
            fetch_module,
            text="无记录 (或 Bot 未产生日志)",
            font=("Consolas", 8),
            bg=module_bg,
            fg="#cbd5e1",
            anchor="w",
            wraplength=200,
            justify="left",
        )
        self.fetch_detail.pack(anchor="w")
        
        # 数据分析模块
        analysis_module = tk.Frame(
            module_grid,
            bg=module_bg,
            relief="flat",
            bd=0,
            padx=20,
            pady=20,
        )
        analysis_module.pack(side="left", fill="both", expand=True, padx=(8, 0))
        
        analysis_header = tk.Frame(analysis_module, bg=module_bg)
        analysis_header.pack(fill="x", pady=(0, 12))
        
        analysis_icon = tk.Label(
            analysis_header,
            text="A",
            font=("Segoe UI", 18, "bold"),
            bg=self.colors['primary'],
            fg="white",
            width=3,
            height=1,
        )
        analysis_icon.pack(side="left", padx=(0, 12))
        
        analysis_info = tk.Frame(analysis_header, bg=module_bg)
        analysis_info.pack(side="left", fill="x", expand=True)
        
        analysis_name = tk.Label(
            analysis_info,
            text="数据分析",
            font=("Segoe UI", 14, "bold"),
            bg=module_bg,
            fg="white",
            anchor="w",
        )
        analysis_name.pack(anchor="w")
        
        analysis_subtype = tk.Label(
            analysis_info,
            text="(策略引擎)",
            font=("Segoe UI", 10),
            bg=module_bg,
            fg="#94a3b8",
            anchor="w",
        )
        analysis_subtype.pack(anchor="w", pady=(2, 0))
        
        self.analysis_status = tk.Label(
            analysis_module,
            text="● 运行中 (随主 Bot)",
            font=("Consolas", 9),
            bg=module_bg,
            fg="#10b981",
            anchor="w",
        )
        self.analysis_status.pack(anchor="w", pady=(12, 0))
        
        analysis_divider = tk.Frame(analysis_module, bg="#334155", height=1)
        analysis_divider.pack(fill="x", pady=(12, 0))
        
        analysis_label = tk.Label(
            analysis_module,
            text="LAST LOG ENTRY",
            font=("Segoe UI", 7, "bold"),
            bg=module_bg,
            fg="#64748b",
            anchor="w",
        )
        analysis_label.pack(anchor="w", pady=(8, 4))
        
        self.analysis_detail = tk.Label(
            analysis_module,
            text="无记录 (或 Bot 未运行外源性爆发策略)",
            font=("Consolas", 8),
            bg=module_bg,
            fg="#cbd5e1",
            anchor="w",
            wraplength=200,
            justify="left",
        )
        self.analysis_detail.pack(anchor="w")
        
        # 健康检查状态卡片 - 现代化设计
        health_card = tk.Frame(
            frame,
            bg=self.colors['card_bg'],
            relief="flat",
            bd=0,
            padx=24,
            pady=20,
        )
        health_card.pack(fill="x", pady=(0, 12))
        
        health_title = tk.Label(
            health_card,
            text="HEALTH CHECK STATUS",
            font=("Segoe UI", 9, "bold"),
            bg=self.colors['card_bg'],
            fg=self.colors['text_secondary'],
            anchor="w",
        )
        health_title.pack(anchor="w", pady=(0, 16))
        
        # 整体状态
        health_overall_frame = tk.Frame(health_card, bg=self.colors['card_bg'])
        health_overall_frame.pack(fill="x", pady=(0, 12))
        
        self.health_overall = tk.Label(
            health_overall_frame,
            text="整体状态：检查中...",
            font=("Segoe UI", 12, "bold"),
            bg=self.colors['card_bg'],
            fg=self.colors['text_primary'],
        )
        self.health_overall.pack(side="left")
        
        # 服务状态
        health_services_frame = tk.Frame(health_card, bg=self.colors['card_bg'])
        health_services_frame.pack(fill="x", pady=(0, 12))
        
        self.health_bot = tk.Label(
            health_services_frame,
            text="BOT：检查中...",
            font=("Segoe UI", 10),
            bg=self.colors['card_bg'],
            fg=self.colors['text_secondary'],
        )
        self.health_bot.pack(anchor="w", pady=(0, 4))
        
        self.health_relay = tk.Label(
            health_services_frame,
            text="中继：检查中...",
            font=("Segoe UI", 10),
            bg=self.colors['card_bg'],
            fg=self.colors['text_secondary'],
        )
        self.health_relay.pack(anchor="w")
        
        # 问题列表
        self.health_issues = tk.Label(
            health_card,
            text="",
            font=("Segoe UI", 9),
            bg=self.colors['card_bg'],
            fg="#dc2626",
            wraplength=500,
            justify="left",
        )
        self.health_issues.pack(anchor="w", pady=(8, 0))
        
        # 检查时间
        self.health_last_check = tk.Label(
            health_card,
            text="上次检查：从未",
            font=("Segoe UI", 8),
            bg=self.colors['card_bg'],
            fg=self.colors['text_secondary'],
        )
        self.health_last_check.pack(anchor="w", pady=(8, 0))

        # 底部提示 - 现代化样式
        hint = tk.Label(
            frame,
            text="提示：此面板仅管理由它启动的进程；你在终端手动开的 Bot / Relay 不受这里控制。",
            font=("Segoe UI", 8),
            bg=self.colors['bg'],
            fg=self.colors['text_secondary'],
            wraplength=550,
            justify="center",
        )
        hint.pack(fill="x", pady=(16, 0))

    # ----------------- 状态刷新 -----------------

    def _tail_lines(self, file_path: Path, max_lines: int = 120) -> List[str]:
        """读取日志文件末尾若干行（从文件尾部读取，避免大文件全量加载）"""
        if not file_path.exists():
            return []
        try:
            size = file_path.stat().st_size
            if size == 0:
                return []
            # 最多读取 64KB 尾部内容，减少大日志文件读取时间
            read_size = min(size, 64 * 1024)
            with open(file_path, "rb") as f:
                f.seek(max(0, size - read_size))
                chunk = f.read().decode("utf-8", errors="ignore")
            lines = chunk.splitlines()
            if len(lines) <= max_lines:
                return lines
            return lines[-max_lines:]
        except Exception:
            return []

    def _compute_fetch_detail_text(self) -> str:
        """从 bot.log 中提取最近一次 GMGN 数据获取情况（返回文本，供后台线程使用）"""
        log_path = LOG_DIR / "bot.log"
        lines = self._tail_lines(log_path)
        last_summary = None

        for line in reversed(lines):
            if "GMGN浏览器模式成功获取" in line or "GMGN API成功获取" in line:
                last_summary = line.strip()
                break
            if "GMGN未获取到K线数据" in line or "GMGN获取K线数据失败" in line:
                last_summary = line.strip()
                break

        if last_summary:
            return f"最近一次数据获取：{last_summary}"
        return "最近一次数据获取：无记录（或 Bot 未产生日志）"

    def _update_fetch_detail(self, text: Optional[str] = None) -> None:
        """更新数据获取详情显示（text 为 None 时从日志计算）"""
        if text is None:
            text = self._compute_fetch_detail_text()
        self.fetch_detail.config(text=text)

    def _compute_analysis_detail_text(self) -> str:
        """从 bot.log 中提取最近一次外源性爆发二段分析结果（返回文本，供后台线程使用）"""
        log_path = LOG_DIR / "bot.log"
        lines = self._tail_lines(log_path)

        last_block = None
        current_block: List[str] = []

        for line in lines:
            if "执行策略分析：外源性爆发二段告警" in line:
                current_block = [line.strip()]
            elif current_block:
                current_block.append(line.strip())
                if "策略触发：外源性爆发二段告警" in line or "策略未触发" in line:
                    last_block = current_block[:]
                    current_block = []

        if last_block:
            summary_lines = []
            for l in last_block:
                if "Symbol:" in l or "Symbol：" in l:
                    summary_lines.append(l)
                if "策略触发：外源性爆发二段告警" in l or "策略未触发" in l:
                    summary_lines.append(l)
                if "最近3根K线价格" in l or "最近3根K线成交量" in l:
                    summary_lines.append(l)
            return "最近一次策略分析：\n" + ("\n".join(summary_lines) if summary_lines else "见日志详细记录")
        return "最近一次策略分析：无记录（或 Bot 未运行外源性爆发策略）"

    def _update_analysis_detail(self, text: Optional[str] = None) -> None:
        """更新策略分析详情显示（text 为 None 时从日志计算）"""
        if text is None:
            text = self._compute_analysis_detail_text()
        self.analysis_detail.config(text=text)

    def _refresh_status(self) -> None:
        """在后台线程收集状态数据，避免阻塞 UI 主线程（解决鼠标操作卡顿）"""
        if not self._refresh_lock.acquire(blocking=False):
            return  # 上次刷新未完成，跳过本次
        def worker():
            try:
                bot_running = self.bot.is_running()
                relay_running = self.relay.is_running()
                fetch_text = self._compute_fetch_detail_text()
                analysis_text = self._compute_analysis_detail_text()
                health_status = self._load_health_status()
                self.root.after(0, lambda: self._apply_status_update(
                    bot_running, relay_running, fetch_text, analysis_text, health_status
                ))
            except Exception as e:
                logger.debug(f"状态刷新 worker 异常: {e}")
            finally:
                self._refresh_lock.release()

        threading.Thread(target=worker, daemon=True).start()

    def _apply_status_update(
        self,
        bot_running: bool,
        relay_running: bool,
        fetch_text: str,
        analysis_text: str,
        health_status: Optional[Dict],
    ) -> None:
        """在主线程中应用状态更新（仅做 UI 操作，不阻塞）"""
        # Bot 状态
        if bot_running:
            self.bot_status.config(text="状态：运行中", fg=self.colors['success'])
            self.bot_status_badge.config(text="ACTIVE", bg="#d1fae5", fg="#059669")
        else:
            self.bot_status.config(text="状态：已停止", fg=self.colors['danger'])
            self.bot_status_badge.config(text="STOPPED", bg="#fee2e2", fg="#dc2626")

        # Relay 状态
        if relay_running:
            self.relay_status.config(text="状态：运行中", fg=self.colors['success'])
            self.relay_status_badge.config(text="ACTIVE", bg="#d1fae5", fg="#059669")
        else:
            self.relay_status.config(text="状态：已停止", fg=self.colors['danger'])
            self.relay_status_badge.config(text="STOPPED", bg="#fee2e2", fg="#dc2626")

        # 内部模块状态
        module_bg = "#0f172a"
        if bot_running:
            self.fetch_status.config(text="● 运行中 (随主 Bot)", fg="#10b981", bg=module_bg)
            self.analysis_status.config(text="● 运行中 (随主 Bot)", fg="#10b981", bg=module_bg)
        else:
            self.fetch_status.config(text="● 停止", fg="#ef4444", bg=module_bg)
            self.analysis_status.config(text="● 停止", fg="#ef4444", bg=module_bg)

        self.fetch_detail.config(text=fetch_text)
        self.analysis_detail.config(text=analysis_text)
        self._apply_health_status(health_status)

        if hasattr(self, 'canvas'):
            self.canvas.update_idletasks()
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _apply_health_status(self, status: Optional[Dict]) -> None:
        """应用健康检查状态到 UI（由 _apply_status_update 调用）"""
        if not status:
            self.health_overall.config(text="整体状态：等待首次检查...", fg="gray")
            self.health_bot.config(text="BOT：等待检查...", fg="gray")
            self.health_relay.config(text="中继：等待检查...", fg="gray")
            self.health_issues.config(text="")
            self.health_last_check.config(text="上次检查：从未")
            return

        if status.get("overall_healthy", False):
            self.health_overall.config(text="整体状态：[OK] 健康", fg=self.colors['success'])
        else:
            self.health_overall.config(text="整体状态：[ERROR] 异常", fg=self.colors['danger'])

        bot_status = status.get("bot", {})
        if bot_status.get("healthy", False):
            self.health_bot.config(text="BOT：[OK] 健康", fg=self.colors['success'])
        else:
            self.health_bot.config(text="BOT：[ERROR] 异常", fg=self.colors['danger'])

        relay_status = status.get("relay", {})
        if relay_status.get("healthy", False):
            self.health_relay.config(text="中继：[OK] 健康", fg=self.colors['success'])
        else:
            self.health_relay.config(text="中继：[ERROR] 异常", fg=self.colors['danger'])

        all_issues = []
        if bot_status.get("issues"):
            all_issues.extend([f"BOT: {issue}" for issue in bot_status["issues"]])
        if relay_status.get("issues"):
            all_issues.extend([f"中继: {issue}" for issue in relay_status["issues"]])
        if all_issues:
            issues_text = "\n".join([f"• {issue}" for issue in all_issues[:5]])
            if len(all_issues) > 5:
                issues_text += f"\n... 还有 {len(all_issues) - 5} 个问题"
            self.health_issues.config(text=issues_text)
        else:
            self.health_issues.config(text="")

        timestamp = status.get("timestamp", "")
        if timestamp:
            try:
                dt = datetime.fromisoformat(timestamp)
                self.health_last_check.config(text=f"上次检查：{dt.strftime('%Y-%m-%d %H:%M:%S')}")
            except Exception:
                self.health_last_check.config(text=f"上次检查：{timestamp}")
        else:
            self.health_last_check.config(text="上次检查：未知")

    def _schedule_status_refresh(self) -> None:
        self._refresh_status()
        self.root.after(self._refresh_interval_ms, self._schedule_status_refresh)
    
    # ----------------- 健康检查相关 -----------------
    
    def _run_health_check(self) -> None:
        """运行健康检查（在后台线程中）"""
        try:
            if not HEALTH_CHECK_SCRIPT.exists():
                logger.warning(f"健康检查脚本不存在: {HEALTH_CHECK_SCRIPT}")
                return
            
            # 运行健康检查脚本，指定UTF-8编码避免Windows编码问题
            result = subprocess.run(
                [str(VENV_PYTHON), str(HEALTH_CHECK_SCRIPT)],
                cwd=str(BASE_DIR),
                capture_output=True,
                text=True,
                encoding='utf-8',
                errors='replace',  # 遇到编码错误时替换而不是失败
                timeout=30
            )
            
            if result.returncode == 0:
                logger.info("健康检查完成")
            else:
                logger.warning(f"健康检查脚本返回非零退出码: {result.returncode}")
        except Exception as e:
            logger.error(f"运行健康检查失败: {e}")
    
    def _start_health_check_loop(self) -> None:
        """启动健康检查循环（每30分钟）"""
        def health_check_worker():
            # 首次启动时等待5秒，让UI先显示
            time.sleep(5)
            while self.health_check_running:
                try:
                    # 立即执行一次检查
                    self._run_health_check()
                    # 等待30分钟（1800秒）
                    for _ in range(1800):
                        if not self.health_check_running:
                            break
                        time.sleep(1)
                except Exception as e:
                    logger.error(f"健康检查循环出错: {e}")
                    time.sleep(60)  # 出错后等待1分钟再继续
        
        self.health_check_running = True
        self.health_check_thread = threading.Thread(target=health_check_worker, daemon=True)
        self.health_check_thread.start()
        logger.info("健康检查循环已启动（每30分钟检查一次）")
    
    def _load_health_status(self) -> Optional[Dict]:
        """加载健康状态文件"""
        if not STATUS_FILE.exists():
            return None
        
        try:
            with open(STATUS_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"加载健康状态文件失败: {e}")
            return None
    
    def _update_health_status(self) -> None:
        """更新健康检查状态显示"""
        status = self._load_health_status()
        
        if not status:
            self.health_overall.config(text="整体状态：等待首次检查...", fg="gray")
            self.health_bot.config(text="BOT：等待检查...", fg="gray")
            self.health_relay.config(text="中继：等待检查...", fg="gray")
            self.health_issues.config(text="")
            self.health_last_check.config(text="上次检查：从未")
            return
        
        # 更新整体状态
        if status.get("overall_healthy", False):
            self.health_overall.config(text="整体状态：[OK] 健康", fg=self.colors['success'])
        else:
            self.health_overall.config(text="整体状态：[ERROR] 异常", fg=self.colors['danger'])
        
        # 更新BOT状态
        bot_status = status.get("bot", {})
        if bot_status.get("healthy", False):
            self.health_bot.config(text="BOT：[OK] 健康", fg=self.colors['success'])
        else:
            self.health_bot.config(text="BOT：[ERROR] 异常", fg=self.colors['danger'])
        
        # 更新中继状态
        relay_status = status.get("relay", {})
        if relay_status.get("healthy", False):
            self.health_relay.config(text="中继：[OK] 健康", fg=self.colors['success'])
        else:
            self.health_relay.config(text="中继：[ERROR] 异常", fg=self.colors['danger'])
        
        # 收集所有问题
        all_issues = []
        if bot_status.get("issues"):
            all_issues.extend([f"BOT: {issue}" for issue in bot_status["issues"]])
        if relay_status.get("issues"):
            all_issues.extend([f"中继: {issue}" for issue in relay_status["issues"]])
        
        if all_issues:
            issues_text = "\n".join([f"• {issue}" for issue in all_issues[:5]])  # 最多显示5个问题
            if len(all_issues) > 5:
                issues_text += f"\n... 还有 {len(all_issues) - 5} 个问题"
            self.health_issues.config(text=issues_text)
        else:
            self.health_issues.config(text="")
        
        # 更新检查时间
        timestamp = status.get("timestamp", "")
        if timestamp:
            try:
                dt = datetime.fromisoformat(timestamp)
                time_str = dt.strftime("%Y-%m-%d %H:%M:%S")
                self.health_last_check.config(text=f"上次检查：{time_str}")
            except:
                self.health_last_check.config(text=f"上次检查：{timestamp}")
        else:
            self.health_last_check.config(text="上次检查：未知")

    # ----------------- 关闭处理 -----------------

    def _on_close(self) -> None:
        # 停止健康检查循环
        self.health_check_running = False
        
        if messagebox.askyesno("退出", "是否同时终止 Bot 和 Relay 并退出控制面板？"):
            self._stop_bot()
            self._stop_relay()
            self.root.destroy()
        else:
            self.root.destroy()


def main() -> None:
    # 在某些终端编码非 UTF-8 的环境下，尽量避免 loguru/print 输出异常
    if sys.stdout and sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        try:
            import io

            sys.stdout = io.TextIOWrapper(
                sys.stdout.buffer, encoding="utf-8", errors="replace"
            )
        except Exception:
            pass

    try:
        root = tk.Tk()
        ControlPanel(root)
        root.mainloop()
    except Exception as e:
        # 如果启动失败，显示错误信息
        import traceback
        error_msg = f"控制面板启动失败:\n{str(e)}\n\n详细错误:\n{traceback.format_exc()}"
        print(error_msg)
        try:
            # 尝试显示错误对话框
            root = tk.Tk()
            root.withdraw()  # 隐藏主窗口
            messagebox.showerror("控制面板启动失败", error_msg)
            root.destroy()
        except:
            pass
        sys.exit(1)


if __name__ == "__main__":
    main()

