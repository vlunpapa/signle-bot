"""
Helius 数据源适配器
支持Solana链上数据获取，通过交易历史计算K线数据
"""
import asyncio
import os
from typing import Optional, List, Dict, Any, Union
from datetime import datetime, timedelta
import aiohttp
from loguru import logger

from src.core.datasource import (
    DataSourceAdapter,
    DataSourceMode,
    StandardKlineData,
    OnChainData
)
from src.core.rate_limiter import RateLimiter


# 全局Helius限流器实例
_helius_limiter: Optional[RateLimiter] = None


def get_helius_limiter() -> RateLimiter:
    """
    获取Helius API限流器（单例模式）
    
    注意：Helius免费计划限制：
    - RPC API: 10 req/s
    - DAS API: 2 req/s
    - 增强API: 2 req/s
    
    当前限流器设置为RPC限制（10 req/s），因为getAsset使用RPC端点
    
    Returns:
        RateLimiter: 限流器实例（每秒10次，RPC限制）
    """
    global _helius_limiter
    if _helius_limiter is None:
        # Helius免费计划RPC限制：每秒10次请求
        # 注意：DAS API和增强API限制为2 req/s，但getAsset使用RPC端点
        _helius_limiter = RateLimiter(max_calls=10, time_window=1.0)
        logger.info("初始化Helius API限流器：每秒10次请求（RPC限制）")
    return _helius_limiter


