"""
消息监听器
监听Telegram群组消息，提取Token并触发策略分析
集成分析层：消息 → 解析 → 分析层 → 策略执行
"""
import re
import asyncio
import os
from typing import Optional, Dict
from telegram import Update
from telegram.ext import ContextTypes
from loguru import logger

from src.core.config import ConfigManager
from src.core.datasource import DataSourceMode, StandardKlineData
from src.core.alert_tracker import get_alert_tracker
from src.adapters.helius import HeliusAdapter
from src.adapters.gmgn import GMGNAdapter
from src.strategies.engine import StrategyEngine, SignalResult
from src.strategies.monitor import MonitoringManager
from src.strategies.manual_ca_monitor import ManualCAMonitor, is_ca_only
from src.bot.notifier import Notifier
from src.analysis.manager import AnalysisManager
from src.analysis.message_parser import MemeMessageParser


class TokenExtractor:
    """Token提取器 - 从消息中提取$TICKER或合约地址"""
    
    # 正则表达式模式
    PATTERNS = [
        r'\$([A-Z0-9]{2,10})\b',  # $PEPE, $BTC
        r'0x[a-fA-F0-9]{40}',      # 以太坊地址
        r'[1-9A-HJ-NP-Za-km-z]{32,44}',  # Solana地址
    ]
    
    @classmethod
    def extract(cls, text: str) -> list[str]:
        """
        从文本中提取所有Token符号或地址
        
        Returns:
            list[str]: Token列表（去重）
        """
        tokens = []
        
        for pattern in cls.PATTERNS:
            matches = re.findall(pattern, text, re.IGNORECASE)
            if matches:
                if isinstance(matches[0], tuple):
                    # 如果匹配结果是元组（有捕获组），取第一个元素
                    tokens.extend([m[0] if isinstance(m, tuple) else m for m in matches])
                else:
                    tokens.extend(matches)
        
        # 过滤：移除纯数字（除非是有效的合约地址格式）
        filtered_tokens = []
        for token in tokens:
            # 跳过纯数字（长度小于10的数字字符串，且不是以0x开头的）
            if token.isdigit() and len(token) < 10 and not token.startswith('0x'):
                logger.debug(f"过滤纯数字Token: {token}")
                continue
            filtered_tokens.append(token)
        
        # 去重并返回
        return list(set(filtered_tokens))


