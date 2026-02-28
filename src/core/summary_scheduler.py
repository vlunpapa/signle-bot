"""
30分钟总结调度器
按照北京时间每半个准点（00分和30分）在告警群发送统计总结
"""
import asyncio
from datetime import datetime, timedelta, timezone
from loguru import logger
from telegram import Bot
from telegram.constants import ParseMode

try:
    from zoneinfo import ZoneInfo
except ImportError:
    # Python < 3.9 使用pytz作为备选
    try:
        import pytz
        ZoneInfo = pytz.timezone
    except ImportError:
        # 如果都没有，使用UTC+8手动计算（不推荐，但可以工作）
        ZoneInfo = None

from src.core.alert_tracker import get_alert_tracker

# 北京时间 UTC+8
BEIJING_UTC_OFFSET = timedelta(hours=8)


class SummaryScheduler:
    """30分钟总结调度器"""
    
    def __init__(self, bot: Bot, target_chat_id: int, interval_minutes: int = 30):
        """
        初始化总结调度器
        
        Args:
            bot: Telegram Bot实例
            target_chat_id: 目标群组ID（告警群）
            interval_minutes: 总结间隔（分钟），默认30分钟
        """
        self.bot = bot
        self.target_chat_id = target_chat_id
        self.interval_minutes = interval_minutes
        self.alert_tracker = get_alert_tracker()
        self.is_running = False
        self._task = None
    
    async def start(self):
        """启动定时总结任务"""
        if self.is_running:
            logger.warning("总结调度器已在运行")
            return
        
        self.is_running = True
        self._task = asyncio.create_task(self._run_loop())
        logger.info(f"✅ 30分钟总结调度器已启动，目标群组: {self.target_chat_id}")
    
    async def stop(self):
        """停止定时总结任务"""
        self.is_running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("总结调度器已停止")
    
    def _get_beijing_time(self) -> datetime:
        """获取当前北京时间"""
        if ZoneInfo:
            try:
                tz = ZoneInfo("Asia/Shanghai")
                return datetime.now(tz)
            except Exception:
                # 如果zoneinfo失败，使用UTC+8
                beijing_tz = timezone(BEIJING_UTC_OFFSET)
                return datetime.now(beijing_tz)
        else:
            # 使用UTC+8手动计算
            beijing_tz = timezone(BEIJING_UTC_OFFSET)
            return datetime.now(beijing_tz)
    
    def _get_next_scheduled_time(self) -> datetime:
        """
        计算下一个准点时间（00分或30分）
        
        Returns:
            datetime: 下一个准点的北京时间
        """
        beijing_now = self._get_beijing_time()
        current_minute = beijing_now.minute
        current_second = beijing_now.second
        
        # 如果当前分钟数 < 30，下一个准点是当前小时的30分
        # 如果当前分钟数 >= 30，下一个准点是下一个小时的00分
        if current_minute < 30:
            next_minute = 30
            next_hour = beijing_now.hour
        else:
            next_minute = 0
            next_hour = beijing_now.hour + 1
            # 如果超过23点，调整到第二天00点
            if next_hour >= 24:
                next_hour = 0
                # 需要增加一天
                next_time = beijing_now.replace(
                    hour=0,
                    minute=0,
                    second=0,
                    microsecond=0
                ) + timedelta(days=1)
                # 跳过后续处理，直接返回
                if next_time <= beijing_now or (current_minute in (0, 30) and current_second < 10):
                    if current_minute == 0:
                        next_time = beijing_now.replace(minute=30, second=0, microsecond=0)
                    elif current_minute == 30:
                        next_time = beijing_now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
                return next_time
        
        # 构建下一个准点时间
        next_time = beijing_now.replace(
            hour=next_hour,
            minute=next_minute,
            second=0,
            microsecond=0
        )
        
        # 如果计算出的下一个准点就是当前时间（说明正好在准点上），跳到下一个准点
        # 例如：当前是00:00:03，应该等到00:30，而不是立即发送
        if next_time <= beijing_now or (current_minute in (0, 30) and current_second < 10):
            # 如果当前在00分或30分的10秒内，等待到下一个准点
            if current_minute == 0:
                next_time = beijing_now.replace(minute=30, second=0, microsecond=0)
            elif current_minute == 30:
                next_hour = beijing_now.hour + 1
                if next_hour >= 24:
                    # 超过23点，调整到第二天00点
                    next_time = beijing_now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
                else:
                    next_time = beijing_now.replace(hour=next_hour, minute=0, second=0, microsecond=0)
        
        return next_time
    
    def _seconds_until_next_scheduled(self) -> float:
        """计算距离下一个准点的秒数"""
        beijing_now = self._get_beijing_time()
        next_time = self._get_next_scheduled_time()
        
        delta = next_time - beijing_now
        seconds = delta.total_seconds()
        
        # 确保返回值是正数
        if seconds <= 0:
            # 如果计算出的时间已经过了，等待下一个准点（30分钟后）
            seconds = 30 * 60
        
        return seconds
    
    async def _run_loop(self):
        """运行循环 - 按照北京时间每半个准点发送"""
        try:
            # 等待30秒后计算第一次发送时间（给系统一些时间收集数据）
            await asyncio.sleep(30)
            
            while self.is_running:
                try:
                    # 计算到下一个准点的等待时间
                    wait_seconds = self._seconds_until_next_scheduled()
                    
                    if wait_seconds > 0:
                        beijing_now = self._get_beijing_time()
                        next_time = self._get_next_scheduled_time()
                        logger.info(
                            f"⏰ 等待到下一个准点发送总结: "
                            f"当前时间={beijing_now.strftime('%H:%M:%S')}, "
                            f"下次发送={next_time.strftime('%H:%M')}, "
                            f"等待={wait_seconds:.0f}秒"
                        )
                        await asyncio.sleep(wait_seconds)
                    
                    # 发送总结
                    if self.is_running:  # 再次检查，避免在等待期间被停止
                        await self._send_summary()
                    
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    logger.error(f"总结调度器执行出错: {e}")
                    # 出错后等待5分钟再重试
                    await asyncio.sleep(5 * 60)
        except asyncio.CancelledError:
            logger.info("总结调度器任务已取消")
    
    async def _send_summary(self):
        """发送30分钟总结"""
        try:
            # 获取统计信息
            stats = self.alert_tracker.get_30min_stats()
            
            # 清理过期记录
            self.alert_tracker.cleanup_old_detected_tokens()
            
            # 格式化消息（使用北京时间）
            beijing_now = self._get_beijing_time()
            current_time = beijing_now.strftime("%Y-%m-%d %H:%M:%S (北京时间)")
            message = (
                f"📊 **30分钟统计总结**\n"
                f"时间: {current_time}\n\n"
                f"📈 **检测统计**\n"
                f"• 检测不重复CA: {stats['unique_cas']}次\n\n"
                f"🚨 **告警统计**\n"
                f"• 5分钟交易量告警: {stats['alert_volume_5k']}次\n"
                f"• 外源性爆发二段告警: {stats['alert_phase2']}次\n"
                f"• 总计告警: {stats['all_alerts']}次"
            )
            
            # 发送消息
            await self.bot.send_message(
                chat_id=self.target_chat_id,
                text=message,
                parse_mode=ParseMode.MARKDOWN,
                disable_web_page_preview=True
            )
            
            logger.info(
                f"✅ 30分钟总结已发送: "
                f"不重复CA={stats['unique_cas']}, "
                f"5分钟交易量告警={stats['alert_volume_5k']}, "
                f"二段爆发告警={stats['alert_phase2']}, "
                f"总计={stats['all_alerts']}"
            )
            
        except Exception as e:
            logger.error(f"发送30分钟总结失败: {e}")
