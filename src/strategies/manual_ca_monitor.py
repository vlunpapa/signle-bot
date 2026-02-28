"""
手动录入新开盘 CA 持续监测
在中转群仅输入 CA 文本时，识别为新开盘录入，进行持续监测
每 2 分钟比对策略，未触发则静默，触发则告警（第一行注明开盘监测告警）
"""
import re
import asyncio
from typing import Dict, Optional, List, Callable, Awaitable, Tuple
from datetime import datetime
from loguru import logger

from telegram import Bot
from telegram.constants import ParseMode

from src.strategies.engine import SignalResult


# Solana 地址：32-44 位 base58 字符
SOLANA_CA_PATTERN = re.compile(r'^[1-9A-HJ-NP-Za-km-z]{32,44}$')
# 以太坊地址
ETH_CA_PATTERN = re.compile(r'^0x[a-fA-F0-9]{40}$')


def is_ca_only(text: str) -> Optional[str]:
    """
    判断文本是否仅为 CA（合约地址）
    
    Returns:
        若为纯 CA 则返回去除空白后的 CA，否则返回 None
    """
    if not text or not isinstance(text, str):
        return None
    s = text.strip()
    if not s:
        return None
    # 排除多行、含空格、含其他字符
    if '\n' in s or ' ' in s or '\t' in s:
        return None
    if SOLANA_CA_PATTERN.match(s) or ETH_CA_PATTERN.match(s):
        return s
    return None


class ManualCAMonitor:
    """手动录入 CA 监测管理器 - 每 2 分钟比对策略，触发则告警"""
    
    def __init__(
        self,
        bot: Optional[Bot] = None,
        alert_chat_id: Optional[int] = None,
        duration_minutes: int = 60,
        check_interval_minutes: int = 2,
    ):
        self.bot = bot
        self.alert_chat_id = alert_chat_id
        self.duration_minutes = duration_minutes
        self.check_interval_minutes = check_interval_minutes
        # ca -> (added_at, user_id) 用于按用户获取监测策略
        self.entries: Dict[str, Tuple[datetime, int]] = {}
        self._lock = asyncio.Lock()
        self._check_task: Optional[asyncio.Task] = None
        self._running = False
        # 策略检查回调：(ca: str, user_id: int) -> Optional[SignalResult]
        self._check_callback: Optional[Callable[[str, int], Awaitable[Optional[SignalResult]]]] = None
    
    def set_bot(self, bot: Bot):
        self.bot = bot
    
    def set_alert_chat_id(self, chat_id: int):
        self.alert_chat_id = chat_id
    
    def set_check_callback(self, callback: Callable[[str, int], Awaitable[Optional[SignalResult]]]):
        """设置策略检查回调，用于每轮比对。回调接收 (ca, user_id)，user_id 用于获取该用户的监测策略配置"""
        self._check_callback = callback
    
    async def add_ca(self, ca: str, user_id: int) -> bool:
        """添加新 CA 到监测列表。user_id 用于获取该用户的监测策略配置"""
        async with self._lock:
            ca_lower = ca.strip()
            if not ca_lower:
                return False
            if ca_lower in self.entries:
                logger.info(f"CA 已在监测中: {ca_lower[:16]}...")
                return False
            self.entries[ca_lower] = (datetime.now(), user_id)
            logger.info(f"📋 新增开盘监测 CA: {ca_lower[:16]}..., 持续 {self.duration_minutes} 分钟, 每 {self.check_interval_minutes} 分钟比对策略")
        
        if not self.alert_chat_id or not self.bot:
            logger.warning("告警群或 Bot 未配置，无法发送开盘监测告警")
            return True
        
        if not self._running:
            self._running = True
            self._check_task = asyncio.create_task(self._check_loop())
        
        return True
    
    def _get_active_entries(self) -> List[Tuple[str, int]]:
        """获取未过期的 CA 列表（含 user_id），并移除已过期的"""
        now = datetime.now()
        result: List[Tuple[str, int]] = []
        to_remove = []
        
        for ca, (start, user_id) in list(self.entries.items()):
            delta = now - start
            if delta.total_seconds() >= self.duration_minutes * 60:
                to_remove.append(ca)
                continue
            result.append((ca, user_id))
        
        for ca in to_remove:
            del self.entries[ca]
            logger.info(f"⏹️ 开盘监测结束（已满{self.duration_minutes}分钟）: {ca[:16]}...")
        
        return result
    
    async def _check_loop(self):
        """每 check_interval_minutes 分钟执行一次策略比对"""
        try:
            while self._running:
                await asyncio.sleep(self.check_interval_minutes * 60)
                if not self._running:
                    break
                async with self._lock:
                    if not self.entries:
                        self._running = False
                        break
                    entries_list = self._get_active_entries()
                
                if not self._check_callback:
                    logger.debug("开盘监测：未设置策略检查回调，跳过")
                    continue
                
                for ca, user_id in entries_list:
                    try:
                        result = await self._check_callback(ca, user_id)
                        if result:
                            await self._send_opening_alert(result, ca)
                    except Exception as e:
                        logger.debug(f"开盘监测策略检查失败 {ca[:16]}...: {e}")
        except asyncio.CancelledError:
            pass
        finally:
            self._running = False
    
    async def _send_opening_alert(self, signal: SignalResult, token: str):
        """发送开盘监测告警（第一行注明开盘监测告警）"""
        if not self.bot or not self.alert_chat_id:
            return
        # 第一行注明开盘监测告警
        header = "📋 **开盘监测告警**\n——————————————\n\n"
        message = header + signal.message
        try:
            await self.bot.send_message(
                chat_id=self.alert_chat_id,
                text=message,
                parse_mode=ParseMode.MARKDOWN,
                disable_web_page_preview=True
            )
            logger.info(f"✅ 开盘监测告警已发送: {signal.strategy_name} - {token[:16]}...")
        except Exception as e:
            logger.error(f"发送开盘监测告警失败: {e}")
    
    async def stop(self):
        self._running = False
        if self._check_task is not None:
            self._check_task.cancel()
            try:
                await self._check_task
            except asyncio.CancelledError:
                pass
            self._check_task = None