class MessageListener:
    """消息监听器"""
    
    def __init__(
        self,
        config_manager: ConfigManager,
        analysis_manager: Optional[AnalysisManager] = None,
        signal_chat_id: Optional[int] = None,
        max_concurrent_tokens: Optional[int] = None,
        adapters: Optional[Dict] = None,
    ):
        """
        初始化消息监听器
        
        Args:
            config_manager: 配置管理器
            analysis_manager: 分析管理器（可选）
            signal_chat_id: 信号发送的目标群组ID（可选）
            max_concurrent_tokens: 最大并发Token数量（可选，默认从环境变量读取或50）
            adapters: 数据源适配器字典（可选，如果不提供则自动创建）
        """
        self.config = config_manager
        self.extractor = TokenExtractor()
        self.parser = MemeMessageParser()
        self.strategy_engine = StrategyEngine(config_manager)
        self.notifier = Notifier()
        self.analysis_manager = analysis_manager
        self.signal_chat_id = signal_chat_id  # 信号发送的目标群组ID
        self.monitoring_manager = MonitoringManager()  # 监测任务管理器
        self.manual_ca_monitor = ManualCAMonitor(  # 开盘 CA 监测，每 2 分钟比对策略
            alert_chat_id=signal_chat_id,
            duration_minutes=60,
            check_interval_minutes=2
        )
        self.alert_tracker = get_alert_tracker()  # 告警追踪器（去重和统计）
        
        # 设置并发执行上限
        # 默认值：环境变量 MAX_CONCURRENT_TOKENS 或 50
        # 注意：Helius RPC限制为10 req/s（600次/分钟），GMGN浏览器模式受浏览器实例限制
        if max_concurrent_tokens is None:
            max_concurrent_tokens = int(os.getenv("MAX_CONCURRENT_TOKENS", "50"))
        
        self.max_concurrent_tokens = max_concurrent_tokens
        self.semaphore = asyncio.Semaphore(max_concurrent_tokens)
        
        logger.info(
            f"消息监听器初始化完成："
            f"最大并发Token数={self.max_concurrent_tokens}, "
            f"数据源=GMGN(K线)/Helius(链上数据), "
            f"API限流=Helius(10 req/s)/GMGN(浏览器模式)"
        )
        
        # 初始化数据源适配器（如果传入则使用传入的，否则自动创建）
        if adapters:
            self.adapters = adapters
            has_gmgn = "gmgn" in adapters
            has_helius = "helius" in adapters
            if has_gmgn:
                logger.info("✅ 使用传入的数据源适配器（GMGN）")
            if has_helius and isinstance(adapters.get("helius"), HeliusAdapter):
                logger.info(f"✅ Helius 适配器已加载")
            self.manual_ca_monitor.set_check_callback(self._run_opening_monitor_check)
        else:
            # 如果没有传入适配器，自动创建（兼容旧代码）
            helius_api_key = os.getenv("HELIUS_API_KEY")
            if not helius_api_key:
                logger.error("❌ 未配置HELIUS_API_KEY环境变量，无法创建Helius适配器")
                raise ValueError("HELIUS_API_KEY环境变量未配置")
            
            helius_api_key = helius_api_key.strip()
            try:
                helius_adapter = HeliusAdapter(api_key=helius_api_key)
                self.adapters = {
                    "helius": helius_adapter
                }
                logger.info(f"✅ 自动创建数据源适配器，Helius API密钥: {helius_api_key[:8]}...{helius_api_key[-4:]}")
                self.manual_ca_monitor.set_check_callback(self._run_opening_monitor_check)
            except ValueError as e:
                logger.error(f"❌ 自动创建Helius适配器失败: {e}")
                raise
    
    async def handle_message(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE
    ):
        """处理群组消息"""
        message = update.message
        if not message or not message.text:
            return

        # 获取 user_id（用于策略配置；群组匿名用户用 chat_id）
        from_user = message.from_user
        user_id = from_user.id if from_user else None
        if not user_id and message.chat.type in ("group", "supergroup"):
            user_id = abs(message.chat.id)
        if user_id is None:
            user_id = abs(message.chat.id)

        # 优先检测：仅 CA 的文本 = 手动录入新开盘，启动开盘监测（每2分钟比对策略）
        ca_only = is_ca_only(message.text)
        if ca_only:
            added = await self.manual_ca_monitor.add_ca(ca_only, user_id)
            if added:
                logger.info(f"📋 手动录入新开盘 CA: {ca_only[:16]}..., 已加入开盘监测（每2分钟比对策略，触发则告警）")
            return
        
        # 提取Token
        tokens = self.extractor.extract(message.text)
        if not tokens:
            return
        
        # 获取发送者信息（允许Bot和匿名用户）
        username = from_user.username if from_user else "未知用户"
        is_bot = from_user.is_bot if from_user else False
        
        # 记录消息来源信息
        logger.info(
            f"收到消息: 发送者={username} (ID: {user_id}, Bot: {is_bot}), "
            f"群组={message.chat.title if message.chat.title else message.chat.id}, "
            f"Token={tokens}"
        )
        
        logger.info(f"检测到Token: {tokens} (用户: {user_id}, 发送者: {username})")

        # 从原始消息中尝试提取更友好的 Symbol
        # 1. 优先匹配「买入 XXX 平均」模式（例如：2个钱包买入STC 平均$953.25）
        symbol_hint: Optional[str] = None
        try:
            match = re.search(r"买入\s*([^\s]+?)\s*平均", message.text)
            if match:
                symbol_hint = match.group(1).strip()
        except Exception:
            symbol_hint = None

        # 2. 如果没匹配到，再从提取到的 token 列表里找 $TICKER
        if not symbol_hint:
            for t in tokens:
                # 优先选择以 $ 开头的短符号作为显示名
                if t.startswith("$") and 2 <= len(t) <= 12:
                    symbol_hint = t.lstrip("$")
                    break

        # 如果有分析层，先进行消息解析和存储
        if self.analysis_manager:
            for token in tokens:
                # 解析Meme消息
                meme_message = self.parser.parse(message.text, token)
                if meme_message:
                    # 添加到分析层缓冲区
                    await self.analysis_manager.add_message(meme_message)
                    logger.debug(f"Meme消息已添加到分析层: {token}, 类型={meme_message.message_type}")
        
        # 异步处理每个Token（不阻塞）
        # 注意：策略执行仍然保留，但分析层会先进行分析
        # 使用信号量控制并发数量，避免超过API限制
        for token in tokens:
            asyncio.create_task(
                self._process_token_with_limit(token, user_id, message.chat.id, symbol_hint)
            )
    
    async def _process_token_with_limit(
        self,
        token: str,
        user_id: int,
        chat_id: int,
        symbol_hint: Optional[str] = None,
    ):
        """
        带并发限制的Token处理（包装器）
        
        使用信号量控制并发数量，避免超过API限制
        """
        async with self.semaphore:
            await self._process_token(token, user_id, chat_id, symbol_hint)
    
    async def _process_token(
        self,
        token: str,
        user_id: int,
        chat_id: int,
        symbol_hint: Optional[str] = None,
    ):
        """处理单个Token"""
        try:
            # 记录检测到的CA（用于30分钟统计）
            self.alert_tracker.record_detected_token(token)
            # 数据模式：现在统一使用K线模式（由GMGN/Helius等适配器内部处理）
            from src.core.datasource import DataSourceMode
            mode = DataSourceMode.KLINE
            
            # 选择数据源适配器（K线数据优先使用GMGN浏览器模式）
            adapter = self._select_adapter(token, mode)
            if not adapter:
                logger.warning(f"未找到可用适配器: {token}, mode={mode}")
                logger.warning(f"提示：K线数据使用GMGN浏览器模式，链上数据使用Helius")
                return
            
            logger.info(f"使用数据源: {adapter.get_source_name()}, token={token}")
            
            # 获取数据
            logger.info(f"获取数据: {token}, mode={mode.value}, 数据源={adapter.get_source_name()}")
            # 根据用户消息策略选择K线周期
            # 如果启用了"5分钟交易量告警"，获取1m和5m数据
            user_strategies = self.config.get_message_strategies(user_id)
            # 如果用户明确取消了所有策略，不启用默认策略
            # 只有在用户从未配置过策略时，才使用默认策略
            if not user_strategies:
                # 检查用户是否曾经配置过策略（通过检查是否有其他配置参数）
                # 如果用户明确取消了所有策略，应该尊重用户的选择
                logger.info(f"用户 {user_id} 未启用任何策略，跳过处理")
                return
            
            # 清理策略名称（移除可能的特殊字符）
            user_strategies = [s.strip().replace('<', '').replace('>', '') for s in user_strategies]
            logger.info(f"用户策略列表（清理后）: {user_strategies}")
            
            # 检查是否启用了"外源性爆发二段告警"策略
            if "外源性爆发二段告警" in user_strategies:
                # 一次性获取过去10分钟的10根1分钟K线数据
                logger.info(f"🚀 执行外源性爆发二段告警策略: {token}, 一次性获取过去10分钟K线数据")
                
                try:
                    # 获取过去10分钟的10根1分钟K线数据
                    # 注意：需要检查adapter是否支持limit参数（HeliusAdapter支持）
                    if hasattr(adapter, 'get_data'):
                        # 尝试传递limit参数（如果适配器支持）
                        try:
                            klines = await adapter.get_data(
                                token=token,
                                mode=DataSourceMode.KLINE,
                                intervals=["1m"],
                                limit=10
                            )
                        except TypeError:
                            # 如果适配器不支持limit参数，使用默认方式
                            logger.warning(f"适配器不支持limit参数，使用默认方式获取K线数据: {token}")
                            klines = await adapter.get_data(
                                token=token,
                                mode=DataSourceMode.KLINE,
                                intervals=["1m"]
                            )
                            # 如果只返回1根K线，需要多次获取（不推荐，但作为fallback）
                            if isinstance(klines, list) and len(klines) == 1:
                                logger.warning(f"只获取到1根K线，无法执行外源性爆发二段告警策略: {token}")
                                return
                    else:
                        klines = await adapter.get_data(
                            token=token,
                            mode=DataSourceMode.KLINE,
                            intervals=["1m"]
                        )
                    
                    if not klines or (isinstance(klines, list) and len(klines) < 6):
                        logger.warning(f"获取的K线数据不足（需要至少6根）: {token}, 实际={len(klines) if isinstance(klines, list) else 0}")
                        return
                    
                    # 确保klines是列表格式
                    if not isinstance(klines, list):
                        klines = [klines]
                    
                    # 按时间排序（从旧到新）
                    klines = sorted(klines, key=lambda x: x.timestamp)
                    
                    logger.info(f"✅ 成功获取{len(klines)}根K线数据: {token}")
                    
                    # 使用滑动窗口判断是否符合外源性爆发二段告警策略
                    # 检查用户当前是否仍然启用了该策略（可能在获取数据过程中被取消）
                    current_strategies = self.config.get_message_strategies(user_id)
                    if "外源性爆发二段告警" not in current_strategies:
                        logger.info(f"⏭️  外源性爆发二段告警已取消，跳过分析: {token}")
                        return
                    
                    # 获取token元数据（名称和创建时间）
                    # 优先使用中转群消息中的 Symbol 提示，其次使用 Helius 元数据
                    token_name = symbol_hint
                    token_creation_time = None
                    try:
                        # 尝试从Helius适配器获取元数据
                        if hasattr(adapter, '_get_token_metadata'):
                            metadata = await adapter._get_token_metadata(token)
                            if metadata:
                                # 如果消息中没有 Symbol 提示，再使用链上元数据名称
                                if not token_name:
                                    token_name = metadata.get('name') or metadata.get('symbol')
                                # 尝试获取创建时间（通过获取最早的交易）
                                if hasattr(adapter, '_get_earliest_transaction_time'):
                                    creation_time = await adapter._get_earliest_transaction_time(token)
                                    if creation_time:
                                        token_creation_time = creation_time.strftime('%Y-%m-%d %H:%M:%S')
                    except Exception as e:
                        logger.debug(f"获取token元数据失败（不影响策略执行）: {e}")
                    
                    # 执行策略分析
                    result = await self.strategy_engine.builtin.external_burst_phase2(
                        klines=klines,
                        m=3,
                        k=1.8,
                        min_volume_hits=1,
                        token_name=token_name,
                        token_creation_time=token_creation_time
                    )
                    
                    if result:
                        # 再次检查策略是否仍然启用（防止在策略执行过程中被取消）
                        current_strategies_check = self.config.get_message_strategies(user_id)
                        if "外源性爆发二段告警" not in current_strategies_check:
                            logger.info(f"⏭️  外源性爆发二段告警已取消，跳过告警: {token}")
                            return
                        
                        # 检查是否应该告警（10分钟去重）
                        should_alert, time_since_last = self.alert_tracker.should_alert(token)
                        
                        if should_alert:
                            logger.warning(f"🚀 外源性爆发二段告警触发: {token}")
                            # 记录告警
                            self.alert_tracker.record_alert(
                                token=token,
                                strategy_name=result.strategy_name,
                                signal_strength=result.signal_strength
                            )
                            # 发送信号到目标群组（会包含24小时统计）
                            target_chat_id = self.signal_chat_id if self.signal_chat_id else chat_id
                            await self.notifier.send_signal(target_chat_id, result, token=token)
                        else:
                            logger.info(
                                f"⏭️  外源性爆发二段告警已忽略（去重）: {token}, "
                                f"距离上次告警={time_since_last:.1f}秒"
                            )
                    else:
                        logger.debug(f"外源性爆发二段告警未触发: {token}")
                        # 如果只启用了"外源性爆发二段告警"策略，直接返回（不继续执行其他策略）
                        if len(user_strategies) == 1 and "外源性爆发二段告警" in user_strategies:
                            logger.debug(f"只启用了外源性爆发二段告警策略，未触发，直接返回: {token}")
                            return
                        # 如果还有其他策略，继续执行
                        logger.debug(f"外源性爆发二段告警未触发，但还有其他策略，继续处理: {token}")
                        
                except Exception as e:
                    logger.error(f"执行外源性爆发二段告警策略失败: {token}, error={e}")
                    import traceback
                    logger.error(traceback.format_exc())
                    # 如果执行失败，且只启用了"外源性爆发二段告警"策略，直接返回
                    if len(user_strategies) == 1 and "外源性爆发二段告警" in user_strategies:
                        logger.debug(f"外源性爆发二段告警执行失败，且只启用了该策略，直接返回: {token}")
                        return
            
            # 检查是否启用了 PVP 系列策略（需 30S K 线：PVP金狗告警、PVP慢起盘告警）
            pvp_strategies = [s for s in ["PVP金狗告警", "PVP慢起盘告警"] if s in user_strategies]
            if pvp_strategies:
                logger.info(f"🚀 执行PVP策略: {token}, 策略={pvp_strategies}, 获取30S K线数据")
                try:
                    klines_30s = None
                    if hasattr(adapter, 'get_data'):
                        try:
                            klines_30s = await adapter.get_data(
                                token=token,
                                mode=DataSourceMode.KLINE,
                                intervals=["30s"],
                                limit=6
                            )
                        except TypeError:
                            klines_30s = await adapter.get_data(
                                token=token,
                                mode=DataSourceMode.KLINE,
                                intervals=["30s"]
                            )
                    else:
                        klines_30s = await adapter.get_data(
                            token=token,
                            mode=DataSourceMode.KLINE,
                            intervals=["30s"]
                        )
                    
                    if not klines_30s or (isinstance(klines_30s, list) and len(klines_30s) < 3):
                        logger.warning(f"PVP策略：30S K线数据不足: {token}, 实际={len(klines_30s) if isinstance(klines_30s, list) else 0}")
                    else:
                        if not isinstance(klines_30s, list):
                            klines_30s = [klines_30s]
                        klines_30s = sorted(klines_30s, key=lambda x: x.timestamp)
                        
                        current_strategies = self.config.get_message_strategies(user_id)
                        if not any(s in current_strategies for s in pvp_strategies):
                            return
                        
                        token_name_pvp = symbol_hint
                        token_creation_time_pvp = None
                        try:
                            if hasattr(adapter, '_get_token_metadata'):
                                metadata = await adapter._get_token_metadata(token)
                                if metadata:
                                    if not token_name_pvp:
                                        token_name_pvp = metadata.get('name') or metadata.get('symbol')
                                    if hasattr(adapter, '_get_earliest_transaction_time'):
                                        creation_time = await adapter._get_earliest_transaction_time(token)
                                        if creation_time:
                                            token_creation_time_pvp = creation_time
                        except Exception as e:
                            logger.debug(f"获取token元数据失败（PVP）: {e}")

                        # 执行 PVP金狗告警
                        if "PVP金狗告警" in pvp_strategies:
                            result = await self.strategy_engine.builtin.pvp_gold_dog(
                                klines=klines_30s,
                                max_open_minutes=3.0,
                                token_name=token_name_pvp,
                                token_creation_time=token_creation_time_pvp,
                            )
                            if result:
                                current_strategies_check = self.config.get_message_strategies(user_id)
                                if "PVP金狗告警" not in current_strategies_check:
                                    pass
                                else:
                                    should_alert, _ = self.alert_tracker.should_alert(token)
                                    if should_alert:
                                        logger.warning(f"🐕 PVP金狗告警触发: {token}")
                                        self.alert_tracker.record_alert(
                                            token=token,
                                            strategy_name=result.strategy_name,
                                            signal_strength=result.signal_strength
                                        )
                                        target_chat_id = self.signal_chat_id if self.signal_chat_id else chat_id
                                        await self.notifier.send_signal(target_chat_id, result, token=token)
                                    else:
                                        logger.info(f"⏭️  PVP金狗告警已忽略（去重）: {token}")

                        # 执行 PVP慢起盘告警
                        if "PVP慢起盘告警" in pvp_strategies:
                            result = await self.strategy_engine.builtin.pvp_slow_start(
                                klines=klines_30s,
                                token_name=token_name_pvp,
                            )
                            if result:
                                current_strategies_check = self.config.get_message_strategies(user_id)
                                if "PVP慢起盘告警" not in current_strategies_check:
                                    pass
                                else:
                                    should_alert, _ = self.alert_tracker.should_alert(token)
                                    if should_alert:
                                        logger.warning(f"📈 PVP慢起盘告警触发: {token}")
                                        self.alert_tracker.record_alert(
                                            token=token,
                                            strategy_name=result.strategy_name,
                                            signal_strength=result.signal_strength
                                        )
                                        target_chat_id = self.signal_chat_id if self.signal_chat_id else chat_id
                                        await self.notifier.send_signal(target_chat_id, result, token=token)
                                    else:
                                        logger.info(f"⏭️  PVP慢起盘告警已忽略（去重）: {token}")

                        if len(user_strategies) == len(pvp_strategies) and all(s in user_strategies for s in pvp_strategies):
                            return
                except Exception as e:
                    logger.error(f"执行PVP策略失败: {token}, error={e}")
                    if len(user_strategies) == len(pvp_strategies) and all(s in user_strategies for s in pvp_strategies):
                        return
            
            # 检查是否启用了"5分钟交易量告警"策略（需要连续监测）
            if "5分钟交易量告警" in user_strategies or "volume_alert_5k" in user_strategies:
                # 启动连续监测任务（用于5分钟累计交易量告警）
                logger.info(f"🚀 启动连续监测: {token}, 策略=5分钟交易量告警")
                
                # 告警回调（5分钟累计交易量超过阈值）
                async def alert_callback(t: str, total_volume: float):
                    """5分钟累计交易量告警回调"""
                    # 检查用户当前是否启用了"5分钟交易量告警"策略
                    # 如果用户取消了策略，即使监测任务在运行，也不应该触发告警
                    current_strategies = self.config.get_message_strategies(user_id)
                    if "5分钟交易量告警" not in current_strategies and "volume_alert_5k" not in current_strategies:
                        logger.info(
                            f"⏭️  5分钟交易量告警已取消，跳过告警: {t}, "
                            f"当前策略={current_strategies}, 累计交易量=${total_volume:,.2f}"
                        )
                        return
                    
                    volume_threshold = self.config.get_user_param(user_id, "volume_threshold_5k", 5000.0)
                    
                    # 获取Token信息（从最近的数据中）
                    try:
                        latest_data = await adapter.get_data(
                            token=t,
                            mode=DataSourceMode.KLINE,
                            intervals=["1m"]
                        )
                        if latest_data and len(latest_data) > 0:
                            kline_data = latest_data[0] if isinstance(latest_data, list) else latest_data
                            token_symbol = kline_data.symbol.split("/")[0] if "/" in kline_data.symbol else kline_data.symbol
                            token_address = kline_data.token_address or t
                            market_cap = kline_data.market_cap
                            
                            # 格式化市值
                            if market_cap:
                                if market_cap >= 1_000_000_000:
                                    mc_str = f"${market_cap/1_000_000_000:.2f}B"
                                elif market_cap >= 1_000_000:
                                    mc_str = f"${market_cap/1_000_000:.2f}M"
                                elif market_cap >= 1_000:
                                    mc_str = f"${market_cap/1_000:.2f}K"
                                else:
                                    mc_str = f"${market_cap:,.2f}"
                            else:
                                mc_str = "N/A"
                        else:
                            token_symbol = t
                            token_address = t
                            mc_str = "N/A"
                    except Exception as e:
                        logger.warning(f"获取Token信息失败: {e}")
                        token_symbol = t
                        token_address = t
                        mc_str = "N/A"
                    
                    # 格式化CA地址
                    ca_display = f"`{token_address}`" if token_address != "N/A" else "N/A"
                    
                    # 创建"5分钟交易量告警"信号
                    from datetime import datetime
                    signal = SignalResult(
                        strategy_name="5分钟交易量告警",
                        token=t,
                        signal_strength=min(100, int((total_volume / volume_threshold) * 20)),
                        message=f"🔔 **5分钟交易量告警**\n"
                               f"Symbol: {token_symbol}\n"
                               f"CA: {ca_display}\n"
                               f"5分钟累计交易量: ${total_volume:,.2f}\n"
                               f"阈值: ${volume_threshold:,.2f}\n"
                               f"超过阈值: ${total_volume - volume_threshold:,.2f}\n"
                               f"代币当前MC: {mc_str}",
                        data={"total_volume": total_volume, "threshold": volume_threshold},
                        timestamp=datetime.now().isoformat()
                    )
                    
                    # 检查是否应该告警（10分钟去重）
                    should_alert, time_since_last = self.alert_tracker.should_alert(t)
                    
                    if should_alert:
                        # 记录告警
                        self.alert_tracker.record_alert(
                            token=t,
                            strategy_name=signal.strategy_name,
                            signal_strength=signal.signal_strength
                        )
                        # 发送信号到目标群组
                        target_chat_id = self.signal_chat_id if self.signal_chat_id else chat_id
                        logger.info(
                            f"🔔 发送5分钟交易量告警: {t}, "
                            f"累计交易量=${total_volume:,.2f}, "
                            f"目标群组={target_chat_id}"
                        )
                        await self.notifier.send_signal(target_chat_id, signal, token=t)
                    else:
                        logger.info(
                            f"⏭️  5分钟交易量告警已忽略（去重）: {t}, "
                            f"距离上次告警={time_since_last:.1f}秒"
                        )
                
                # 每分钟数据回调（用于5分钟累计交易量计算）
                async def minute_callback(t: str, data: StandardKlineData, minute: int):
                    """每分钟返回数据的回调（仅用于5分钟交易量告警）"""
                    logger.info(
                        f"📊 [{minute}/5] {t}: "
                        f"1分钟交易量=${data.volume:,.2f}, "
                        f"价格=${data.close:.8f}, "
                        f"时间={data.timestamp.strftime('%H:%M:%S')}"
                    )
                
                # 启动监测任务（5分钟）
                await self.monitoring_manager.start_monitoring(
                    token=token,
                    adapter=adapter,
                    callback=minute_callback,
                    alert_callback=alert_callback,
                    duration_minutes=5
                )
                
                # 不执行传统策略，直接返回（监测任务会异步执行）
                return
            
            # 其他策略：使用传统方式
            # 优化：只使用1m K线，移除5m和15m
            if mode == DataSourceMode.KLINE:
                intervals = ["1m"]  # 只使用1分钟K线
            else:
                intervals = None
            
            data = await adapter.get_data(
                token=token,
                mode=mode,
                intervals=intervals
            )
            
            if not data:
                logger.warning(f"未获取到数据: {token}")
                return
            
            logger.info(f"成功获取数据: {token}, 数据量={len(data) if isinstance(data, list) else 1}")
            
            # 执行策略
            logger.info(f"开始执行策略分析: {token}")
            signals = await self.strategy_engine.execute_strategies(
                token=token,
                data=data,
                user_id=user_id,
                mode=mode
            )
            
            logger.info(f"策略分析完成: {token}, 信号数量={len(signals)}")
            
            # 发送通知（带去重和统计）
            # 如果配置了信号目标群组，发送到目标群组；否则发送到消息来源群组
            target_chat_id = self.signal_chat_id if self.signal_chat_id else chat_id
            for signal in signals:
                # 检查是否应该告警（10分钟去重）
                should_alert, time_since_last = self.alert_tracker.should_alert(token)
                
                if should_alert:
                    # 记录告警
                    self.alert_tracker.record_alert(
                        token=token,
                        strategy_name=signal.strategy_name,
                        signal_strength=signal.signal_strength
                    )
                    logger.info(
                        f"发送信号通知: {token}, 策略={signal.strategy_name}, "
                        f"强度={signal.signal_strength}, 目标群组={target_chat_id}"
                    )
                    await self.notifier.send_signal(target_chat_id, signal, token=token)
                else:
                    logger.info(
                        f"⏭️  信号已忽略（去重）: {token}, 策略={signal.strategy_name}, "
                        f"距离上次告警={time_since_last:.1f}秒"
                    )
            
        except Exception as e:
            logger.error(f"处理Token失败 {token}: {e}")
    
    async def _run_opening_monitor_check(self, ca: str, user_id: int) -> Optional[SignalResult]:
        """
        开盘监测策略检查：对 CA 执行用户配置的监测策略
        返回第一个触发的策略结果，未触发则返回 None
        """
        adapter = self._select_adapter(ca, DataSourceMode.KLINE)
        if not adapter:
            return None

        monitor_strategies = self.config.get_monitor_strategies(user_id)
        if not monitor_strategies:
            return None

        # 1. 外源性爆发二段告警（1m K线）
        if "外源性爆发二段告警" in monitor_strategies:
            try:
                klines_1m = None
                if hasattr(adapter, 'get_data'):
                    try:
                        klines_1m = await adapter.get_data(
                            token=ca,
                            mode=DataSourceMode.KLINE,
                            intervals=["1m"],
                            limit=10
                        )
                    except TypeError:
                        klines_1m = await adapter.get_data(
                            token=ca,
                            mode=DataSourceMode.KLINE,
                            intervals=["1m"]
                        )
                if isinstance(klines_1m, list) and len(klines_1m) >= 6:
                    klines_1m = sorted(klines_1m, key=lambda x: x.timestamp)
                    token_name = None
                    token_creation_time = None
                    if hasattr(adapter, '_get_token_metadata'):
                        try:
                            metadata = await adapter._get_token_metadata(ca)
                            if metadata:
                                token_name = metadata.get('name') or metadata.get('symbol')
                                if hasattr(adapter, '_get_earliest_transaction_time'):
                                    ct = await adapter._get_earliest_transaction_time(ca)
                                    if ct:
                                        token_creation_time = ct.strftime('%Y-%m-%d %H:%M:%S')
                        except Exception:
                            pass
                    result = await self.strategy_engine.builtin.external_burst_phase2(
                        klines=klines_1m,
                        m=3, k=1.8, min_volume_hits=1,
                        token_name=token_name,
                        token_creation_time=token_creation_time,
                    )
                    if result:
                        should_alert, _ = self.alert_tracker.should_alert(ca)
                        if should_alert:
                            self.alert_tracker.record_alert(ca, result.strategy_name, result.signal_strength)
                            return result
                        return None
            except Exception as e:
                logger.debug(f"开盘监测 外源性爆发二段 {ca[:16]}...: {e}")

        # 2. PVP金狗、PVP慢起盘（30s K线）
        if "PVP金狗告警" in monitor_strategies or "PVP慢起盘告警" in monitor_strategies:
            try:
                klines_30s = None
                if hasattr(adapter, 'get_data'):
                    try:
                        klines_30s = await adapter.get_data(
                            token=ca,
                            mode=DataSourceMode.KLINE,
                            intervals=["30s"],
                            limit=6
                        )
                    except TypeError:
                        klines_30s = await adapter.get_data(
                            token=ca,
                            mode=DataSourceMode.KLINE,
                            intervals=["30s"]
                        )
                if isinstance(klines_30s, list) and len(klines_30s) >= 3:
                    klines_30s = sorted(klines_30s, key=lambda x: x.timestamp)
                    token_name = None
                    token_creation_time = None
                    if hasattr(adapter, '_get_token_metadata'):
                        try:
                            metadata = await adapter._get_token_metadata(ca)
                            if metadata:
                                token_name = metadata.get('name') or metadata.get('symbol')
                                if hasattr(adapter, '_get_earliest_transaction_time'):
                                    ct = await adapter._get_earliest_transaction_time(ca)
                                    if ct:
                                        token_creation_time = ct
                        except Exception:
                            pass

                    if "PVP金狗告警" in monitor_strategies:
                        result = await self.strategy_engine.builtin.pvp_gold_dog(
                            klines=klines_30s,
                            max_open_minutes=3.0,
                            token_name=token_name,
                            token_creation_time=token_creation_time,
                        )
                        if result:
                            should_alert, _ = self.alert_tracker.should_alert(ca)
                            if should_alert:
                                self.alert_tracker.record_alert(ca, result.strategy_name, result.signal_strength)
                                return result

                    if "PVP慢起盘告警" in monitor_strategies:
                        result = await self.strategy_engine.builtin.pvp_slow_start(
                            klines=klines_30s,
                            token_name=token_name,
                        )
                        if result:
                            should_alert, _ = self.alert_tracker.should_alert(ca)
                            if should_alert:
                                self.alert_tracker.record_alert(ca, result.strategy_name, result.signal_strength)
                                return result
            except Exception as e:
                logger.debug(f"开盘监测 PVP策略 {ca[:16]}...: {e}")

        return None

    def _select_adapter(self, token: str, mode: DataSourceMode):
        """
        选择合适的数据源适配器
        
        选择逻辑（K线数据使用GMGN浏览器模式）：
        1. K线模式：优先使用GMGN适配器（浏览器模式，绕过Cloudflare）
        2. 链上模式：如果是Solana地址，使用Helius（用于资金分析，暂时搁置）
        """
        if mode == DataSourceMode.KLINE:
            # K线数据：优先使用GMGN适配器（浏览器模式）
            gmgn_adapter = self.adapters.get("gmgn")
            if gmgn_adapter and HeliusAdapter._is_solana_address(token):
                logger.info(f"✅ K线数据使用GMGN适配器（浏览器模式）: {token}")
                return gmgn_adapter
            
            # 非Solana地址，GMGN不支持，返回None
            logger.warning(f"⚠️  非Solana地址，GMGN不支持: {token}")
            return None
        elif mode == DataSourceMode.ONCHAIN:
            # 链上模式：如果是Solana地址，使用Helius（用于资金分析，暂时搁置）
            helius_adapter = self.adapters.get("helius")
            if helius_adapter and HeliusAdapter._is_solana_address(token):
                logger.info(f"✅ 链上数据使用Helius适配器（用于资金分析）: {token}")
                return helius_adapter
            return None
        
        return None

