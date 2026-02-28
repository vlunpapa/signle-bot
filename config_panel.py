"""
可视化配置面板

功能：
- 步骤引导配置：Bot Token、Pyrogram、群组ID、API、代理、本地缓存
- 取消引导：可随时退出引导模式
- 配置完成后：一键启动控制面板

适用场景：换群组、换账号、换设备时快速完成配置
"""

import os
import sys
import subprocess
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk, scrolledtext
from typing import Optional, Dict, List, Tuple

BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"
CONTROL_PANEL_SCRIPT = BASE_DIR / "control_panel.py"
VENV_PYTHON = BASE_DIR / "venv" / "Scripts" / "python.exe"
if not VENV_PYTHON.exists():
    VENV_PYTHON = Path(sys.executable)


# 配置项定义：(key, label, placeholder, required, help_text)
CONFIG_STEPS: List[Tuple[str, List[Tuple[str, str, str, bool, str]]]] = [
    ("步骤 1/6：Bot Token", [
        ("BOT_TOKEN", "信号 Bot Token", "从 @BotFather 获取", True,
         "主信号 Bot 的 Token，用于接收消息、发送告警"),
        ("RELAY_BOT_TOKEN", "转发 Bot Token（可选）", "可与信号 Bot 相同", False,
         "中继转发用的 Bot，建议单独创建以区分权限"),
    ]),
    ("步骤 2/6：Telegram 用户账户（Pyrogram）", [
        ("TELEGRAM_API_ID", "API ID", "从 my.telegram.org 获取", True,
         "访问 https://my.telegram.org 登录后创建应用获取"),
        ("TELEGRAM_API_HASH", "API Hash", "与 API ID 一起获取", True,
         "与 API ID 配套的密钥"),
        ("TELEGRAM_PHONE_NUMBER", "手机号", "+8613800138000", True,
         "带国家代码，用于 Pyrogram 登录监听中转群"),
    ]),
    ("步骤 3/6：群组 ID", [
        ("RELAY_SOURCE_CHAT_ID", "中转群 ID（监听）", "-5289715458", True,
         "DEBOT 等 Bot 推送消息的群组，中继在此监听"),
        ("RELAY_TARGET_CHAT_ID", "处理群 ID（转发目标）", "-5289715458", True,
         "信号 Bot 所在的群组，中继将消息转发到此"),
        ("SIGNAL_CHAT_ID", "告警目标群 ID", "-1003535598231", True,
         "交易信号/告警发送的目标群组"),
    ]),
    ("步骤 4/6：API 密钥（可选）", [
        ("HELIUS_API_KEY", "Helius API Key", "可选，链上数据用", False,
         "Solana 链上数据，当前主要用 GMGN 可暂不填"),
        ("GMGN_API_KEY", "GMGN API Key", "可选", False,
         "GMGN 数据源，浏览器模式可不用"),
    ]),
    ("步骤 5/6：代理（可选）", [
        ("TG_PROXY_URL", "Telegram 代理", "http://127.0.0.1:7890", False,
         "如需代理访问 Telegram，填 socks5/http 地址"),
    ]),
    ("步骤 6/6：其他", [
        ("MAX_CONCURRENT_TOKENS", "并发上限", "50", False,
         "同时处理的 Token 数量，默认 50"),
        ("GMGN_USE_BROWSER", "GMGN 浏览器模式", "true", False,
         "true=浏览器模式绕过 Cloudflare，false=API 模式"),
    ]),
]


