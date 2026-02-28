"""
Telegram Bot 命令系统
支持动态配置、策略管理等功能
"""
from typing import Optional, List
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from loguru import logger

from src.core.config import ConfigManager
from src.core.datasource import DataSourceMode


class BotCommands:
    """Bot命令处理器"""
    
    def __init__(self, config_manager: ConfigManager):
        self.config = config_manager
        # 内置策略列表（供展示和按钮选择使用）
        self._builtin_strategies: List[str] = [
            "量增价升",
            "缩量新高",
            "天量见顶",
            "5分钟交易量告警",
            "外源性爆发二段告警",
            "PVP金狗告警",
            "PVP慢起盘告警",
        ]
        # 策略详情说明（用于策略列表点击查看）
        self._strategy_descriptions: dict = {
            "量增价升": (
                "**量增价升**\n\n"
                "成交量放大且价格上涨时触发。\n\n"
                "• K线模式：成交量超过历史均值×倍数，且价格有涨幅\n"
                "• 链上模式：买入占比>60%且价格有涨幅\n\n"
                "适用：消息策略、开盘监测"
            ),
            "缩量新高": (
                "**缩量新高**\n\n"
                "价格创新高但成交量相对萎缩时触发。\n\n"
                "• 逻辑：量价背离，可能预示趋势减弱\n"
                "• 状态：策略框架已预留，待完善实现\n\n"
                "适用：消息策略、开盘监测"
            ),
            "天量见顶": (
                "**天量见顶**\n\n"
                "成交量异常放大伴随价格见顶信号时触发。\n\n"
                "• 逻辑：天量往往对应阶段性高点\n"
                "• 状态：策略框架已预留，待完善实现\n\n"
                "适用：消息策略、开盘监测"
            ),
            "5分钟交易量告警": (
                "**5分钟交易量告警**\n\n"
                "检测最近5分钟累计交易量是否超过阈值。\n\n"
                "• 数据：1分钟K线，连续5根累计\n"
                "• 默认阈值：$5,000 USD（可配置）\n"
                "• 触发：5分钟交易量 > 阈值\n\n"
                "适用：消息策略（需连续监测）"
            ),
            "外源性爆发二段告警": (
                "**外源性爆发二段告警**\n\n"
                "基于1分钟K线，寻找「价格三连阳 + 成交量二段放大」结构。\n\n"
                "• 价格：连续3根K线收盘价递增\n"
                "• 成交量：当前量 > 前M根均值×K（默认M=3, K=1.8）\n"
                "• 额外：近5分钟交易量需 > $10K USD\n\n"
                "适用：消息策略、开盘监测"
            ),
            "PVP金狗告警": (
                "**PVP金狗告警**\n\n"
                "使用30秒K线，捕捉新币快速拉升。\n\n"
                "• 价格：3根30S K线连续上涨\n"
                "• 开盘时间：代币创建至今 < 3分钟\n"
                "• 适合：新开盘、早期爆发\n\n"
                "适用：消息策略、开盘监测"
            ),
            "PVP慢起盘告警": (
                "**PVP慢起盘告警**\n\n"
                "使用30秒K线，捕捉温和放量上涨。\n\n"
                "• 价格：3根30S K线三连阳\n"
                "• 成交量：3根K线交易量持续上升\n"
                "• 特点：量价同步、稳健起盘\n\n"
                "适用：消息策略、开盘监测"
            ),
        }
    
    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """启动命令 - 显示欢迎信息"""
        user_id = update.effective_user.id
        username = update.effective_user.username or "用户"

        logger.info(f"/start 命令收到，user_id={user_id}, username={username}")
        
        # 为避免 Markdown 兼容问题，先发送一条简单纯文本
        try:
            text = (
                "欢迎使用量价信号机器人！\n\n"
                f"用户: @{username}\n"
                f"ID: {user_id}\n\n"
                "请使用下方按钮操作："
            )
            keyboard = [
                [InlineKeyboardButton("⚙️ 配置中心", callback_data="config:back")],
                [
                    InlineKeyboardButton("📋 查看可用策略", callback_data="config:list_strategies"),
                    InlineKeyboardButton("📌 查看当前配置", callback_data="config:status"),
                ],
            ]
            await update.message.reply_text(
                text,
                reply_markup=InlineKeyboardMarkup(keyboard)
            )
            logger.info(f"/start 欢迎消息已发送给 user_id={user_id}")
        except Exception as e:
            logger.error(f"/start 回复失败: {e}")
    
    async def set_datasource(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE
    ):
        """设置数据源模式（已简化，当前固定为 Helius K线模式）"""
        user_id = update.effective_user.id
        logger.info(f"/set_datasource 命令收到（已废弃配置，仅提示），user_id={user_id}")
        
        await update.message.reply_text(
            "📡 目前数据源模式已固定为 *Helius K线模式*（Solana 链上数据），无需手动切换。\n"
            "你只需要通过 `/set_strategy` 选择启用哪些策略即可。",
            parse_mode="Markdown"
        )
    
    async def list_strategies(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE
    ):
        """列出所有可用策略"""
        user_id = update.effective_user.id
        # 数据源模式已固定，无需展示用户模式
        
        # 获取内置策略
        builtin_strategies = self._builtin_strategies
        
        # 获取YAML自定义策略
        yaml_strategies = self.config.get_yaml_strategies()
        
        text = f"📋 **可用策略列表**\n\n"
        text += f"当前数据源模式: `Helius K线（Solana）`\n\n"
        
        text += "**内置策略：**\n"
        for strategy in builtin_strategies:
            enabled = strategy in self.config.get_user_strategies(user_id)
            status = "✅" if enabled else "⚪"
            text += f"{status} `{strategy}`\n"
        
        if yaml_strategies:
            text += "\n**自定义策略（YAML）：**\n"
            for strategy in yaml_strategies:
                enabled = strategy in self.config.get_user_strategies(user_id)
                status = "✅" if enabled else "⚪"
                text += f"{status} `{strategy}`\n"
        
        text += "\n使用 `/set_strategy <name>` 启用/禁用策略"
        
        await update.message.reply_text(text, parse_mode="Markdown")
    
    async def set_strategy(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE
    ):
        """启用/禁用策略
        
        - 无参数时：弹出按钮菜单，可点击多选
        - 带参数时：兼容旧用法，按名称切换
        """
        user_id = update.effective_user.id
        
        if not context.args:
            # 使用按钮方式选择策略
            await self._send_strategy_selection_menu(update, context, user_id)
            return
        
        strategy_name = " ".join(context.args)
        current_strategies = self.config.get_user_strategies(user_id)
        
        if strategy_name in current_strategies:
            # 禁用策略
            self.config.remove_user_strategy(user_id, strategy_name)
            await update.message.reply_text(
                f"⚪ 策略 `{strategy_name}` 已禁用",
                parse_mode="Markdown"
            )
        else:
            # 启用策略
            self.config.add_user_strategy(user_id, strategy_name)
            await update.message.reply_text(
                f"✅ 策略 `{strategy_name}` 已启用",
                parse_mode="Markdown"
            )
    
    async def _send_strategy_selection_menu(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
        user_id: int
    ):
        """发送策略选择菜单（可点击多选）"""
        # 所有可用策略 = 内置策略 + YAML策略
        builtin_strategies = self._builtin_strategies
        yaml_strategies = self.config.get_yaml_strategies()
        all_strategies: List[str] = builtin_strategies + yaml_strategies
        
        enabled = set(self.config.get_user_strategies(user_id))
        
        keyboard: List[List[InlineKeyboardButton]] = []
        row: List[InlineKeyboardButton] = []
        
        for name in all_strategies:
            is_enabled = name in enabled
            icon = "✅" if is_enabled else "⚪"
            button = InlineKeyboardButton(
                text=f"{icon} {name}",
                callback_data=f"toggle_strategy:{name}"
            )
            row.append(button)
            if len(row) == 2:
                keyboard.append(row)
                row = []
        
        if row:
            keyboard.append(row)
        
        # 完成按钮
        keyboard.append([
            InlineKeyboardButton("完成选择 ✅", callback_data="strategy_done")
        ])
        
        await update.message.reply_text(
            "🧠 请选择要启用/禁用的策略（点击切换，多选）：",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    
    async def handle_strategy_callback(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE
    ):
        """处理策略选择按钮回调"""
        query = update.callback_query
        if not query:
            return
        
        user_id = query.from_user.id
        data = query.data or ""
        
        try:
            if data.startswith("config:") or data.startswith("strat:"):
                await self._handle_config_callback(query, context, user_id, data)
                return

            if data == "goto_strategy_menu":
                # 从状态页面跳转到策略选择菜单
                await self._send_strategy_selection_menu_from_callback(query, context, user_id)
                await query.answer()
            
            elif data.startswith("toggle_strategy:"):
                # 切换单个策略启用状态
                strategy_name = data.split(":", 1)[1]
                current = self.config.get_user_strategies(user_id)
                
                if strategy_name in current:
                    self.config.remove_user_strategy(user_id, strategy_name)
                    status_msg = f"⚪ 已禁用策略：{strategy_name}"
                else:
                    self.config.add_user_strategy(user_id, strategy_name)
                    status_msg = f"✅ 已启用策略：{strategy_name}"
                
                # 更新按钮菜单状态
                await self._update_strategy_menu(query, user_id)
                await query.answer(status_msg, show_alert=False)
            
            elif data == "strategy_done":
                strategies = self.config.get_user_strategies(user_id)
                text = (
                    "✅ 策略配置已更新。\n\n"
                    f"当前启用策略：{', '.join(strategies) if strategies else '无'}\n\n"
                    "使用 `/status` 查看完整状态"
                )
                # 添加返回状态按钮
                keyboard = [
                    [
                        InlineKeyboardButton("📊 返回状态", callback_data="goto_status")
                    ]
                ]
                await query.edit_message_text(
                    text=text,
                    reply_markup=InlineKeyboardMarkup(keyboard)
                )
                await query.answer()
            
            elif data == "goto_status":
                # 从策略菜单返回状态页面
                await self._show_status_from_callback(query, user_id, context)
                await query.answer()
                
        except Exception as e:
            logger.error(f"处理策略回调失败: {e}")
            try:
                await query.answer("❌ 处理失败，请稍后重试", show_alert=True)
            except Exception:
                pass
    
    async def _handle_config_callback(
        self,
        query,
        context: ContextTypes.DEFAULT_TYPE,
        user_id: int,
        data: str
    ):
        """处理配置中心相关回调：config:message/monitor/status/back, strat:scope:name, strat:done:scope"""
        async def edit_fn(text: str, **kwargs):
            await query.edit_message_text(text=text, **kwargs)

        if data == "config:message":
            await self._send_strategy_menu_for_scope(edit_fn, user_id, "message")
            await query.answer()
        elif data == "config:monitor":
            await self._send_strategy_menu_for_scope(edit_fn, user_id, "monitor")
            await query.answer()
        elif data == "config:status":
            await self._show_config_status(edit_fn, user_id)
            await query.answer()
        elif data == "config:list_strategies":
            await self._show_list_strategies(edit_fn, user_id)
            await query.answer()
        elif data.startswith("config:strategy_info:"):
            strategy_name = data.split(":", 2)[2]
            await self._show_strategy_detail(edit_fn, user_id, strategy_name)
            await query.answer()
        elif data == "config:back":
            await self._send_config_menu(edit_fn, user_id)
            await query.answer()
        elif data.startswith("strat:"):
            parts = data.split(":", 2)
            if len(parts) >= 3:
                if parts[1] == "done":
                    # strat:done:message 或 strat:done:monitor
                    scope = parts[2]
                    strategies = (
                        self.config.get_message_strategies(user_id)
                        if scope == "message"
                        else self.config.get_monitor_strategies(user_id)
                    )
                    text = (
                        f"✅ 策略配置已保存。\n\n"
                        f"当前启用策略：{', '.join(strategies) if strategies else '无'}"
                    )
                    keyboard = [[InlineKeyboardButton("◀️ 返回主菜单", callback_data="config:back")]]
                    await query.edit_message_text(text=text, reply_markup=InlineKeyboardMarkup(keyboard))
                    await query.answer()
                elif parts[1] in ("message", "monitor"):
                    # strat:message:策略名 或 strat:monitor:策略名
                    scope = parts[1]
                    strategy_name = parts[2]
                    if scope == "message":
                        enabled = self.config.toggle_message_strategy(user_id, strategy_name)
                    else:
                        enabled = self.config.toggle_monitor_strategy(user_id, strategy_name)
                    status_msg = f"{'✅ 已启用' if enabled else '⚪ 已禁用'}：{strategy_name}"
                    await query.answer(status_msg, show_alert=False)
                    await self._update_strategy_menu_for_scope(query, user_id, scope)

    async def _update_strategy_menu_for_scope(self, query, user_id: int, scope: str):
        """更新策略选择菜单的按钮状态（按 scope）"""
        builtin_strategies = self._builtin_strategies
        yaml_strategies = self.config.get_yaml_strategies()
        all_strategies: List[str] = builtin_strategies + yaml_strategies

        enabled = (
            set(self.config.get_message_strategies(user_id))
            if scope == "message"
            else set(self.config.get_monitor_strategies(user_id))
        )

        keyboard: List[List[InlineKeyboardButton]] = []
        row: List[InlineKeyboardButton] = []

        for name in all_strategies:
            is_enabled = name in enabled
            icon = "✅" if is_enabled else "⚪"
            button = InlineKeyboardButton(
                text=f"{icon} {name}",
                callback_data=f"strat:{scope}:{name}"
            )
            row.append(button)
            if len(row) == 2:
                keyboard.append(row)
                row = []

        if row:
            keyboard.append(row)

        keyboard.append([InlineKeyboardButton("完成", callback_data=f"strat:done:{scope}")])
        keyboard.append([InlineKeyboardButton("◀️ 返回主菜单", callback_data="config:back")])

        await query.edit_message_reply_markup(reply_markup=InlineKeyboardMarkup(keyboard))

    async def _update_strategy_menu(
        self,
        query,
        user_id: int
    ):
        """更新策略选择菜单的按钮状态"""
        # 所有可用策略 = 内置策略 + YAML策略
        builtin_strategies = self._builtin_strategies
        yaml_strategies = self.config.get_yaml_strategies()
        all_strategies: List[str] = builtin_strategies + yaml_strategies
        
        enabled = set(self.config.get_user_strategies(user_id))
        
        keyboard: List[List[InlineKeyboardButton]] = []
        row: List[InlineKeyboardButton] = []
        
        for name in all_strategies:
            is_enabled = name in enabled
            icon = "✅" if is_enabled else "⚪"
            button = InlineKeyboardButton(
                text=f"{icon} {name}",
                callback_data=f"toggle_strategy:{name}"
            )
            row.append(button)
            if len(row) == 2:
                keyboard.append(row)
                row = []
        
        if row:
            keyboard.append(row)
        
        # 完成按钮
        keyboard.append([
            InlineKeyboardButton("完成选择 ✅", callback_data="strategy_done")
        ])
        
        # 更新消息的按钮菜单
        await query.edit_message_reply_markup(
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    
    async def _send_strategy_selection_menu_from_callback(
        self,
        query,
        context: ContextTypes.DEFAULT_TYPE,
        user_id: int
    ):
        """从回调查询发送策略选择菜单"""
        # 所有可用策略 = 内置策略 + YAML策略
        builtin_strategies = self._builtin_strategies
        yaml_strategies = self.config.get_yaml_strategies()
        all_strategies: List[str] = builtin_strategies + yaml_strategies
        
        enabled = set(self.config.get_user_strategies(user_id))
        
        keyboard: List[List[InlineKeyboardButton]] = []
        row: List[InlineKeyboardButton] = []
        
        for name in all_strategies:
            is_enabled = name in enabled
            icon = "✅" if is_enabled else "⚪"
            button = InlineKeyboardButton(
                text=f"{icon} {name}",
                callback_data=f"toggle_strategy:{name}"
            )
            row.append(button)
            if len(row) == 2:
                keyboard.append(row)
                row = []
        
        if row:
            keyboard.append(row)
        
        # 完成按钮和返回按钮
        keyboard.append([
            InlineKeyboardButton("完成选择 ✅", callback_data="strategy_done")
        ])
        keyboard.append([
            InlineKeyboardButton("📊 返回状态", callback_data="goto_status")
        ])
        
        await query.edit_message_text(
            "🧠 请选择要启用/禁用的策略（点击切换，多选）：",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    
    async def _show_status_from_callback(
        self,
        query,
        user_id: int,
        context: Optional[ContextTypes.DEFAULT_TYPE] = None
    ):
        """从回调查询显示状态（消息策略 + 开盘监测 + BOT状态）"""
        msg_strategies = self.config.get_message_strategies(user_id)
        mon_strategies = self.config.get_monitor_strategies(user_id)
        volume_mult = self.config.get_user_param(user_id, "volume_mult", 1.5)
        
        # 获取BOT运行状态（如果有context）
        bot_status = ""
        if context:
            bot_status = await self._get_bot_status(context)
            bot_status = f"\n🤖 **BOT运行状态**\n{bot_status}\n"
        
        status_text = f"""
📊 **当前配置状态**

👤 用户ID: `{user_id}`
📡 数据源模式: `Helius K线（Solana）`
📨 消息策略: `{', '.join(msg_strategies) if msg_strategies else '无'}`
📋 开盘监测: `{', '.join(mon_strategies) if mon_strategies else '无'}`
📈 成交量倍数: `{volume_mult}x`
{bot_status}
        """
        
        # 添加配置中心入口
        keyboard = [
            [
                InlineKeyboardButton("⚙️ 配置中心", callback_data="config:back")
            ]
        ]
        
        await query.edit_message_text(
            status_text,
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    
    async def set_volume_mult(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE
    ):
        """设置成交量倍数阈值"""
        user_id = update.effective_user.id
        
        if not context.args:
            current = self.config.get_user_param(user_id, "volume_mult", 1.5)
            await update.message.reply_text(
                f"当前成交量倍数阈值: `{current}`\n\n"
                "使用 `/set_volume_mult <value>` 设置\n"
                "例如: `/set_volume_mult 2.0`",
                parse_mode="Markdown"
            )
            return
        
        try:
            value = float(context.args[0])
            if value <= 0:
                raise ValueError("倍数必须大于0")
            
            self.config.set_user_param(user_id, "volume_mult", value)
            
            await update.message.reply_text(
                f"✅ 成交量倍数阈值已设置为: `{value}`",
                parse_mode="Markdown"
            )
        except ValueError as e:
            await update.message.reply_text(f"❌ 无效数值: {e}")
    
    async def help(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """帮助命令"""
        help_text = """
📖 **命令帮助**

发送 `/start` 使用按钮进入配置中心，可配置消息策略与开盘监测策略。

**常用命令：**
`/start` - 主菜单（配置中心、查看策略、查看配置）
`/status` - 查看当前配置状态
`/set_volume_mult <value>` - 设置成交量倍数阈值
`/help` - 显示此帮助
        """
        
        await update.message.reply_text(help_text, parse_mode="Markdown")
    
    async def _get_bot_status(self, context: ContextTypes.DEFAULT_TYPE) -> str:
        """
        获取BOT运行状态
        
        Args:
            context: Telegram Bot上下文
            
        Returns:
            str: 格式化的状态信息
        """
        try:
            # 检查application是否存在
            if not hasattr(context, 'application') or context.application is None:
                return "❌ BOT未初始化"
            
            app = context.application
            
            # 检查updater是否正在运行
            updater_running = False
            if hasattr(app, 'updater') and app.updater:
                try:
                    updater_running = app.updater.running
                except:
                    updater_running = False
            
            # 检查bot是否可访问
            bot_accessible = False
            bot_info = "未知"
            try:
                bot_me = await app.bot.get_me()
                bot_accessible = True
                bot_info = f"@{bot_me.username} (ID: {bot_me.id})"
            except Exception as e:
                logger.debug(f"获取Bot信息失败: {e}")
                bot_accessible = False
                bot_info = "无法连接"
            
            # 检查application状态
            app_running = False
            try:
                # 尝试检查application是否已启动
                if hasattr(app, '_initialized') and app._initialized:
                    app_running = True
                elif hasattr(app, 'running'):
                    app_running = app.running
                else:
                    # 如果无法直接检查，通过updater状态推断
                    app_running = updater_running
            except:
                app_running = False
            
            # 构建状态信息
            status_lines = []
            
            # BOT连接状态
            if bot_accessible:
                status_lines.append(f"✅ BOT连接: `{bot_info}`")
            else:
                status_lines.append(f"❌ BOT连接: `无法连接`")
            
            # Application状态
            if app_running:
                status_lines.append("✅ Application: `运行中`")
            else:
                status_lines.append("❌ Application: `未运行`")
            
            # Updater状态
            if updater_running:
                status_lines.append("✅ 消息轮询: `运行中`")
            else:
                status_lines.append("❌ 消息轮询: `已停止`")
            
            # 综合状态
            if bot_accessible and app_running and updater_running:
                overall_status = "✅ 正常运行"
            elif bot_accessible and (app_running or updater_running):
                overall_status = "⚠️ 部分运行"
            else:
                overall_status = "❌ 已停止"
            
            status_lines.insert(0, f"**状态**: {overall_status}")
            
            return "\n".join(status_lines)
            
        except Exception as e:
            logger.error(f"获取BOT状态失败: {e}")
            return f"❌ 状态检查失败: `{str(e)[:50]}`"
    
    async def config(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE
    ):
        """配置中心主入口 - 消息策略 / 开盘监测 / 当前状态"""
        try:
            user_id = update.effective_user.id
            chat_id = update.effective_chat.id
            logger.info(f"/config 命令收到，user_id={user_id}, chat_id={chat_id}")

            async def send_fn(text: str, **kwargs):
                await context.bot.send_message(chat_id=chat_id, text=text, **kwargs)

            await self._send_config_menu(send_fn, user_id)
        except Exception as e:
            logger.exception(f"/config 处理失败: {e}")
            try:
                await context.bot.send_message(
                    chat_id=update.effective_chat.id,
                    text=f"❌ 配置中心加载失败，请稍后重试。\n错误: {str(e)[:100]}"
                )
            except Exception:
                pass

    async def _send_config_menu(self, send_fn, user_id: int):
        """发送配置中心主菜单"""
        text = (
            "📊 **告警 BOT 配置中心**\n"
            "——————————————\n\n"
            "📨 **消息策略配置** — 对中转群消息实时策略匹配\n"
            "📋 **开盘监测配置** — 对录入 CA 每 2 分钟比对策略\n"
            "📌 **当前状态** — 查看两项功能的启用策略"
        )
        keyboard = [
            [InlineKeyboardButton("📨 消息策略配置", callback_data="config:message")],
            [InlineKeyboardButton("📋 开盘监测配置", callback_data="config:monitor")],
            [InlineKeyboardButton("📌 当前状态", callback_data="config:status")],
        ]
        await send_fn(text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))

    async def _send_strategy_menu_for_scope(
        self,
        send_fn,
        user_id: int,
        scope: str,
    ):
        """发送策略多选菜单（scope=message 或 monitor）"""
        builtin_strategies = self._builtin_strategies
        yaml_strategies = self.config.get_yaml_strategies()
        all_strategies: List[str] = builtin_strategies + yaml_strategies

        if scope == "message":
            enabled = set(self.config.get_message_strategies(user_id))
            title = "📨 消息策略配置"
            desc = "对中转群内转发的消息进行实时策略匹配。\n当消息中包含 Token/CA 时，将按下方策略进行分析。"
        else:
            enabled = set(self.config.get_monitor_strategies(user_id))
            title = "📋 开盘监测配置"
            desc = "对录入的新开盘 CA 进行持续监测（每 2 分钟比对一次）。\n仅输入纯 CA 文本即视为录入，将按下方策略定时检查。"

        text = f"{title}\n——————————————\n\n{desc}\n\n当前启用策略：{', '.join(enabled) if enabled else '无'}"
        keyboard: List[List[InlineKeyboardButton]] = []
        row: List[InlineKeyboardButton] = []

        for name in all_strategies:
            is_enabled = name in enabled
            icon = "✅" if is_enabled else "⚪"
            button = InlineKeyboardButton(
                text=f"{icon} {name}",
                callback_data=f"strat:{scope}:{name}"
            )
            row.append(button)
            if len(row) == 2:
                keyboard.append(row)
                row = []

        if row:
            keyboard.append(row)

        keyboard.append([InlineKeyboardButton("完成", callback_data=f"strat:done:{scope}")])
        keyboard.append([InlineKeyboardButton("◀️ 返回主菜单", callback_data="config:back")])

        await send_fn(text, reply_markup=InlineKeyboardMarkup(keyboard))

    async def _show_config_status(self, send_fn, user_id: int):
        """展示当前配置状态（消息策略 + 开盘监测）"""
        msg_strategies = self.config.get_message_strategies(user_id)
        mon_strategies = self.config.get_monitor_strategies(user_id)
        text = (
            "📌 **当前配置状态**\n"
            "——————————————\n\n"
            "📨 **消息策略匹配**\n"
            f"   策略：{', '.join(msg_strategies) if msg_strategies else '无'}\n"
            "   说明：对中转群消息实时分析\n\n"
            "📋 **开盘监测**\n"
            f"   策略：{', '.join(mon_strategies) if mon_strategies else '无'}\n"
            "   说明：每 2 分钟对录入 CA 比对策略"
        )
        keyboard = [[InlineKeyboardButton("◀️ 返回主菜单", callback_data="config:back")]]
        await send_fn(text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))

    async def _show_list_strategies(self, send_fn, user_id: int):
        """展示可用策略列表（可点击查看详情，启用请在配置中心操作）"""
        builtin_strategies = self._builtin_strategies
        yaml_strategies = self.config.get_yaml_strategies()
        msg_enabled = set(self.config.get_message_strategies(user_id))
        mon_enabled = set(self.config.get_monitor_strategies(user_id))

        text = "📋 **可用策略列表**\n——————————————\n\n"
        text += f"当前数据源: `Helius K线（Solana）`\n"
        text += f"已启用：消息 {len(msg_enabled)} 个，监测 {len(mon_enabled)} 个\n\n"
        text += "点击策略查看详情：\n"

        keyboard: List[List[InlineKeyboardButton]] = []
        row: List[InlineKeyboardButton] = []
        for s in builtin_strategies:
            btn = InlineKeyboardButton(f"📋 {s}", callback_data=f"config:strategy_info:{s}")
            row.append(btn)
            if len(row) == 2:
                keyboard.append(row)
                row = []
        if yaml_strategies:
            for s in yaml_strategies:
                btn_text = f"📋 {s[:12]}…" if len(s) > 12 else f"📋 {s}"
                btn = InlineKeyboardButton(btn_text, callback_data=f"config:strategy_info:{s}")
                row.append(btn)
                if len(row) == 2:
                    keyboard.append(row)
                    row = []
        if row:
            keyboard.append(row)
        text += "\n_启用/禁用策略请在「配置中心」操作_"
        keyboard.append([InlineKeyboardButton("◀️ 返回主菜单", callback_data="config:back")])
        await send_fn(text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))

    async def _show_strategy_detail(self, send_fn, user_id: int, strategy_name: str):
        """展示单个策略详情"""
        desc = self._strategy_descriptions.get(strategy_name)
        if desc:
            text = f"📖 策略详情\n——————————————\n\n{desc}"
        else:
            # YAML 自定义策略
            msg_enabled = strategy_name in self.config.get_message_strategies(user_id)
            mon_enabled = strategy_name in self.config.get_monitor_strategies(user_id)
            text = (
                f"📖 **{strategy_name}**\n"
                "——————————————\n\n"
                "自定义策略（YAML 配置），暂无详细说明。\n\n"
                f"• 消息策略：{'✅ 已启用' if msg_enabled else '⚪ 未启用'}\n"
                f"• 开盘监测：{'✅ 已启用' if mon_enabled else '⚪ 未启用'}\n\n"
                "_启用/禁用请在「配置中心」操作_"
            )
        keyboard = [[InlineKeyboardButton("◀️ 返回策略列表", callback_data="config:list_strategies")]]
        await send_fn(text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))

    async def status(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE
    ):
        """查看当前状态（消息策略 + 开盘监测 + BOT状态）"""
        user_id = update.effective_user.id
        
        msg_strategies = self.config.get_message_strategies(user_id)
        mon_strategies = self.config.get_monitor_strategies(user_id)
        volume_mult = self.config.get_user_param(user_id, "volume_mult", 1.5)
        
        # 获取BOT运行状态
        bot_status = await self._get_bot_status(context)
        
        status_text = f"""
📊 **当前配置状态**

👤 用户ID: `{user_id}`
📡 数据源模式: `Helius K线（Solana）`
📨 消息策略: `{', '.join(msg_strategies) if msg_strategies else '无'}`
📋 开盘监测: `{', '.join(mon_strategies) if mon_strategies else '无'}`
📈 成交量倍数: `{volume_mult}x`

🤖 **BOT运行状态**
{bot_status}
        """
        
        # 添加配置中心入口
        keyboard = [
            [
                InlineKeyboardButton("⚙️ 配置中心", callback_data="config:back")
            ]
        ]
        
        await update.message.reply_text(
            status_text, 
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