class HeliusAdapter(DataSourceAdapter):
    """Helius API 适配器（Solana链上数据）"""
    
    BASE_URL = "https://api.helius.xyz/v0"
    RPC_URL = "https://api.helius.xyz/v0/rpc"
    
    def __init__(self, api_key: Optional[str] = None):
        """
        初始化
        
        Args:
            api_key: Helius API密钥（优先使用传入的，否则从环境变量HELIUS_API_KEY读取）
        """
        # 优先使用传入的API密钥
        if api_key:
            self.api_key = api_key.strip() if isinstance(api_key, str) else None
        else:
            # 从环境变量读取
            env_key = os.getenv("HELIUS_API_KEY")
            self.api_key = env_key.strip() if env_key else None
        
        # 验证API密钥
        if not self.api_key:
            logger.error("❌ Helius API密钥未配置！请设置HELIUS_API_KEY环境变量或传入api_key参数")
            raise ValueError("Helius API密钥未配置，适配器无法正常工作")
        elif len(self.api_key) < 10:
            logger.warning(f"⚠️  Helius API密钥长度异常（{len(self.api_key)}字符），可能配置错误")
        else:
            logger.info(f"✅ Helius适配器初始化成功，API密钥: {self.api_key[:8]}...{self.api_key[-4:]}")
        
        self.session: Optional[aiohttp.ClientSession] = None
    
    async def _get_session(self) -> aiohttp.ClientSession:
        """获取或创建HTTP会话"""
        if self.session is None or self.session.closed:
            # 创建SSL上下文，允许不验证证书（用于代理环境）
            import ssl
            ssl_context = ssl.create_default_context()
            ssl_context.check_hostname = False
            ssl_context.verify_mode = ssl.CERT_NONE
            
            connector = aiohttp.TCPConnector(ssl=ssl_context)
            self.session = aiohttp.ClientSession(
                trust_env=True,
                connector=connector
            )
        return self.session
    
    @staticmethod
    def _is_solana_address(address: str) -> bool:
        """
        检查是否为Solana地址格式
        
        Solana地址特征：
        - 长度：32-44字符
        - 字符集：Base58编码（1-9A-HJ-NP-Za-km-z）
        """
        if not address or len(address) < 32 or len(address) > 44:
            return False
        # 简单检查：Base58字符集
        base58_chars = set("123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz")
        return all(c in base58_chars for c in address)
    
    async def get_data(
        self,
        token: str,
        mode: DataSourceMode,
        intervals: Optional[list[str]] = None,
        limit: Optional[int] = None,
        gmgn_style: bool = False
    ) -> Union[list[StandardKlineData], OnChainData]:
        """
        从Helius获取数据
        
        Args:
            token: Solana代币合约地址（mint address）
            mode: 数据源模式（支持KLINE和ONCHAIN）
            intervals: K线周期列表，默认 ["1m", "5m", "15m"]
            limit: 返回的K线数量（仅KLINE模式有效，默认1根）
            gmgn_style: 是否使用GMGN风格（包含所有链上操作，而不仅仅是balance变化的交易）
            
        Returns:
            K线模式: list[StandardKlineData]
            链上模式: OnChainData
        """
        # 双重验证API密钥（防止初始化后API密钥被意外清空）
        if not self.api_key:
            logger.error("❌ Helius API密钥未配置，无法获取数据")
            logger.error("   请确保：")
            logger.error("   1. 在main.py中正确传递api_key参数给HeliusAdapter")
            logger.error("   2. 或设置HELIUS_API_KEY环境变量")
            logger.error(f"   当前适配器状态: api_key={self.api_key}, token={token}")
            return [] if mode == DataSourceMode.KLINE else None
        
        # 验证API密钥格式（基本检查）
        if len(self.api_key) < 10:
            logger.error(f"❌ Helius API密钥格式异常（长度{len(self.api_key)}），无法获取数据")
            return [] if mode == DataSourceMode.KLINE else None
        
        # 检查是否为Solana地址
        if not self._is_solana_address(token):
            logger.warning(f"不是有效的Solana地址: {token}")
            return [] if mode == DataSourceMode.KLINE else None
        
        if intervals is None:
            intervals = ["1m", "5m", "15m"]
        
        if mode == DataSourceMode.KLINE:
            if gmgn_style:
                return await self._get_kline_data_gmgn_style(token, intervals, limit=limit)
            else:
                return await self._get_kline_data(token, intervals, limit=limit)
        elif mode == DataSourceMode.ONCHAIN:
            return await self._get_onchain_data(token)
        else:
            raise ValueError(f"不支持的模式: {mode}")
    
    async def _get_kline_data(
        self,
        token: str,
        intervals: List[str],
        limit: Optional[int] = None
    ) -> List[StandardKlineData]:
        """
        获取K线数据（通过交易历史计算）
        
        优化：支持返回多根1m K线（用于外源性爆发二段告警策略）
        
        Args:
            token: Solana代币合约地址
            intervals: K线周期列表（现在只支持1m）
            limit: 返回的K线数量（默认1根，如果指定limit=10则返回过去10分钟的10根K线）
            
        Returns:
            List[StandardKlineData]: K线数据列表（只包含1m）
        """
        # 支持 1m 和 30s 周期
        if "1m" not in intervals and "30s" not in intervals:
            logger.warning(f"Helius只支持1m/30s K线，忽略其他周期: {intervals}")
            return []
        
        # 如果没有指定limit，默认返回1根K线（保持向后兼容）
        if limit is None:
            limit = 1
        
        interval = "30s" if "30s" in intervals else "1m"
        logger.info(f"Helius获取K线数据: {token}, 周期={interval}, limit={limit}")
        
        # 获取API限流器并等待可用令牌
        limiter = get_helius_limiter()
        wait_time = await limiter.acquire()
        if wait_time > 0:
            logger.debug(f"Helius API限流：等待 {wait_time:.2f}秒后继续")
        
        try:
            # 为整个数据获取流程添加总超时保护（60秒）
            # 避免某个步骤hang住导致整个流程卡死
            async def _fetch_data():
                # 步骤1：获取代币元数据
                token_metadata = await self._get_token_metadata(token)
                if not token_metadata:
                    logger.warning(f"无法获取代币元数据: {token}")
                    return None, None, []
                
                symbol = token_metadata.get("symbol", "UNKNOWN")
                
                # 步骤2：获取当前价格（通过RPC查询）
                current_price = await self._get_current_price(token)
                if current_price is None or current_price == 0:
                    logger.warning(f"无法获取代币价格: {token}")
                    return None, None, []
                
                # 步骤3：获取交易历史（用于计算K线）
                # 30s: limit根 = limit*0.5分钟；1m: limit根 = limit分钟
                if "30s" in intervals:
                    minutes = max(5, (limit * 30) // 60 + 1)  # 至少5分钟
                else:
                    minutes = limit if limit > 1 else 10
                transactions = await self._get_recent_transactions(token, minutes=minutes)
                
                return symbol, current_price, transactions
            
            # 执行数据获取，总超时60秒
            try:
                symbol, current_price, transactions = await asyncio.wait_for(
                    _fetch_data(),
                    timeout=60.0
                )
            except asyncio.TimeoutError:
                logger.error(f"Helius获取K线数据总超时（60秒）: {token}")
                return []
            
            if symbol is None or current_price is None:
                return []
            
            if not transactions:
                logger.warning(f"未获取到交易历史数据，将使用当前价格作为占位: {token}")
                # 即使没有交易历史，也返回基于当前价格的K线数据
            
            # 步骤4：计算多根K线数据
            if limit > 1:
                logger.info(
                    f"准备计算{limit}根K线: token={token}, interval={interval}, "
                    f"交易数={len(transactions)}, 当前价格={current_price}"
                )
                klines = self._calculate_multiple_klines(
                    token=token,
                    symbol=symbol,
                    interval=interval,
                    transactions=transactions,
                    current_price=current_price,
                    limit=limit
                )
                if klines:
                    logger.info(f"✅ Helius成功获取{len(klines)}根{interval} K线数据: {token}")
                    return klines
                else:
                    logger.warning(f"❌ Helius计算K线数据失败（返回空列表）: {token}, limit={limit}")
                    return []
            else:
                # 只返回1根K线（保持向后兼容）
                kline = self._calculate_kline(
                    token=token,
                    symbol=symbol,
                    interval="1m",
                    transactions=transactions,
                    current_price=current_price
                )
                if kline:
                    logger.info(f"Helius成功获取1m K线数据: {token}")
                    return [kline]
                else:
                    logger.warning(f"Helius计算K线数据失败: {token}")
                    return []
            
        except Exception as e:
            logger.error(f"Helius获取K线数据失败: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return []
    
    async def _get_kline_data_gmgn_style(
        self,
        token: str,
        intervals: List[str],
        limit: Optional[int] = None
    ) -> List[StandardKlineData]:
        """
        获取K线数据（GMGN风格，包含所有链上操作）
        
        与 _get_kline_data 的区别：
        1. 使用 _parse_rpc_transaction_gmgn_style 解析交易（保留volume=0的交易）
        2. 计算K线时包含所有交易，用于监测和比对策略是否命中
        
        Args:
            token: Solana代币合约地址
            intervals: K线周期列表（现在只支持1m）
            limit: 返回的K线数量（默认1根，如果指定limit=10则返回过去10分钟的10根K线）
            
        Returns:
            List[StandardKlineData]: K线数据列表（只包含1m）
        """
        # 支持 1m 和 30s 周期
        if "1m" not in intervals and "30s" not in intervals:
            logger.warning(f"Helius只支持1m/30s K线，忽略其他周期: {intervals}")
            return []
        
        # 如果没有指定limit，默认返回1根K线（保持向后兼容）
        if limit is None:
            limit = 1
        
        logger.info(f"Helius获取K线数据（GMGN风格）: {token}, 只返回1m周期, limit={limit}")
        
        # 获取API限流器并等待可用令牌
        limiter = get_helius_limiter()
        wait_time = await limiter.acquire()
        if wait_time > 0:
            logger.debug(f"Helius API限流：等待 {wait_time:.2f}秒后继续")
        
        try:
            # 为整个数据获取流程添加总超时保护（60秒）
            async def _fetch_data():
                # 步骤1：获取代币元数据
                token_metadata = await self._get_token_metadata(token)
                if not token_metadata:
                    logger.warning(f"无法获取代币元数据: {token}")
                    return None, None, []
                
                symbol = token_metadata.get("symbol", "UNKNOWN")
                
                # 步骤2：获取当前价格（通过RPC查询）
                current_price = await self._get_current_price(token)
                if current_price is None or current_price == 0:
                    logger.warning(f"无法获取代币价格: {token}")
                    return None, None, []
                
                # 步骤3：获取交易历史（使用GMGN风格的解析）
                minutes = limit if limit > 1 else 10
                transactions = await self._get_recent_transactions_gmgn_style(token, minutes=minutes)
                
                return symbol, current_price, transactions
            
            # 执行数据获取，总超时60秒
            try:
                symbol, current_price, transactions = await asyncio.wait_for(
                    _fetch_data(),
                    timeout=60.0
                )
            except asyncio.TimeoutError:
                logger.error(f"Helius获取K线数据总超时（60秒，GMGN风格）: {token}")
                return []
            
            if symbol is None or current_price is None:
                return []
            
            if not transactions:
                logger.warning(f"未获取到交易历史数据（GMGN风格），将使用当前价格作为占位: {token}")
            
            # 步骤4：计算多根1m K线数据
            if limit > 1:
                logger.info(
                    f"准备计算{limit}根K线（GMGN风格）: token={token}, "
                    f"交易数={len(transactions)}, 当前价格={current_price}"
                )
                klines = self._calculate_multiple_klines_gmgn_style(
                    token=token,
                    symbol=symbol,
                    interval="1m",
                    transactions=transactions,
                    current_price=current_price,
                    limit=limit
                )
                if klines:
                    logger.info(f"✅ Helius成功获取{len(klines)}根1m K线数据（GMGN风格）: {token}")
                    return klines
                else:
                    logger.warning(f"❌ Helius计算K线数据失败（GMGN风格，返回空列表）: {token}, limit={limit}")
                    return []
            else:
                # 只返回1根K线（保持向后兼容）
                kline = self._calculate_kline_gmgn_style(
                    token=token,
                    symbol=symbol,
                    interval="1m",
                    transactions=transactions,
                    current_price=current_price
                )
                if kline:
                    logger.info(f"Helius成功获取1m K线数据（GMGN风格）: {token}")
                    return [kline]
                else:
                    logger.warning(f"Helius计算K线数据失败（GMGN风格）: {token}")
                    return []
            
        except Exception as e:
            logger.error(f"Helius获取K线数据失败（GMGN风格）: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return []
    
    async def _get_onchain_data(self, token: str) -> Optional[OnChainData]:
        """
        获取链上数据
        
        注意：这是一个简化实现，实际需要：
        1. 获取交易历史
        2. 分析买卖方向
        3. 计算真实买卖量
        4. 识别大户地址
        """
        logger.info(f"Helius获取链上数据: {token}")
        
        # 获取API限流器
        limiter = get_helius_limiter()
        await limiter.acquire()
        
        try:
            # 获取最近24小时的交易数据
            transactions = await self._get_recent_transactions(token, minutes=24 * 60)
            
            # 分析交易数据
            buy_volume = 0.0
            sell_volume = 0.0
            total_volume = 0.0
            whale_addresses = []
            
            # 简化实现：假设所有交易都是买入（实际需要分析交易方向）
            for tx in transactions:
                volume = tx.get("volume", 0)
                total_volume += volume
                # 这里需要根据实际交易数据判断买卖方向
                # 暂时假设为买入
                buy_volume += volume
            
            # 获取当前价格
            current_price = await self._get_current_price(token)
            
            return OnChainData(
                token_address=token,
                timestamp=datetime.now(),
                buy_volume=buy_volume,
                sell_volume=sell_volume,
                total_volume=total_volume,
                price=current_price or 0.0,
                whale_addresses=whale_addresses,
                wash_trading_flag=False
            )
            
        except Exception as e:
            logger.error(f"Helius获取链上数据失败: {e}")
            return None
    
    async def _get_token_metadata(self, token: str) -> Optional[Dict[str, Any]]:
        """
        获取代币元数据（使用getAsset方法，同时获取元数据和价格）
        
        Args:
            token: Solana代币合约地址（mint address）
            
        Returns:
            dict: 代币元数据，包含symbol、name、price_info等信息
        """
        if not self.api_key:
            return None
        
        session = await self._get_session()
        # 使用mainnet RPC端点
        url = f"https://mainnet.helius-rpc.com/?api-key={self.api_key}"
        
        proxy_url = os.getenv("HELIUS_PROXY_URL") or os.getenv("TG_PROXY_URL")
        
        try:
            payload = {
                "jsonrpc": "2.0",
                "id": "1",
                "method": "getAsset",
                "params": {
                    "id": token,
                    "displayOptions": {
                        "showFungible": True
                    }
                }
            }
            
            async with session.post(
                url,
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=aiohttp.ClientTimeout(total=8),
                proxy=proxy_url if proxy_url else None,
            ) as response:
                if response.status != 200:
                    logger.warning(f"Helius代币元数据API错误: {response.status}")
                    return None
                
                data = await response.json()
                
                # 检查是否有错误
                if "error" in data:
                    logger.warning(f"Helius代币元数据查询错误: {data.get('error', {}).get('message', 'Unknown error')}")
                    return None
                
                result = data.get("result", {})
                if not result:
                    return None
                
                # 提取元数据信息
                token_info = result.get("token_info", {})
                content = result.get("content", {})
                metadata = content.get("metadata", {})
                
                # 构建元数据字典
                metadata_dict = {
                    "symbol": token_info.get("symbol") or metadata.get("symbol"),
                    "name": token_info.get("name") or metadata.get("name"),
                    "decimals": token_info.get("decimals"),
                    "supply": token_info.get("supply"),
                    "price_info": token_info.get("price_info"),
                }
                
                logger.debug(f"Helius获取代币元数据成功: {token}, symbol={metadata_dict.get('symbol')}")
                return metadata_dict
                
        except Exception as e:
            logger.error(f"获取代币元数据失败: {e}")
            return None
    
    async def _get_current_price(self, token: str) -> Optional[float]:
        """
        获取当前价格（通过Helius RPC getAsset方法）
        
        Args:
            token: Solana代币合约地址（mint address）
            
        Returns:
            float: 代币价格（USD），如果获取失败返回None
        """
        if not self.api_key:
            logger.warning("Helius API密钥未配置，无法获取价格")
            return None
        
        session = await self._get_session()
        # 使用mainnet RPC端点
        url = f"https://mainnet.helius-rpc.com/?api-key={self.api_key}"
        
        proxy_url = os.getenv("HELIUS_PROXY_URL") or os.getenv("TG_PROXY_URL")
        
        try:
            payload = {
                "jsonrpc": "2.0",
                "id": "1",
                "method": "getAsset",
                "params": {
                    "id": token,
                    "displayOptions": {
                        "showFungible": True
                    }
                }
            }
            
            async with session.post(
                url,
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=aiohttp.ClientTimeout(total=8),
                proxy=proxy_url if proxy_url else None,
            ) as response:
                if response.status != 200:
                    logger.warning(f"Helius价格查询API错误: {response.status}")
                    return None
                
                data = await response.json()
                
                # 检查是否有错误
                if "error" in data:
                    logger.warning(f"Helius价格查询错误: {data.get('error', {}).get('message', 'Unknown error')}")
                    return None
                
                # 解析价格信息
                result = data.get("result", {})
                token_info = result.get("token_info", {})
                price_info = token_info.get("price_info", {})
                
                if not price_info:
                    logger.debug(f"Helius未返回价格信息: {token}")
                    return None
                
                price_per_token = price_info.get("price_per_token")
                currency = price_info.get("currency", "USDC")
                
                if price_per_token is None:
                    logger.debug(f"Helius价格信息为空: {token}")
                    return None
                
                price = float(price_per_token)
                logger.debug(f"Helius获取价格成功: {token}, 价格={price} {currency}")
                
                # 如果价格单位不是USD，可能需要转换（当前假设USDC≈USD）
                # 实际项目中可能需要根据currency进行转换
                return price
                
        except asyncio.TimeoutError:
            logger.error(f"Helius价格查询超时: {token}")
            return None
        except Exception as e:
            logger.error(f"Helius获取价格失败: {token}, error={e}")
            return None
    
    async def _get_recent_transactions(
        self,
        token: str,
        minutes: int = 10
    ) -> List[Dict[str, Any]]:
        """
        获取最近的交易历史
        
        优先级：
        1. getTransactionsForAddress (RPC) - 性能最好，一次请求
        2. Enhanced Transactions API - REST方式，已解析数据
        3. RPC两步方式 - 备用方案
        
        Args:
            token: Solana代币合约地址（mint address）
            minutes: 获取最近多少分钟的交易历史（默认10分钟）
            
        Returns:
            List[Dict]: 交易历史列表，每个交易包含price和volume字段
        """
        if not self.api_key:
            logger.warning("Helius API密钥未配置，无法获取交易历史")
            return []
        
        # 优先使用 getTransactionsForAddress
        try:
            result = await self._get_transactions_via_getTransactionsForAddress(token, minutes)
            if result:
                logger.info(f"✅ getTransactionsForAddress成功: token={token}, 交易数={len(result)}")
                return result
            else:
                logger.debug(f"getTransactionsForAddress返回空，fallback到Enhanced Transactions API")
        except Exception as e:
            logger.debug(f"getTransactionsForAddress失败: {e}，fallback到Enhanced Transactions API")
        
        # Fallback到Enhanced Transactions API
        session = await self._get_session()
        # 使用Enhanced Transactions API端点（GET方式）
        # 正确端点：/v0/addresses/{address}/transactions
        url = f"{self.BASE_URL}/addresses/{token}/transactions"
        
        proxy_url = os.getenv("HELIUS_PROXY_URL") or os.getenv("TG_PROXY_URL")
        
        try:
            # 计算时间范围（Unix时间戳，秒）
            end_time = datetime.now()
            start_time = end_time - timedelta(minutes=minutes)
            
            # Enhanced Transactions API使用GET方式，api-key作为查询参数
            params = {
                "api-key": self.api_key,
                "limit": 1000,  # 最大1000条
            }
            
            # 注意：Helius Enhanced Transactions API可能不支持直接的时间过滤
            # 我们会在获取后手动过滤时间范围
            
            async with session.get(
                url,
                params=params,
                timeout=aiohttp.ClientTimeout(total=10),  # 缩短超时时间，快速失败
                proxy=proxy_url if proxy_url else None,
            ) as response:
                if response.status == 400:
                    # 400错误，可能是参数问题，fallback到RPC
                    logger.debug(f"Enhanced Transactions返回400，fallback到RPC方式")
                    return await self._get_transactions_via_rpc(token, minutes)
                
                if response.status != 200:
                    error_text = await response.text()
                    logger.warning(
                        f"Helius交易历史API错误: {response.status}, "
                        f"响应: {error_text[:200]}, token={token}"
                    )
                    # 如果Enhanced失败，fallback到RPC（但记录警告）
                    logger.warning(f"Enhanced Transactions失败，fallback到RPC方式: {token}")
                    return await self._get_transactions_via_rpc(token, minutes)
                
                data = await response.json()
                
                # 解析交易数据
                transactions = data if isinstance(data, list) else data.get("transactions", [])
                
                # 过滤时间范围（API可能返回超出时间范围的交易）
                filtered_transactions = []
                for tx in transactions:
                    tx_time = self._parse_transaction_time_from_enhanced(tx)
                    if tx_time and start_time <= tx_time <= end_time:
                        parsed_tx = self._parse_transaction(tx, token)
                        if parsed_tx:
                            filtered_transactions.append(parsed_tx)
                
                logger.info(
                    f"Helius Enhanced Transactions成功: token={token}, "
                    f"原始交易数={len(transactions)}, "
                    f"过滤后={len(filtered_transactions)}, "
                    f"时间窗口={minutes}分钟"
                )
                return filtered_transactions
                
        except asyncio.TimeoutError:
            logger.error(f"Helius交易历史查询超时: {token}")
            # 超时也fallback到RPC
            return await self._get_transactions_via_rpc(token, minutes)
        except Exception as e:
            logger.error(f"获取交易历史失败: {e}, token={token}")
            import traceback
            logger.debug(traceback.format_exc())
            # 异常时fallback到RPC
            return await self._get_transactions_via_rpc(token, minutes)
    
    async def _get_recent_transactions_get(
        self,
        token: str,
        minutes: int = 10
    ) -> List[Dict[str, Any]]:
        """
        使用GET方式获取交易历史（兼容旧版本API）
        
        Args:
            token: Solana代币合约地址
            minutes: 获取最近多少分钟的交易历史
            
        Returns:
            List[Dict]: 交易历史列表
        """
        if not self.api_key:
            return []
        
        session = await self._get_session()
        url = f"{self.BASE_URL}/addresses/{token}/transactions"
        
        proxy_url = os.getenv("HELIUS_PROXY_URL") or os.getenv("TG_PROXY_URL")
        
        try:
            params = {
                "api-key": self.api_key,
                "limit": 1000,
            }
            
            async with session.get(
                url,
                params=params,
                timeout=aiohttp.ClientTimeout(total=10),
                proxy=proxy_url if proxy_url else None,
            ) as response:
                if response.status != 200:
                    logger.debug(f"Enhanced Transactions GET返回{response.status}，fallback到RPC")
                    return await self._get_transactions_via_rpc(token, minutes)
                
                data = await response.json()
                transactions = data if isinstance(data, list) else data.get("transactions", [])
                
                # 过滤时间范围
                end_time = datetime.now()
                start_time = end_time - timedelta(minutes=minutes)
                filtered_transactions = []
                
                for tx in transactions:
                    tx_time = self._parse_transaction_time_from_enhanced(tx)
                    if tx_time and start_time <= tx_time <= end_time:
                        parsed_tx = self._parse_transaction(tx, token)
                        if parsed_tx:
                            filtered_transactions.append(parsed_tx)
                
                logger.info(
                    f"Helius Enhanced Transactions GET成功: token={token}, "
                    f"交易数={len(filtered_transactions)}"
                )
                return filtered_transactions
                
        except Exception as e:
            logger.debug(f"Enhanced Transactions GET失败: {e}，fallback到RPC")
            return await self._get_transactions_via_rpc(token, minutes)
    
    def _parse_transaction_time_from_enhanced(self, tx: Dict[str, Any]) -> Optional[datetime]:
        """
        从Enhanced Transactions API返回的交易数据中解析时间
        
        Args:
            tx: Enhanced Transactions API返回的交易数据
            
        Returns:
            datetime: 交易时间，如果解析失败返回None
        """
        try:
            # 尝试多种可能的时间字段
            timestamp = tx.get("timestamp") or tx.get("blockTime") or tx.get("time")
            
            if timestamp:
                if isinstance(timestamp, (int, float)):
                    # 判断是秒还是毫秒
                    if timestamp > 1e10:
                        timestamp = timestamp / 1000
                    return datetime.fromtimestamp(timestamp)
                elif isinstance(timestamp, str):
                    # ISO格式字符串
                    try:
                        return datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                    except:
                        pass
            
            return None
        except Exception:
            return None
    
    async def _get_transactions_via_getTransactionsForAddress(
        self,
        token: str,
        minutes: int = 10
    ) -> List[Dict[str, Any]]:
        """
        使用 getTransactionsForAddress RPC方法获取交易历史（主要方式）
        
        这是Helius提供的高性能RPC方法，一次请求即可获取完整交易数据
        
        Args:
            token: Solana代币合约地址（mint address）
            minutes: 获取最近多少分钟的交易历史（默认10分钟）
            
        Returns:
            List[Dict]: 交易历史列表，每个交易包含price和volume字段
        """
        if not self.api_key:
            return []
        
        session = await self._get_session()
        rpc_url = f"https://mainnet.helius-rpc.com/?api-key={self.api_key}"
        
        proxy_url = os.getenv("HELIUS_PROXY_URL") or os.getenv("TG_PROXY_URL")
        
        try:
            # 计算时间范围（Unix时间戳，秒）
            end_time = datetime.now()
            start_time = end_time - timedelta(minutes=minutes)
            start_timestamp = int(start_time.timestamp())
            end_timestamp = int(end_time.timestamp())
            
            # 构建 getTransactionsForAddress 请求
            # 注意：当transactionDetails为"full"时，limit最大为100
            # 如果需要更多交易，需要使用分页（paginationToken）
            all_transactions = []
            pagination_token = None
            max_iterations = 20  # 最多20次请求，获取2000笔交易
            
            logger.debug(
                f"使用getTransactionsForAddress获取交易: token={token}, "
                f"时间范围={start_time.strftime('%H:%M:%S')} - {end_time.strftime('%H:%M:%S')}"
            )
            
            timeout = aiohttp.ClientTimeout(total=30)  # 每次请求30秒超时
            
            for iteration in range(max_iterations):
                # 构建请求参数
                # 先尝试最简单的格式，只包含必需的参数
                params = {
                    "limit": 100,  # full模式最多100
                    "transactionDetails": "full"
                }
                
                # 尝试添加时间过滤（如果API支持）
                # 注意：某些版本的API可能不支持filter参数
                try:
                    params["filter"] = {
                        "blockTime": {
                            "start": start_timestamp,
                            "end": end_timestamp
                        }
                    }
                    params["order"] = "descending"
                except:
                    pass
                
                # 如果有分页token，添加它
                if pagination_token:
                    params["paginationToken"] = pagination_token
                    logger.debug(f"第{iteration+1}次请求：使用paginationToken={pagination_token[:20]}..." if len(str(pagination_token)) > 20 else f"第{iteration+1}次请求：使用paginationToken={pagination_token}")
                else:
                    logger.debug(f"第{iteration+1}次请求：没有paginationToken，这是首次请求")
                
                # 尝试不同的参数格式
                # 格式1: [address, options]
                payload = {
                    "jsonrpc": "2.0",
                    "id": str(iteration + 1),
                    "method": "getTransactionsForAddress",
                    "params": [token, params]
                }
                
                # 发送请求
                async with session.post(
                    rpc_url,
                    json=payload,
                    headers={"Content-Type": "application/json"},
                    timeout=timeout,
                    proxy=proxy_url if proxy_url else None,
                ) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        logger.warning(
                            f"getTransactionsForAddress返回{response.status}: {error_text[:200]}"
                        )
                        if iteration == 0:
                            # 第一次请求失败，抛出异常让fallback处理
                            raise Exception(f"HTTP {response.status}")
                        else:
                            # 后续请求失败，使用已获取的数据
                            break
                    
                    data = await response.json()
                    
                    # 检查RPC错误
                    if "error" in data:
                        error_msg = data.get("error", {}).get("message", "Unknown error")
                        error_code = data.get("error", {}).get("code", "Unknown")
                        
                        # 如果是参数错误，尝试简化参数（移除filter和order）
                        if "Invalid params" in error_msg and iteration == 0:
                            logger.debug(f"参数格式错误，尝试简化参数: {error_msg}")
                            # 移除filter和order，只保留基本参数
                            params_simple = {
                                "limit": 100,
                                "transactionDetails": "full"
                            }
                            if pagination_token:
                                params_simple["paginationToken"] = pagination_token
                            
                            # 重新发送简化参数的请求
                            payload_simple = {
                                "jsonrpc": "2.0",
                                "id": "1",
                                "method": "getTransactionsForAddress",
                                "params": [token, params_simple]
                            }
                            
                            async with session.post(
                                rpc_url,
                                json=payload_simple,
                                headers={"Content-Type": "application/json"},
                                timeout=timeout,
                                proxy=proxy_url if proxy_url else None,
                            ) as response2:
                                if response2.status == 200:
                                    data = await response2.json()
                                    if "error" not in data:
                                        # 简化参数成功，继续处理
                                        # 检查返回的数据
                                        result2 = data.get("result", {})
                                        if isinstance(result2, dict):
                                            tx_count = len(result2.get("transactions", []))
                                            logger.info(f"简化参数后返回: {tx_count}笔交易")
                                        elif isinstance(result2, list):
                                            logger.info(f"简化参数后返回: {len(result2)}笔交易（列表格式）")
                                    else:
                                        # 仍然失败，抛出异常
                                        if iteration == 0:
                                            raise Exception(f"Method not available: {data.get('error', {}).get('message', 'Unknown')}")
                                        else:
                                            break
                                else:
                                    if iteration == 0:
                                        raise Exception(f"HTTP {response2.status}")
                                    else:
                                        break
                        
                        # 如果是方法不存在或权限问题，记录但不抛出异常（让fallback处理）
                        elif error_code in [-32601, -32602, -32000]:  # Method not found, Invalid params, Server error
                            if iteration == 0:
                                logger.debug(
                                    f"getTransactionsForAddress不可用: code={error_code}, message={error_msg}"
                                )
                                raise Exception(f"Method not available: {error_msg}")
                            else:
                                break
                        else:
                            if iteration == 0:
                                logger.warning(f"getTransactionsForAddress RPC错误: {error_msg}")
                                raise Exception(f"RPC error: {error_msg}")
                            else:
                                break
                    
                    # 解析返回的交易数据
                    result = data.get("result", {})
                    
                    # getTransactionsForAddress返回格式：{transactions: [...], paginationToken: "..."}
                    # 或者可能是直接的交易列表
                    if isinstance(result, list):
                        transactions = result
                        pagination_token = None
                        logger.info(f"getTransactionsForAddress返回列表格式: {len(transactions)}笔")
                    else:
                        # getTransactionsForAddress返回格式可能是 {data: [...], paginationToken: "..."}
                        # 或者 {transactions: [...], paginationToken: "..."}
                        transactions = result.get("data", []) or result.get("transactions", [])
                        pagination_token = result.get("paginationToken")
                        logger.info(
                            f"getTransactionsForAddress第{iteration+1}次请求返回字典格式: "
                            f"data={len(result.get('data', []))}, "
                            f"transactions={len(result.get('transactions', []))}, "
                            f"实际使用={len(transactions)}, "
                            f"paginationToken={'有' if pagination_token else '无'}"
                        )
                        if pagination_token:
                            logger.debug(f"第{iteration+1}次请求返回的paginationToken: {pagination_token[:30]}..." if len(str(pagination_token)) > 30 else f"第{iteration+1}次请求返回的paginationToken: {pagination_token}")
                        else:
                            logger.debug(f"第{iteration+1}次请求返回的paginationToken为空，result keys: {list(result.keys())}")
                    
                    # 调试：记录返回的数据格式
                    if iteration == 0:
                        logger.debug(
                            f"getTransactionsForAddress返回格式: "
                            f"result类型={type(result)}, "
                            f"交易数={len(transactions) if transactions else 0}"
                        )
                        if transactions and len(transactions) > 0:
                            first_tx = transactions[0]
                            if isinstance(first_tx, dict):
                                logger.debug(f"第一笔交易keys: {list(first_tx.keys())[:10]}")
                                # 检查是否有blockTime
                                if "blockTime" in first_tx:
                                    logger.debug(f"blockTime值: {first_tx['blockTime']}")
                                elif "transaction" in first_tx and isinstance(first_tx["transaction"], dict):
                                    logger.debug(f"transaction内keys: {list(first_tx['transaction'].keys())[:10]}")
                    
                    if transactions:
                        # 在客户端进行时间过滤，减少不必要的数据处理
                        filtered_txs = []
                        oldest_tx_time = None
                        newest_tx_time = None

                        for tx in transactions:
                            tx_time = None
                            # 从交易中提取时间
                            if isinstance(tx, dict):
                                block_time = tx.get("blockTime")
                                if block_time and isinstance(block_time, (int, float)):
                                    tx_time = datetime.fromtimestamp(block_time)

                            # 如果时间在范围内，添加到列表
                            if tx_time:
                                if start_time <= tx_time <= end_time:
                                    filtered_txs.append(tx)
                                    # 只统计过滤后的交易时间范围（用于日志观察，不再作为停止条件）
                                    if oldest_tx_time is None or tx_time < oldest_tx_time:
                                        oldest_tx_time = tx_time
                                    if newest_tx_time is None or tx_time > newest_tx_time:
                                        newest_tx_time = tx_time
                            else:
                                # 没有时间信息，也添加（让后续解析处理）
                                filtered_txs.append(tx)

                        if filtered_txs:
                            all_transactions.extend(filtered_txs)
                            oldest_str = oldest_tx_time.strftime('%H:%M:%S') if oldest_tx_time else 'N/A'
                            newest_str = newest_tx_time.strftime('%H:%M:%S') if newest_tx_time else 'N/A'
                            logger.debug(
                                f"getTransactionsForAddress第{iteration+1}次请求: "
                                f"获取{len(transactions)}笔交易, "
                                f"时间过滤后{len(filtered_txs)}笔, "
                                f"累计{len(all_transactions)}笔, "
                                f"过滤后时间范围={oldest_str} - {newest_str}"
                            )

                        # 重要说明：
                        # 为了满足“只考虑时间范围，时间范围内所有交易都要返回”的需求，
                        # 这里不再根据时间范围主动停止分页，而是完全依赖paginationToken和总条数上限。
                        # 这样可以避免由于时间判断误差导致的提前停止，确保10分钟内所有交易都会被获取。

                    # 分页停止条件（只依赖服务器提供的paginationToken和总数上限）：
                    # 1. 没有paginationToken（没有更多数据）
                    if not pagination_token:
                        logger.debug(
                            f"第{iteration+1}次请求后没有paginationToken，停止分页。"
                            f"累计交易数={len(all_transactions)}"
                        )
                        break

                    # 2. 达到安全上限（2000条），避免无限请求
                    if len(all_transactions) >= 2000:
                        logger.debug(
                            f"累计交易数达到上限({len(all_transactions)}笔)，停止分页。"
                            f"paginationToken={'有' if pagination_token else '无'}"
                        )
                        break
                    
                    # 记录继续分页的信息
                    logger.debug(
                        f"第{iteration+1}次请求完成，paginationToken={'有' if pagination_token else '无'}，"
                        f"累计交易数={len(all_transactions)}，继续分页..."
                    )
            
            if not all_transactions:
                logger.debug(f"getTransactionsForAddress未返回交易: token={token}")
                return []
            
            # 解析所有交易数据
            parsed_transactions = []
            parse_failures = 0
            
            # 调试：检查第一笔交易的格式
            if all_transactions and len(all_transactions) > 0:
                first_tx = all_transactions[0]
                logger.debug(
                    f"getTransactionsForAddress第一笔交易格式检查: "
                    f"类型={type(first_tx)}, "
                    f"是否有meta={'meta' in first_tx if isinstance(first_tx, dict) else 'N/A'}, "
                    f"是否有blockTime={'blockTime' in first_tx if isinstance(first_tx, dict) else 'N/A'}"
                )
            
            for tx in all_transactions:
                # getTransactionsForAddress返回的格式应该与getTransaction类似
                # 但可能需要适配 - 检查是否有transaction包装
                tx_to_parse = tx
                if isinstance(tx, dict) and "transaction" in tx:
                    # 可能格式是 {transaction: {...}, meta: {...}, blockTime: ...}
                    # 需要重新组织为getTransaction的格式
                    tx_to_parse = {
                        "transaction": tx.get("transaction", {}),
                        "meta": tx.get("meta", {}),
                        "blockTime": tx.get("blockTime")
                    }
                
                parsed_tx = self._parse_rpc_transaction(tx_to_parse, token)
                if parsed_tx:
                    # 再次检查时间范围（因为解析时可能获取到时间信息）
                    tx_time = self._parse_transaction_time(parsed_tx)
                    if tx_time:
                        if start_time <= tx_time <= end_time:
                            parsed_transactions.append(parsed_tx)
                        # 时间不在范围内，跳过
                    else:
                        # 如果没有时间信息，也添加（可能是占位数据）
                        parsed_transactions.append(parsed_tx)
                else:
                    parse_failures += 1
            
            if parse_failures > 0:
                logger.debug(
                    f"getTransactionsForAddress解析失败: {parse_failures}/{len(all_transactions)}笔交易无法解析"
                )
            
            logger.info(
                f"✅ getTransactionsForAddress成功: token={token}, "
                f"原始交易数={len(all_transactions)}, "
                f"解析后={len(parsed_transactions)}, "
                f"时间窗口={minutes}分钟, "
                f"请求次数={iteration+1}"
            )
            
            return parsed_transactions
                
        except asyncio.TimeoutError:
            logger.error(f"getTransactionsForAddress查询超时: {token}")
            raise
        except Exception as e:
            logger.debug(f"getTransactionsForAddress失败: {e}, token={token}")
            raise
    
    async def _get_recent_transactions_gmgn_style(
        self,
        token: str,
        minutes: int = 10
    ) -> List[Dict[str, Any]]:
        """
        获取最近的交易历史（GMGN风格，使用GMGN风格的解析）
        
        复用 _get_transactions_via_getTransactionsForAddress 的逻辑，
        但使用 _parse_rpc_transaction_gmgn_style 解析交易
        
        Args:
            token: Solana代币合约地址（mint address）
            minutes: 获取最近多少分钟的交易历史（默认10分钟）
            
        Returns:
            List[Dict]: 交易历史列表，每个交易包含price和volume字段（volume可能为0）
        """
        if not self.api_key:
            logger.warning("Helius API密钥未配置，无法获取交易历史")
            return []
        
        # 直接调用原有的获取方法，但使用GMGN风格的解析
        # 通过临时替换解析方法来实现
        try:
            result = await self._get_transactions_via_getTransactionsForAddress_gmgn_style(token, minutes)
            if result:
                logger.info(f"✅ getTransactionsForAddress成功（GMGN风格）: token={token}, 交易数={len(result)}")
                return result
            else:
                logger.debug(f"getTransactionsForAddress返回空（GMGN风格），fallback到Enhanced Transactions API")
        except Exception as e:
            logger.debug(f"getTransactionsForAddress失败（GMGN风格）: {e}，fallback到Enhanced Transactions API")
        
        # Fallback逻辑（如果需要的话，可以后续实现）
        return []
    
    async def _get_transactions_via_getTransactionsForAddress_gmgn_style(
        self,
        token: str,
        minutes: int = 10
    ) -> List[Dict[str, Any]]:
        """
        使用 getTransactionsForAddress RPC方法获取交易历史（GMGN风格）
        
        与 _get_transactions_via_getTransactionsForAddress 的区别：
        使用 _parse_rpc_transaction_gmgn_style 解析交易
        
        Args:
            token: Solana代币合约地址（mint address）
            minutes: 获取最近多少分钟的交易历史（默认10分钟）
            
        Returns:
            List[Dict]: 交易历史列表，每个交易包含price和volume字段（volume可能为0）
        """
        if not self.api_key:
            return []
        
        session = await self._get_session()
        rpc_url = f"https://mainnet.helius-rpc.com/?api-key={self.api_key}"
        
        proxy_url = os.getenv("HELIUS_PROXY_URL") or os.getenv("TG_PROXY_URL")
        
        try:
            # 计算时间范围（Unix时间戳，秒）
            end_time = datetime.now()
            start_time = end_time - timedelta(minutes=minutes)
            start_timestamp = int(start_time.timestamp())
            end_timestamp = int(end_time.timestamp())
            
            all_transactions = []
            pagination_token = None
            max_iterations = 20
            
            logger.debug(
                f"使用getTransactionsForAddress获取交易（GMGN风格）: token={token}, "
                f"时间范围={start_time.strftime('%H:%M:%S')} - {end_time.strftime('%H:%M:%S')}"
            )
            
            timeout = aiohttp.ClientTimeout(total=30)
            
            for iteration in range(max_iterations):
                params = {
                    "limit": 100,
                    "transactionDetails": "full"
                }
                
                try:
                    params["filter"] = {
                        "blockTime": {
                            "start": start_timestamp,
                            "end": end_timestamp
                        }
                    }
                    params["order"] = "descending"
                except:
                    pass
                
                if pagination_token:
                    params["paginationToken"] = pagination_token
                
                payload = {
                    "jsonrpc": "2.0",
                    "id": str(iteration + 1),
                    "method": "getTransactionsForAddress",
                    "params": [token, params]
                }
                
                async with session.post(
                    rpc_url,
                    json=payload,
                    headers={"Content-Type": "application/json"},
                    timeout=timeout,
                    proxy=proxy_url if proxy_url else None,
                ) as response:
                    if response.status != 200:
                        if iteration == 0:
                            raise Exception(f"HTTP {response.status}")
                        else:
                            break
                    
                    data = await response.json()
                    
                    if "error" in data:
                        error_msg = data.get("error", {}).get("message", "Unknown error")
                        error_code = data.get("error", {}).get("code", "Unknown")
                        
                        # 如果是参数错误，尝试简化参数（移除filter和order）
                        if "Invalid params" in error_msg and iteration == 0:
                            logger.debug(f"参数格式错误，尝试简化参数（GMGN风格）: {error_msg}")
                            # 移除filter和order，只保留基本参数
                            params_simple = {
                                "limit": 100,
                                "transactionDetails": "full"
                            }
                            if pagination_token:
                                params_simple["paginationToken"] = pagination_token
                            
                            # 重新发送简化参数的请求
                            payload_simple = {
                                "jsonrpc": "2.0",
                                "id": "1",
                                "method": "getTransactionsForAddress",
                                "params": [token, params_simple]
                            }
                            
                            async with session.post(
                                rpc_url,
                                json=payload_simple,
                                headers={"Content-Type": "application/json"},
                                timeout=timeout,
                                proxy=proxy_url if proxy_url else None,
                            ) as response2:
                                if response2.status == 200:
                                    data = await response2.json()
                                    if "error" not in data:
                                        # 简化参数成功，继续处理
                                        result2 = data.get("result", {})
                                        if isinstance(result2, dict):
                                            tx_count = len(result2.get("transactions", []))
                                            logger.info(f"简化参数后返回（GMGN风格）: {tx_count}笔交易")
                                        elif isinstance(result2, list):
                                            logger.info(f"简化参数后返回（GMGN风格）: {len(result2)}笔交易（列表格式）")
                                    else:
                                        if iteration == 0:
                                            raise Exception(f"Method not available: {data.get('error', {}).get('message', 'Unknown')}")
                                        else:
                                            break
                                else:
                                    if iteration == 0:
                                        raise Exception(f"HTTP {response2.status}")
                                    else:
                                        break
                        elif iteration == 0:
                            raise Exception(f"RPC error: {error_msg}")
                        else:
                            break
                    
                    result = data.get("result", {})
                    
                    if isinstance(result, list):
                        transactions = result
                        pagination_token = None
                    else:
                        transactions = result.get("data", []) or result.get("transactions", [])
                        pagination_token = result.get("paginationToken")
                    
                    if transactions:
                        filtered_txs = []
                        for tx in transactions:
                            tx_time = None
                            if isinstance(tx, dict):
                                block_time = tx.get("blockTime")
                                if block_time and isinstance(block_time, (int, float)):
                                    tx_time = datetime.fromtimestamp(block_time)
                            
                            if tx_time:
                                if start_time <= tx_time <= end_time:
                                    filtered_txs.append(tx)
                            else:
                                filtered_txs.append(tx)
                        
                        if filtered_txs:
                            all_transactions.extend(filtered_txs)
                    
                    if not pagination_token:
                        break
                    
                    if len(all_transactions) >= 2000:
                        break
            
            if not all_transactions:
                return []
            
            # 使用GMGN风格的解析方法
            parsed_transactions = []
            parse_failures = 0
            
            for tx in all_transactions:
                tx_to_parse = tx
                if isinstance(tx, dict) and "transaction" in tx:
                    tx_to_parse = {
                        "transaction": tx.get("transaction", {}),
                        "meta": tx.get("meta", {}),
                        "blockTime": tx.get("blockTime")
                    }
                
                parsed_tx = self._parse_rpc_transaction_gmgn_style(tx_to_parse, token)
                if parsed_tx:
                    tx_time = self._parse_transaction_time(parsed_tx)
                    if tx_time:
                        if start_time <= tx_time <= end_time:
                            parsed_transactions.append(parsed_tx)
                    else:
                        parsed_transactions.append(parsed_tx)
                else:
                    parse_failures += 1
            
            if parse_failures > 0:
                logger.debug(
                    f"getTransactionsForAddress解析失败（GMGN风格）: {parse_failures}/{len(all_transactions)}笔交易无法解析"
                )
            
            logger.info(
                f"✅ getTransactionsForAddress成功（GMGN风格）: token={token}, "
                f"原始交易数={len(all_transactions)}, "
                f"解析后={len(parsed_transactions)}, "
                f"时间窗口={minutes}分钟"
            )
            
            return parsed_transactions
                
        except Exception as e:
            logger.debug(f"getTransactionsForAddress失败（GMGN风格）: {e}, token={token}")
            raise
                
        except asyncio.TimeoutError:
            logger.error(f"getTransactionsForAddress查询超时: {token}")
            raise
        except Exception as e:
            logger.debug(f"getTransactionsForAddress失败: {e}, token={token}")
            raise
    
    async def _get_transactions_via_rpc(
        self,
        token: str,
        minutes: int = 15
    ) -> List[Dict[str, Any]]:
        """
        通过RPC方式获取交易历史（备用方案）
        
        使用getSignaturesForAddress RPC方法获取交易签名，
        然后通过getTransaction获取交易详情
        """
        if not self.api_key:
            return []
        
        session = await self._get_session()
        rpc_url = f"https://mainnet.helius-rpc.com/?api-key={self.api_key}"
        
        proxy_url = os.getenv("HELIUS_PROXY_URL") or os.getenv("TG_PROXY_URL")
        
        try:
            # 步骤1：获取交易签名列表
            payload = {
                "jsonrpc": "2.0",
                "id": "1",
                "method": "getSignaturesForAddress",
                "params": [
                    token,
                    {
                        "limit": 1000
                    }
                ]
            }
            
            async with session.post(
                rpc_url,
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=aiohttp.ClientTimeout(total=10),
                proxy=proxy_url if proxy_url else None,
            ) as response:
                if response.status != 200:
                    logger.warning(f"RPC获取交易签名失败: {response.status}")
                    return []
                
                data = await response.json()
                if "error" in data:
                    logger.warning(f"RPC错误: {data.get('error', {}).get('message', 'Unknown error')}")
                    return []
                
                signatures = data.get("result", [])
                if not signatures:
                    logger.debug(f"未找到交易签名: {token}")
                    return []
                
                # 过滤时间范围
                end_time = datetime.now()
                start_time = end_time - timedelta(minutes=minutes)
                filtered_signatures = []
                
                for sig_info in signatures:
                    block_time = sig_info.get("blockTime")
                    if block_time:
                        tx_time = datetime.fromtimestamp(block_time)
                        if start_time <= tx_time <= end_time:
                            filtered_signatures.append(sig_info.get("signature"))
                
                if not filtered_signatures:
                    logger.debug(f"时间范围内无交易: {token}, 范围={minutes}分钟")
                    return []
                
                # 步骤2：获取交易详情（批量获取）
                # 重要：为了计算10根K线，需要获取10分钟内的所有交易，而不是固定数量
                # 获取所有在时间范围内的交易签名（不限制数量）
                # 但为了性能考虑，限制最大数量（例如2000个），避免过多请求导致超时
                # 如果交易数超过2000，分批获取（先获取前2000个）
                # 注意：对于非常活跃的代币，10分钟内可能有大量交易
                max_txs = min(len(filtered_signatures), 2000)  # 增加到2000，确保覆盖10分钟内的所有交易
                target_sigs = filtered_signatures[:max_txs]
                
                logger.debug(
                    f"RPC获取交易详情: token={token}, "
                    f"10分钟内签名总数={len(filtered_signatures)}, "
                    f"将获取={max_txs}个交易的详情"
                )
                
                tasks = [
                    self._get_transaction_by_signature(session, rpc_url, sig, token, proxy_url)
                    for sig in target_sigs
                ]
                
                parsed_transactions: List[Dict[str, Any]] = []
                if tasks:
                    try:
                        # 添加总超时保护：根据请求数量动态计算超时时间
                        # 每个请求最多5秒，加上缓冲时间，但最多不超过300秒（5分钟）
                        # 对于2000个请求，需要更长的超时时间
                        timeout_seconds = min(300.0, max(30.0, len(tasks) * 2.0 + 60.0))
                        logger.debug(f"RPC批量获取超时设置: {timeout_seconds:.1f}秒, 任务数={len(tasks)}")
                        results = await asyncio.wait_for(
                            asyncio.gather(*tasks, return_exceptions=True),
                            timeout=timeout_seconds
                        )
                        for res in results:
                            if isinstance(res, dict) and res:
                                parsed_transactions.append(res)
                            elif isinstance(res, Exception):
                                # 记录异常但不中断整个流程
                                logger.debug(f"获取交易详情时发生异常: {res}")
                    except asyncio.TimeoutError:
                        logger.warning(
                            f"RPC批量获取交易详情超时: token={token}, "
                            f"已获取={len(parsed_transactions)}/{max_txs}"
                        )
                        # 返回已完成的请求结果
                
                logger.info(
                    f"RPC方式获取交易记录: token={token}, "
                    f"签名数={len(filtered_signatures)}, 实际请求={max_txs}, 有效交易数={len(parsed_transactions)}"
                )
                return parsed_transactions
                
        except Exception as e:
            logger.error(f"RPC方式获取交易历史失败: {e}")
            return []
    
    async def _get_transaction_by_signature(
        self,
        session: aiohttp.ClientSession,
        rpc_url: str,
        signature: str,
        token: str,
        proxy_url: Optional[str]
    ) -> Optional[Dict[str, Any]]:
        """获取单个交易的详细信息"""
        try:
            payload = {
                "jsonrpc": "2.0",
                "id": "1",
                "method": "getTransaction",
                "params": [
                    signature,
                    {
                        "encoding": "jsonParsed",
                        "maxSupportedTransactionVersion": 0
                    }
                ]
            }
            
            # 使用更严格的超时设置，避免hang住
            # 连接超时3秒，总超时5秒
            timeout = aiohttp.ClientTimeout(
                total=5,
                connect=3,
                sock_read=3
            )
            
            async with session.post(
                rpc_url,
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=timeout,
                proxy=proxy_url if proxy_url else None,
            ) as response:
                if response.status != 200:
                    return None
                
                data = await response.json()
                if "error" in data or "result" not in data:
                    return None
                
                tx_result = data.get("result")
                if not tx_result:
                    return None
                
                # 解析交易数据，提取价格和交易量
                return self._parse_rpc_transaction(tx_result, token)
                
        except asyncio.TimeoutError:
            logger.debug(f"获取交易详情超时: {signature[:8]}...")
            return None
        except Exception as e:
            logger.debug(f"获取交易详情失败: {signature[:8]}..., error={e}")
            return None
    
    def _parse_transaction(self, tx: Dict[str, Any], token: str) -> Optional[Dict[str, Any]]:
        """
        解析Enhanced Transactions API返回的交易数据
        
        Args:
            tx: 交易数据字典
            token: 代币地址
            
        Returns:
            Dict: 包含price和volume的字典，如果解析失败返回None
        """
        try:
            # 从交易中提取价格和交易量
            # Enhanced Transactions API的格式可能因版本而异
            # 这里尝试多种可能的字段名
            
            # 解析时间戳（使用统一的时间解析方法）
            tx_time = self._parse_transaction_time_from_enhanced(tx)
            timestamp = tx_time.timestamp() if tx_time else 0
            
            # 尝试从tokenTransfers中提取
            token_transfers = tx.get("tokenTransfers", [])
            if token_transfers:
                for transfer in token_transfers:
                    if transfer.get("mint") == token:
                        amount = transfer.get("tokenAmount", 0)
                        # 计算交易量（需要结合价格）
                        return {
                            "price": 0.0,  # 需要从其他地方获取
                            "volume": float(amount),
                            "timestamp": timestamp,
                            "signature": tx.get("signature", ""),
                        }
            
            # 尝试从nativeTransfers中提取
            native_transfers = tx.get("nativeTransfers", [])
            if native_transfers:
                # 处理原生SOL转账
                total_amount = sum(t.get("amount", 0) for t in native_transfers)
                return {
                    "price": 0.0,
                    "volume": float(total_amount) / 1e9,  # SOL转换为单位
                    "timestamp": timestamp,
                    "signature": tx.get("signature", ""),
                }
            
            # 如果无法解析，返回None
            return None
            
        except Exception as e:
            logger.debug(f"解析交易数据失败: {e}")
            return None
    
    def _parse_rpc_transaction(self, tx_result: Dict[str, Any], token: str) -> Optional[Dict[str, Any]]:
        """
        解析RPC getTransaction返回的交易数据
        
        Args:
            tx_result: RPC返回的交易结果
            token: 代币地址
            
        Returns:
            Dict: 包含price和volume的字典
        """
        try:
            # 从meta中提取交易信息
            meta = tx_result.get("meta", {})
            if not meta:
                return None
            
            # 获取时间戳
            block_time = tx_result.get("blockTime")
            timestamp = block_time if block_time else 0
            
            # 尝试从postTokenBalances中提取代币转移信息
            post_token_balances = meta.get("postTokenBalances", [])
            pre_token_balances = meta.get("preTokenBalances", [])
            
            # 计算代币数量变化和价格
            volume = 0.0
            sol_amount = 0.0  # SOL转移量（用于计算价格）
            usdc_amount = 0.0  # USDC转移量（用于计算价格）
            
            # 查找目标代币的转移
            for post_balance in post_token_balances:
                mint = post_balance.get("mint")
                if mint == token:
                    post_amount = float(post_balance.get("uiTokenAmount", {}).get("uiAmount", 0))
                    # 找到对应的pre_balance
                    owner = post_balance.get("owner")
                    pre_amount = 0.0
                    for pre_balance in pre_token_balances:
                        if pre_balance.get("owner") == owner and pre_balance.get("mint") == token:
                            pre_amount = float(pre_balance.get("uiTokenAmount", {}).get("uiAmount", 0))
                            break
                    # 计算变化量（绝对值）
                    volume += abs(post_amount - pre_amount)
            
            # 查找SOL转移（用于计算价格）
            # USDC mint: EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v
            # 或者查找原生SOL转移
            for post_balance in post_token_balances:
                mint = post_balance.get("mint")
                if mint is None:  # 原生SOL
                    post_amount = float(post_balance.get("uiTokenAmount", {}).get("uiAmount", 0))
                    owner = post_balance.get("owner")
                    pre_amount = 0.0
                    for pre_balance in pre_token_balances:
                        if pre_balance.get("owner") == owner and pre_balance.get("mint") is None:
                            pre_amount = float(pre_balance.get("uiTokenAmount", {}).get("uiAmount", 0))
                            break
                    sol_amount += abs(post_amount - pre_amount)
                elif mint == "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v":  # USDC
                    post_amount = float(post_balance.get("uiTokenAmount", {}).get("uiAmount", 0))
                    owner = post_balance.get("owner")
                    pre_amount = 0.0
                    for pre_balance in pre_token_balances:
                        if pre_balance.get("owner") == owner and pre_balance.get("mint") == mint:
                            pre_amount = float(pre_balance.get("uiTokenAmount", {}).get("uiAmount", 0))
                            break
                    usdc_amount += abs(post_amount - pre_amount)
            
            # 计算价格
            price = 0.0
            if volume > 0:
                if usdc_amount > 0:
                    # 使用USDC计算价格
                    price = usdc_amount / volume
                elif sol_amount > 0:
                    # 使用SOL计算价格（需要SOL/USD价格，这里简化处理）
                    # 实际应用中需要获取当前SOL价格
                    sol_price_usd = 100.0  # 占位值，实际需要从API获取
                    price = (sol_amount * sol_price_usd) / volume
            
            if volume > 0:
                return {
                    "price": price,
                    "volume": volume,
                    "timestamp": timestamp,
                    "signature": tx_result.get("transaction", {}).get("signatures", [""])[0] if tx_result.get("transaction") else "",
                }
            
            return None
            
        except Exception as e:
            logger.debug(f"解析RPC交易数据失败: {e}")
            return None
    
    def _parse_rpc_transaction_gmgn_style(self, tx_result: Dict[str, Any], token: str) -> Optional[Dict[str, Any]]:
        """
        解析RPC getTransaction返回的交易数据（GMGN风格）
        
        与 _parse_rpc_transaction 的区别：
        1. 保留所有交易，即使volume=0（用于监测所有链上操作）
        2. 更宽松的解析，包含所有与目标token相关的操作
        3. 尝试从更多字段提取交易信息
        
        Args:
            tx_result: RPC返回的交易结果
            token: 代币地址
            
        Returns:
            Dict: 包含price和volume的字典（volume可能为0）
        """
        def safe_float(value, default=0.0) -> float:
            """安全转换为float"""
            try:
                if value is None:
                    return default
                return float(value)
            except (ValueError, TypeError):
                return default
        
        try:
            meta = tx_result.get("meta", {})
            if not meta:
                return None
            
            block_time = tx_result.get("blockTime")
            timestamp = block_time if block_time else 0
            
            post_token_balances = meta.get("postTokenBalances", [])
            pre_token_balances = meta.get("preTokenBalances", [])
            
            volume = 0.0
            sol_amount = 0.0
            usdc_amount = 0.0
            
            # 查找目标代币的转移（GMGN风格：保留所有相关操作）
            token_found = False
            for post_balance in post_token_balances:
                mint = post_balance.get("mint")
                if mint == token:
                    token_found = True
                    ui_token_amount = post_balance.get("uiTokenAmount", {})
                    post_amount = safe_float(ui_token_amount.get("uiAmount"))
                    
                    owner = post_balance.get("owner")
                    pre_amount = 0.0
                    for pre_balance in pre_token_balances:
                        if pre_balance.get("owner") == owner and pre_balance.get("mint") == token:
                            pre_ui_token_amount = pre_balance.get("uiTokenAmount", {})
                            pre_amount = safe_float(pre_ui_token_amount.get("uiAmount"))
                            break
                    
                    # 计算变化量（绝对值）
                    volume += abs(post_amount - pre_amount)
            
            # 如果没有找到目标token的balance变化，仍然保留交易（volume=0）
            # 这样可以看到所有与token相关的链上操作
            
            # 查找SOL和USDC转移（用于计算价格）
            for post_balance in post_token_balances:
                mint = post_balance.get("mint")
                if mint is None:  # 原生SOL
                    ui_token_amount = post_balance.get("uiTokenAmount", {})
                    post_amount = safe_float(ui_token_amount.get("uiAmount"))
                    owner = post_balance.get("owner")
                    pre_amount = 0.0
                    for pre_balance in pre_token_balances:
                        if pre_balance.get("owner") == owner and pre_balance.get("mint") is None:
                            pre_ui_token_amount = pre_balance.get("uiTokenAmount", {})
                            pre_amount = safe_float(pre_ui_token_amount.get("uiAmount"))
                            break
                    sol_amount += abs(post_amount - pre_amount)
                elif mint == "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v":  # USDC
                    ui_token_amount = post_balance.get("uiTokenAmount", {})
                    post_amount = safe_float(ui_token_amount.get("uiAmount"))
                    owner = post_balance.get("owner")
                    pre_amount = 0.0
                    for pre_balance in pre_token_balances:
                        if pre_balance.get("owner") == owner and pre_balance.get("mint") == mint:
                            pre_ui_token_amount = pre_balance.get("uiTokenAmount", {})
                            pre_amount = safe_float(pre_ui_token_amount.get("uiAmount"))
                            break
                    usdc_amount += abs(post_amount - pre_amount)
            
            # 计算价格
            price = 0.0
            if volume > 0:
                if usdc_amount > 0:
                    price = usdc_amount / volume
                elif sol_amount > 0:
                    sol_price_usd = 100.0  # 占位值，实际需要从API获取
                    price = (sol_amount * sol_price_usd) / volume
            
            # GMGN风格：即使volume=0也返回记录（保留所有链上操作）
            # 只有在找到目标token相关的操作时才返回
            if token_found:
                return {
                    "price": price,  # 可能为0，后续计算K线时会用当前价格作为fallback
                    "volume": volume,  # 可能为0
                    "timestamp": timestamp,
                    "signature": tx_result.get("transaction", {}).get("signatures", [""])[0] if tx_result.get("transaction") else "",
                }
            
            return None
            
        except Exception as e:
            logger.debug(f"解析RPC交易数据失败（GMGN风格）: {e}")
            return None
    
    def _calculate_kline(
        self,
        token: str,
        symbol: str,
        interval: str,
        transactions: List[Dict[str, Any]],
        current_price: float
    ) -> Optional[StandardKlineData]:
        """
        从交易历史计算K线数据
        
        Args:
            token: 代币地址
            symbol: 代币符号
            interval: K线周期（1m, 5m, 15m）
            transactions: 交易历史列表，每个交易包含price和volume字段
            current_price: 当前价格（作为fallback）
            
        Returns:
            StandardKlineData: K线数据
        """
        try:
            # 计算时间窗口（秒）
            interval_seconds = {
                "1m": 60,
                "5m": 300,
                "15m": 900,
            }.get(interval, 60)
            
            # 获取当前时间窗口的开始时间
            now = datetime.now()
            window_start = now - timedelta(seconds=interval_seconds)
            
            # 过滤该时间窗口内的交易
            window_transactions = []
            for tx in transactions:
                tx_time = self._parse_transaction_time(tx)
                if tx_time >= window_start:
                    window_transactions.append(tx)
            
            if not window_transactions:
                # 如果没有交易数据，使用当前价格作为占位
                logger.debug(f"时间窗口内无交易数据，使用当前价格: {interval}")
                return StandardKlineData(
                    symbol=symbol,
                    interval=interval,
                    timestamp=now,
                    open=current_price,
                    high=current_price,
                    low=current_price,
                    close=current_price,
                    volume=0.0,
                    quote_volume=0.0,
                    token_address=token
                )
            
            # 计算OHLC和交易量
            prices = []
            volumes = []
            quote_volumes = []  # 成交额（USD）
            
            for tx in window_transactions:
                # 获取交易价格（如果交易数据中没有价格，使用当前价格）
                price = tx.get("price", 0.0)
                if price <= 0:
                    price = current_price
                
                # 获取交易量（代币数量）
                volume = tx.get("volume", 0.0)
                
                if volume > 0:
                    prices.append(price)
                    volumes.append(volume)
                    # 计算成交额（USD）
                    quote_volume = volume * price
                    quote_volumes.append(quote_volume)
            
            if not prices:
                # 如果没有有效价格，使用当前价格
                open_price = high_price = low_price = close_price = current_price
                total_volume = 0.0
                total_quote_volume = 0.0
            else:
                # 按时间排序（假设transactions已经按时间排序）
                # 如果没有排序，这里需要先排序
                open_price = prices[0]
                close_price = prices[-1]
                high_price = max(prices)
                low_price = min(prices)
                total_volume = sum(volumes)
                total_quote_volume = sum(quote_volumes)
            
            logger.debug(f"计算K线数据: {interval}, 交易数={len(window_transactions)}, "
                        f"价格范围=[{low_price:.8f}, {high_price:.8f}], "
                        f"成交量(USD)={total_quote_volume:.2f}, 代币数量={total_volume:.2f}")
            
            # 成交量按USD价值计算，存储在volume字段中
            return StandardKlineData(
                symbol=symbol,
                interval=interval,
                timestamp=now,
                open=open_price,
                high=high_price,
                low=low_price,
                close=close_price,
                volume=total_quote_volume,  # 使用USD价值作为成交量
                quote_volume=total_quote_volume,  # 保持一致性
                token_address=token
            )
            
        except Exception as e:
            logger.error(f"计算K线数据失败: {e}")
            import traceback
            logger.debug(traceback.format_exc())
            return None
    
    def _calculate_multiple_klines(
        self,
        token: str,
        symbol: str,
        interval: str,
        transactions: List[Dict[str, Any]],
        current_price: float,
        limit: int
    ) -> List[StandardKlineData]:
        """
        计算多根K线数据（用于外源性爆发二段告警策略）
        
        Args:
            token: 代币地址
            symbol: 代币符号
            interval: K线周期（1m）
            transactions: 交易历史列表
            current_price: 当前价格（作为fallback）
            limit: 返回的K线数量（例如10根）
            
        Returns:
            List[StandardKlineData]: K线数据列表，按时间从旧到新排序
        """
        try:
            interval_seconds = {
                "30s": 30,
                "1m": 60,
                "5m": 300,
                "15m": 900,
            }.get(interval, 60)
            
            now = datetime.now()
            klines = []
            
            # 时间对齐：30s 对齐到 :00/:30，1m 对齐到整分钟
            if interval == "30s":
                base_second = (now.second // 30) * 30
                current_bound = now.replace(second=base_second, microsecond=0)
            else:
                current_bound = now.replace(second=0, microsecond=0)
            
            logger.debug(
                f"开始计算{limit}根K线: token={token}, "
                f"交易总数={len(transactions)}, interval={interval}, "
                f"当前时间={now.strftime('%Y-%m-%d %H:%M:%S')}, "
                f"对齐={current_bound.strftime('%Y-%m-%d %H:%M:%S')}"
            )
            
            # 从最新的时间窗口开始计算（i=0是最新）
            for i in range(limit):
                window_end = current_bound - timedelta(seconds=(i - 1) * interval_seconds) if i > 0 else current_bound + timedelta(seconds=interval_seconds)
                window_start = current_bound - timedelta(seconds=i * interval_seconds)
                
                # 对于第0根（最新），窗口结束时间应该是当前时间（而不是整分钟+60秒）
                if i == 0:
                    window_end = now
                
                # 过滤该时间窗口内的交易
                window_transactions = []
                for tx in transactions:
                    tx_time = self._parse_transaction_time(tx)
                    # 确保时间在窗口内
                    # 对于第0根（最新），使用 <= 和 <=（包含当前时间）
                    # 对于其他根，使用 <= 和 <（不包含下一分钟的开始）
                    if i == 0:
                        if window_start <= tx_time <= window_end:
                            window_transactions.append(tx)
                    else:
                        if window_start <= tx_time < window_end:
                            window_transactions.append(tx)
                
                logger.debug(
                    f"K线窗口{i+1}/{limit}: {window_start.strftime('%H:%M:%S')} -> "
                    f"{window_end.strftime('%H:%M:%S')}, 交易数={len(window_transactions)}"
                )
                
                # 计算该窗口的K线数据
                if not window_transactions:
                    # 如果没有交易数据，使用前一根K线的收盘价或当前价格
                    prev_close = current_price
                    if klines:
                        prev_close = klines[-1].close
                    
                    kline = StandardKlineData(
                        symbol=symbol,
                        interval=interval,
                        timestamp=window_end,
                        open=prev_close,
                        high=prev_close,
                        low=prev_close,
                        close=prev_close,
                        volume=0.0,
                        quote_volume=0.0,
                        token_address=token
                    )
                else:
                    # 计算OHLC和交易量
                    prices = []
                    volumes = []
                    quote_volumes = []
                    
                    for tx in window_transactions:
                        price = tx.get("price", 0.0)
                        if price <= 0:
                            price = current_price
                        
                        volume = tx.get("volume", 0.0)
                        if volume > 0:
                            prices.append(price)
                            volumes.append(volume)
                            quote_volumes.append(volume * price)
                    
                    if not prices:
                        prev_close = current_price
                        if klines:
                            prev_close = klines[-1].close
                        open_price = high_price = low_price = close_price = prev_close
                        total_volume = 0.0
                        total_quote_volume = 0.0
                    else:
                        # 按时间排序（确保顺序正确）
                        sorted_txs = sorted(window_transactions, key=lambda tx: self._parse_transaction_time(tx))
                        sorted_prices = []
                        sorted_volumes = []
                        sorted_quote_volumes = []
                        
                        for tx in sorted_txs:
                            price = tx.get("price", 0.0)
                            if price <= 0:
                                price = current_price
                            volume = tx.get("volume", 0.0)
                            if volume > 0:
                                sorted_prices.append(price)
                                sorted_volumes.append(volume)
                                sorted_quote_volumes.append(volume * price)
                        
                        open_price = sorted_prices[0] if sorted_prices else current_price
                        close_price = sorted_prices[-1] if sorted_prices else current_price
                        high_price = max(sorted_prices) if sorted_prices else current_price
                        low_price = min(sorted_prices) if sorted_prices else current_price
                        total_volume = sum(sorted_volumes)  # 代币数量（保留用于日志）
                        total_quote_volume = sum(sorted_quote_volumes)  # USD价值
                    
                    # 成交量按USD价值计算，存储在volume字段中
                    kline = StandardKlineData(
                        symbol=symbol,
                        interval=interval,
                        timestamp=window_end,
                        open=open_price,
                        high=high_price,
                        low=low_price,
                        close=close_price,
                        volume=total_quote_volume,  # 使用USD价值作为成交量
                        quote_volume=total_quote_volume,  # 保持一致性
                        token_address=token
                    )
                
                klines.append(kline)
            
            # 反转列表，使最旧的K线在前（符合策略要求）
            klines.reverse()
            
            logger.info(
                f"✅ 计算完成: {len(klines)}根K线数据, interval={interval}, "
                f"总交易数={len(transactions)}, 时间范围={klines[0].timestamp.strftime('%H:%M:%S') if klines else 'N/A'} "
                f"到 {klines[-1].timestamp.strftime('%H:%M:%S') if klines else 'N/A'}"
            )
            return klines
            
        except Exception as e:
            logger.error(f"计算多根K线数据失败: {e}")
            import traceback
            logger.debug(traceback.format_exc())
            return []
    
    def _calculate_kline_gmgn_style(
        self,
        token: str,
        symbol: str,
        interval: str,
        transactions: List[Dict[str, Any]],
        current_price: float
    ) -> Optional[StandardKlineData]:
        """
        从交易历史计算K线数据（GMGN风格，包含所有交易）
        
        与 _calculate_kline 的区别：
        1. 包含所有交易，即使volume=0
        2. 用于监测和比对策略是否命中
        
        Args:
            token: 代币地址
            symbol: 代币符号
            interval: K线周期（1m, 5m, 15m）
            transactions: 交易历史列表，每个交易包含price和volume字段（volume可能为0）
            current_price: 当前价格（作为fallback）
            
        Returns:
            StandardKlineData: K线数据
        """
        try:
            interval_seconds = {
                "1m": 60,
                "5m": 300,
                "15m": 900,
            }.get(interval, 60)
            
            now = datetime.now()
            window_start = now - timedelta(seconds=interval_seconds)
            
            # 过滤该时间窗口内的交易（GMGN风格：包含所有交易）
            window_transactions = []
            for tx in transactions:
                tx_time = self._parse_transaction_time(tx)
                if tx_time >= window_start:
                    window_transactions.append(tx)
            
            if not window_transactions:
                logger.debug(f"时间窗口内无交易数据（GMGN风格），使用当前价格: {interval}")
                return StandardKlineData(
                    symbol=symbol,
                    interval=interval,
                    timestamp=now,
                    open=current_price,
                    high=current_price,
                    low=current_price,
                    close=current_price,
                    volume=0.0,
                    quote_volume=0.0,
                    token_address=token
                )
            
            # 计算OHLC和交易量（GMGN风格：包含所有交易，即使volume=0）
            prices = []
            volumes = []
            quote_volumes = []
            
            for tx in window_transactions:
                price = tx.get("price", 0.0)
                if price <= 0:
                    price = current_price
                
                volume = tx.get("volume", 0.0)  # GMGN风格：可能为0
                
                # GMGN风格：即使volume=0也包含（用于监测所有链上操作）
                prices.append(price)
                volumes.append(volume)
                quote_volumes.append(volume * price)
            
            if not prices:
                open_price = high_price = low_price = close_price = current_price
                total_volume = 0.0
                total_quote_volume = 0.0
            else:
                sorted_txs = sorted(window_transactions, key=lambda tx: self._parse_transaction_time(tx))
                sorted_prices = []
                sorted_volumes = []
                sorted_quote_volumes = []
                
                for tx in sorted_txs:
                    price = tx.get("price", 0.0)
                    volume = tx.get("volume", 0.0)
                    
                    # GMGN风格：如果价格无法计算（为0），使用当前价格作为占位
                    if price <= 0:
                        price = current_price
                    
                    # GMGN风格：只计入有成交量的交易到价格和成交额
                    if volume > 0:
                        sorted_prices.append(price)
                        sorted_volumes.append(volume)
                        sorted_quote_volumes.append(volume * price)
                
                open_price = sorted_prices[0] if sorted_prices else current_price
                close_price = sorted_prices[-1] if sorted_prices else current_price
                high_price = max(sorted_prices) if sorted_prices else current_price
                low_price = min(sorted_prices) if sorted_prices else current_price
                total_volume = sum(sorted_volumes)
                total_quote_volume = sum(sorted_quote_volumes)
            
            logger.debug(f"计算K线数据（GMGN风格）: {interval}, 交易数={len(window_transactions)}, "
                        f"价格范围=[{low_price:.8f}, {high_price:.8f}], "
                        f"成交量(USD)={total_quote_volume:.2f}, 代币数量={total_volume:.2f}")
            
            return StandardKlineData(
                symbol=symbol,
                interval=interval,
                timestamp=now,
                open=open_price,
                high=high_price,
                low=low_price,
                close=close_price,
                volume=total_quote_volume,
                quote_volume=total_quote_volume,
                token_address=token
            )
            
        except Exception as e:
            logger.error(f"计算K线数据失败（GMGN风格）: {e}")
            import traceback
            logger.debug(traceback.format_exc())
            return None
    
    def _calculate_multiple_klines_gmgn_style(
        self,
        token: str,
        symbol: str,
        interval: str,
        transactions: List[Dict[str, Any]],
        current_price: float,
        limit: int
    ) -> List[StandardKlineData]:
        """
        计算多根K线数据（GMGN风格，用于监测和比对策略是否命中）
        
        与 _calculate_multiple_klines 的区别：
        1. 包含所有交易，即使volume=0
        2. 用于监测和比对策略是否命中
        
        Args:
            token: 代币地址
            symbol: 代币符号
            interval: K线周期（1m）
            transactions: 交易历史列表（可能包含volume=0的交易）
            current_price: 当前价格（作为fallback）
            limit: 返回的K线数量（例如10根）
            
        Returns:
            List[StandardKlineData]: K线数据列表，按时间从旧到新排序
        """
        try:
            interval_seconds = {
                "1m": 60,
                "5m": 300,
                "15m": 900,
            }.get(interval, 60)
            
            now = datetime.now()
            klines = []
            
            current_minute = now.replace(second=0, microsecond=0)
            
            logger.debug(
                f"开始计算{limit}根K线（GMGN风格）: token={token}, "
                f"交易总数={len(transactions)}, interval={interval}, "
                f"当前时间={now.strftime('%Y-%m-%d %H:%M:%S')}, "
                f"对齐到整分钟={current_minute.strftime('%Y-%m-%d %H:%M:%S')}"
            )
            
            for i in range(limit):
                window_end = current_minute - timedelta(seconds=(i - 1) * interval_seconds) if i > 0 else current_minute + timedelta(seconds=interval_seconds)
                window_start = current_minute - timedelta(seconds=i * interval_seconds)
                
                if i == 0:
                    window_end = now
                
                window_transactions = []
                for tx in transactions:
                    tx_time = self._parse_transaction_time(tx)
                    if i == 0:
                        if window_start <= tx_time <= window_end:
                            window_transactions.append(tx)
                    else:
                        if window_start <= tx_time < window_end:
                            window_transactions.append(tx)
                
                logger.debug(
                    f"K线窗口{i+1}/{limit}（GMGN风格）: {window_start.strftime('%H:%M:%S')} -> "
                    f"{window_end.strftime('%H:%M:%S')}, 交易数={len(window_transactions)}"
                )
                
                if not window_transactions:
                    prev_close = current_price
                    if klines:
                        prev_close = klines[-1].close
                    
                    kline = StandardKlineData(
                        symbol=symbol,
                        interval=interval,
                        timestamp=window_end,
                        open=prev_close,
                        high=prev_close,
                        low=prev_close,
                        close=prev_close,
                        volume=0.0,
                        quote_volume=0.0,
                        token_address=token
                    )
                else:
                    prices = []
                    volumes = []
                    quote_volumes = []
                    
                    # GMGN风格：包含所有有成交量的交易
                    # 如果价格无法计算，使用当前价格作为占位
                    for tx in window_transactions:
                        price = tx.get("price", 0.0)
                        volume = tx.get("volume", 0.0)  # 可能为0
                        
                        # GMGN风格：如果价格无法计算（为0），使用当前价格作为占位
                        if price <= 0:
                            price = current_price
                        
                        # GMGN风格：只计入有成交量的交易到价格和成交额
                        # 这样可以正确反映实际交易情况
                        if volume > 0:
                            prices.append(price)
                            volumes.append(volume)
                            quote_volumes.append(volume * price)
                    
                    if not prices:
                        prev_close = current_price
                        if klines:
                            prev_close = klines[-1].close
                        open_price = high_price = low_price = close_price = prev_close
                        total_volume = 0.0
                        total_quote_volume = 0.0
                    else:
                        sorted_txs = sorted(window_transactions, key=lambda tx: self._parse_transaction_time(tx))
                        sorted_prices = []
                        sorted_volumes = []
                        sorted_quote_volumes = []
                        
                        for tx in sorted_txs:
                            price = tx.get("price", 0.0)
                            if price <= 0:
                                price = current_price
                            volume = tx.get("volume", 0.0)
                            
                            sorted_prices.append(price)
                            sorted_volumes.append(volume)
                            sorted_quote_volumes.append(volume * price)
                        
                        open_price = sorted_prices[0] if sorted_prices else current_price
                        close_price = sorted_prices[-1] if sorted_prices else current_price
                        high_price = max(sorted_prices) if sorted_prices else current_price
                        low_price = min(sorted_prices) if sorted_prices else current_price
                        total_volume = sum(sorted_volumes)
                        total_quote_volume = sum(sorted_quote_volumes)
                    
                    kline = StandardKlineData(
                        symbol=symbol,
                        interval=interval,
                        timestamp=window_end,
                        open=open_price,
                        high=high_price,
                        low=low_price,
                        close=close_price,
                        volume=total_quote_volume,
                        quote_volume=total_quote_volume,
                        token_address=token
                    )
                
                klines.append(kline)
            
            klines.reverse()
            
            logger.info(
                f"✅ 计算完成（GMGN风格）: {len(klines)}根K线数据, interval={interval}, "
                f"总交易数={len(transactions)}, 时间范围={klines[0].timestamp.strftime('%H:%M:%S') if klines else 'N/A'} "
                f"到 {klines[-1].timestamp.strftime('%H:%M:%S') if klines else 'N/A'}"
            )
            return klines
            
        except Exception as e:
            logger.error(f"计算多根K线数据失败（GMGN风格）: {e}")
            import traceback
            logger.debug(traceback.format_exc())
            return []
    
    def _parse_transaction_time(self, tx: Dict[str, Any]) -> datetime:
        """
        解析交易时间戳
        
        支持多种时间戳格式：
        - Unix时间戳（秒）
        - Unix时间戳（毫秒）
        - ISO格式字符串
        """
        try:
            timestamp = tx.get("timestamp", 0)
            
            if isinstance(timestamp, (int, float)):
                # 判断是秒还是毫秒（毫秒通常大于1e10）
                if timestamp > 1e10:
                    timestamp = timestamp / 1000  # 毫秒转秒
                return datetime.fromtimestamp(timestamp)
            elif isinstance(timestamp, str):
                # 尝试解析ISO格式
                try:
                    return datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                except:
                    pass
            
            # 如果无法解析，返回当前时间
            return datetime.now()
        except Exception:
            return datetime.now()
    
    async def _get_earliest_transaction_time(self, token: str) -> Optional[datetime]:
        """
        获取代币最早的交易时间（用于估算代币创建时间）
        
        Args:
            token: Solana代币合约地址（mint address）
            
        Returns:
            datetime: 最早的交易时间，如果获取失败返回None
        """
        if not self.api_key:
            return None
        
        session = await self._get_session()
        url = f"https://mainnet.helius-rpc.com/?api-key={self.api_key}"
        proxy_url = os.getenv("HELIUS_PROXY_URL") or os.getenv("TG_PROXY_URL")
        
        try:
            # 使用getSignaturesForAddress获取最早的交易签名
            payload = {
                "jsonrpc": "2.0",
                "id": "1",
                "method": "getSignaturesForAddress",
                "params": [
                    token,
                    {
                        "limit": 1,  # 只获取最早的一笔交易
                        "before": None  # 不指定before，获取最早的交易
                    }
                ]
            }
            
            async with session.post(
                url,
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=aiohttp.ClientTimeout(total=8),
                proxy=proxy_url if proxy_url else None,
            ) as response:
                if response.status != 200:
                    return None
                
                data = await response.json()
                if "error" in data:
                    return None
                
                result = data.get("result", [])
                if not result or len(result) == 0:
                    return None
                
                # 获取最早的一笔交易签名
                earliest_sig = result[-1]  # 最后一个是时间最早的
                block_time = earliest_sig.get("blockTime")
                
                if block_time:
                    return datetime.fromtimestamp(block_time)
                
                return None
                
        except Exception as e:
            logger.debug(f"获取代币最早交易时间失败: {e}")
            return None
    
    async def is_available(self, token: str) -> bool:
        """检查token是否在Helius上可用（是否为有效的Solana地址）"""
        if not self._is_solana_address(token):
            return False
        
        try:
            metadata = await self._get_token_metadata(token)
            return metadata is not None
        except Exception:
            return False
    
    def get_source_name(self) -> str:
        return "Helius"
    
    def supports_mode(self, mode: DataSourceMode) -> bool:
        """Helius支持KLINE和ONCHAIN两种模式"""
        return mode in [DataSourceMode.KLINE, DataSourceMode.ONCHAIN]
    
    async def close(self):
        """关闭HTTP会话"""
        if self.session and not self.session.closed:
            await self.session.close()