def load_env() -> Dict[str, str]:
    """从 .env 加载配置"""
    result = {}
    if not ENV_PATH.exists():
        return result
    try:
        with open(ENV_PATH, "r", encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, _, value = line.partition("=")
                    key = key.strip()
                    value = value.strip().strip('"').strip("'")
                    result[key] = value
    except Exception:
        pass
    return result


def save_env(data: Dict[str, str]) -> bool:
    """保存配置到 .env（合并已有内容，仅更新 data 中的 key）"""
    try:
        existing = load_env()
        existing.update(data)
        data = existing

        order = []
        seen = set()
        for _, items in CONFIG_STEPS:
            for k, _, _, _, _ in items:
                if k not in seen:
                    order.append(k)
                    seen.add(k)
        for k in sorted(data.keys()):
            if k not in seen:
                order.append(k)

        lines = []
        for key in order:
            val = data.get(key, "")
            if " " in val or "#" in val or "\n" in val or not val:
                val_quoted = f'"{val}"' if val else ""
            else:
                val_quoted = val
            lines.append(f"{key}={val_quoted}")

        ENV_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(ENV_PATH, "w", encoding="utf-8") as f:
            f.write("# Telegram 信号 Bot 配置\n\n")
            f.write("\n".join(lines) + "\n")
        return True
    except Exception as e:
        messagebox.showerror("保存失败", str(e))
        return False


class ConfigPanel:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Telegram 信号 Bot - 配置向导")
        self.root.geometry("620x720")
        self.root.minsize(560, 600)

        self.data: Dict[str, str] = {}
        self.entries: Dict[str, tk.Entry] = {}
        self.step_index = 0
        self.wizard_mode = True  # 引导模式
        self.step_frame: Optional[tk.Frame] = None

        self._load_data()
        self._build_ui()

    def _load_data(self):
        self.data = load_env()

    def _build_ui(self):
        # 顶部：模式切换
        top = tk.Frame(self.root, padx=16, pady=12)
        top.pack(fill="x")

        self.mode_label = tk.Label(
            top, text="配置引导模式",
            font=("Segoe UI", 12, "bold"),
        )
        self.mode_label.pack(side="left")

        tk.Button(
            top, text="取消引导", font=("Segoe UI", 9),
            command=self._toggle_wizard,
        ).pack(side="right", padx=4)

        tk.Button(
            top, text="清除本地缓存", font=("Segoe UI", 9),
            command=self._clear_local_cache,
        ).pack(side="right", padx=4)

        tk.Button(
            top, text="直接编辑全部", font=("Segoe UI", 9),
            command=lambda: self._switch_to_full_edit(),
        ).pack(side="right", padx=4)

        # 主内容区
        self.main_frame = tk.Frame(self.root, padx=16, pady=8)
        self.main_frame.pack(fill="both", expand=True)

        if self.wizard_mode:
            self._show_step()
        else:
            self._show_full_edit()

        # 底部按钮
        self.footer_frame = tk.Frame(self.root, padx=16, pady=12)
        self.footer_frame.pack(fill="x")
        self._build_footer()

        # 状态栏
        self.status_frame = tk.Frame(self.root, bg="#e2e8f0", padx=16, pady=6)
        self.status_frame.pack(fill="x", side="bottom")
        self.status_label = tk.Label(
            self.status_frame, text="就绪", font=("Segoe UI", 9),
            bg="#e2e8f0", fg="#475569",
        )
        self.status_label.pack(side="left")

    def _build_footer(self):
        for w in self.footer_frame.winfo_children():
            w.destroy()
        if self.wizard_mode:
            tk.Button(
                self.footer_frame, text="◀ 上一步", font=("Segoe UI", 10),
                command=self._prev_step,
            ).pack(side="left", padx=4)
            tk.Button(
                self.footer_frame, text="下一步 ▶", font=("Segoe UI", 10),
                command=self._next_step,
            ).pack(side="left", padx=4)
            tk.Button(
                self.footer_frame, text="保存并完成", font=("Segoe UI", 10),
                command=self._save_and_finish,
            ).pack(side="left", padx=8)
        else:
            tk.Button(
                self.footer_frame, text="保存配置", font=("Segoe UI", 10),
                command=self._save_full,
            ).pack(side="left", padx=4)
        tk.Button(
            self.footer_frame, text="🚀 启动控制面板", font=("Segoe UI", 11, "bold"),
            bg="#22c55e", fg="white",
            command=self._launch_control_panel,
        ).pack(side="right", padx=4)

    def _toggle_wizard(self):
        """取消引导：切换到直接编辑模式（raw .env）"""
        self.wizard_mode = False
        self.mode_label.config(text="直接编辑模式")
        for w in self.main_frame.winfo_children():
            w.destroy()
        self._show_full_edit()
        self._build_footer()

    def _show_step(self):
        """显示当前步骤"""
        for w in self.main_frame.winfo_children():
            w.destroy()

        title, items = CONFIG_STEPS[self.step_index]
        lbl = tk.Label(
            self.main_frame, text=title,
            font=("Segoe UI", 14, "bold"),
        )
        lbl.pack(anchor="w", pady=(0, 16))

        card = tk.Frame(self.main_frame, bg="#f8fafc", padx=20, pady=16)
        card.pack(fill="x", pady=(0, 12))

        self.entries.clear()
        for key, label, placeholder, required, help_text in items:
            row = tk.Frame(card, bg="#f8fafc")
            row.pack(fill="x", pady=8)

            req_mark = " *" if required else ""
            tk.Label(
                row, text=f"{label}{req_mark}", font=("Segoe UI", 10),
                bg="#f8fafc", width=22, anchor="w",
            ).pack(side="left", padx=(0, 8))

            ent = tk.Entry(row, font=("Consolas", 10), width=36)
            ent.insert(0, self.data.get(key, ""))
            ent.pack(side="left", fill="x", expand=True)
            if "TOKEN" in key or "HASH" in key or "KEY" in key:
                ent.config(show="*")
            self.entries[key] = ent

            hint = tk.Label(
                row, text=help_text, font=("Segoe UI", 8),
                bg="#f8fafc", fg="#64748b",
            )
            hint.pack(anchor="w", padx=(0, 0), pady=(2, 0))

    def _collect_step_data(self):
        """从当前步骤收集数据到 self.data"""
        for key, ent in self.entries.items():
            self.data[key] = ent.get().strip()

    def _prev_step(self):
        self._collect_step_data()
        if self.step_index > 0:
            self.step_index -= 1
            self._show_step()

    def _next_step(self):
        self._collect_step_data()
        if self.step_index < len(CONFIG_STEPS) - 1:
            self.step_index += 1
            self._show_step()
        else:
            self._save_and_finish()

    def _save_and_finish(self):
        self._collect_step_data()
        if save_env(self.data):
            messagebox.showinfo("完成", "配置已保存到 .env\n\n点击「启动控制面板」开始使用。")
            self.step_index = 0
            self._show_step()

    def _switch_to_full_edit(self):
        """切换到直接编辑 .env 模式"""
        self.wizard_mode = False
        self.mode_label.config(text="直接编辑模式")
        for w in self.main_frame.winfo_children():
            w.destroy()
        self._show_full_edit()
        self._build_footer()

    def _show_full_edit(self):
        """显示 raw .env 编辑"""
        tk.Label(
            self.main_frame, text="直接编辑 .env 文件内容",
            font=("Segoe UI", 14, "bold"),
        ).pack(anchor="w", pady=(0, 8))

        txt = scrolledtext.ScrolledText(
            self.main_frame, font=("Consolas", 10),
            width=70, height=28,
        )
        txt.pack(fill="both", expand=True, pady=8)

        if ENV_PATH.exists():
            try:
                with open(ENV_PATH, "r", encoding="utf-8-sig") as f:
                    txt.insert("1.0", f.read())
            except Exception:
                txt.insert("1.0", "# 无法读取 .env\n")
        else:
            txt.insert("1.0", "# 新建 .env\n\nBOT_TOKEN=\nTELEGRAM_API_ID=\nTELEGRAM_API_HASH=\nTELEGRAM_PHONE_NUMBER=\nRELAY_SOURCE_CHAT_ID=\nRELAY_TARGET_CHAT_ID=\nSIGNAL_CHAT_ID=\n")

        self.full_text = txt
        self._full_edit_mode = True

    def _set_status(self, text: str):
        """更新状态栏"""
        if hasattr(self, "status_label"):
            self.status_label.config(text=text)
            self.root.update_idletasks()

    def _save_full(self):
        """保存配置（根据当前模式）"""
        self._set_status("正在保存...")
        self.root.update()
        if getattr(self, "_full_edit_mode", False) and hasattr(self, "full_text"):
            try:
                ENV_PATH.parent.mkdir(parents=True, exist_ok=True)
                with open(ENV_PATH, "w", encoding="utf-8") as f:
                    f.write(self.full_text.get("1.0", "end"))
                self._set_status("已保存")
                messagebox.showinfo("保存成功", "配置已保存到 .env")
            except Exception as e:
                self._set_status("保存失败")
                messagebox.showerror("保存失败", str(e))
        else:
            if self.wizard_mode:
                self._collect_step_data()
            elif self.entries:
                for key, ent in self.entries.items():
                    self.data[key] = ent.get().strip()
            if save_env(self.data):
                self._set_status("已保存")
                messagebox.showinfo("保存成功", "配置已保存。")
            else:
                self._set_status("保存失败")

    def _clear_local_cache(self):
        """清除本地缓存（换设备时使用）"""
        if not messagebox.askyesno("确认", "将删除：\n• data/config.db（用户策略配置）\n• message_relay_v2.session（Pyrogram 登录缓存）\n\n确定继续？"):
            return
        self._set_status("正在清除缓存...")
        self.root.update()
        cleared = []
        config_db = BASE_DIR / "data" / "config.db"
        if config_db.exists():
            try:
                config_db.unlink()
                cleared.append("config.db")
            except Exception as e:
                messagebox.showerror("删除失败", f"config.db: {e}")
        session_files = list(BASE_DIR.glob("*.session")) + list(BASE_DIR.glob("*.session-journal"))
        for f in session_files:
            try:
                f.unlink()
                cleared.append(f.name)
            except Exception:
                pass
        self._set_status("就绪")
        if cleared:
            messagebox.showinfo("已清除", f"已删除：{', '.join(cleared)}\n\n请重新配置并登录。")
        else:
            messagebox.showinfo("提示", "未找到可清除的缓存文件。")

    def _launch_control_panel(self):
        """启动控制面板"""
        if not CONTROL_PANEL_SCRIPT.exists():
            messagebox.showerror("错误", f"未找到 control_panel.py：{CONTROL_PANEL_SCRIPT}")
            return
        try:
            self._set_status("正在启动控制面板...")
            self.root.update()
            subprocess.Popen(
                [str(VENV_PYTHON), str(CONTROL_PANEL_SCRIPT)],
                cwd=str(BASE_DIR),
                creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0) if sys.platform == "win32" else 0,
            )
            self._set_status("已启动，即将关闭")
            messagebox.showinfo("已启动", "控制面板已在新窗口启动。\n\n本配置窗口将关闭。")
            self.root.quit()
        except Exception as e:
            self._set_status("启动失败")
            messagebox.showerror("启动失败", str(e))


def main():
    root = tk.Tk()
    app = ConfigPanel(root)
    root.mainloop()


if __name__ == "__main__":
    main()
