"""
GMGN API 适配器
用于获取GMGN风格的K线数据，与链上真实数据进行对比
"""
import asyncio
import os
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
import aiohttp
from loguru import logger

from src.core.datasource import (
    DataSourceAdapter,
    DataSourceMode,
    StandardKlineData
)
from src.core.rate_limiter import RateLimiter


# 全局GMGN限流器实例
_gmgn_limiter: Optional[RateLimiter] = None


def get_gmgn_limiter() -> RateLimiter:
    """
    获取GMGN API限流器（单例模式）
    
    Returns:
        RateLimiter: 限流器实例
    """
    global _gmgn_limiter
    if _gmgn_limiter is None:
        # GMGN API限制：需要根据实际API文档调整
        # 暂时设置为保守值：每秒5次请求
        _gmgn_limiter = RateLimiter(max_calls=5, time_window=1.0)
        logger.info("初始化GMGN API限流器：每秒5次请求")
    return _gmgn_limiter


class GMGNAdapter(DataSourceAdapter):
    """GMGN API 适配器（用于获取GMGN风格的K线数据）"""
    
    BASE_URL = "https://www.gmgn.cc" 
    
    def __init__(self, api_key: Optional[str] = None, use_browser: bool = False):
        """
        初始化GMGN适配器
        
        Args:
            api_key: GMGN API密钥（如果需要）
            use_browser: 是否使用浏览器模式绕过Cloudflare（默认False）
        """
        self.api_key = api_key or os.getenv("GMGN_API_KEY")
        self.use_browser = use_browser or (os.getenv("GMGN_USE_BROWSER", "").lower() == "true")
        self.session: Optional[aiohttp.ClientSession] = None
        
        if self.api_key:
            logger.info(f"✅ GMGN适配器初始化成功，API密钥: {self.api_key[:8]}...{self.api_key[-4:] if len(self.api_key) > 12 else '****'}")
        else:
            logger.warning("⚠️  GMGN API密钥未配置，某些功能可能受限")
        
        if self.use_browser:
            logger.info("🌐 GMGN适配器启用浏览器模式（将绕过Cloudflare保护）")
    
    async def _get_session(self) -> aiohttp.ClientSession:
        """获取或创建HTTP会话"""
        if self.session is None or self.session.closed:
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
    
    async def get_data(
        self,
        token: str,
        mode: DataSourceMode,
        intervals: Optional[list[str]] = None,
        limit: Optional[int] = None
    ) -> List[StandardKlineData]:
        """
        从GMGN获取K线数据
        
        Args:
            token: Solana代币合约地址（mint address）
            mode: 数据源模式（仅支持KLINE）
            intervals: K线周期列表，默认 ["1m", "5m", "15m"]
            limit: 返回的K线数量（默认10根）
            
        Returns:
            List[StandardKlineData]: K线数据列表
        """
        if mode != DataSourceMode.KLINE:
            raise ValueError(f"GMGN仅支持KLINE模式，当前模式: {mode}")
        
        if intervals is None:
            intervals = ["1m"]
        
        if limit is None:
            limit = 10
        
        logger.info(f"GMGN获取K线数据: {token}, intervals={intervals}, limit={limit}")
        
        # 获取API限流器
        limiter = get_gmgn_limiter()
        await limiter.acquire()
        
        try:
            # 如果启用浏览器模式，优先使用浏览器获取数据
            if self.use_browser:
                # 使用浏览器模式获取数据
                resolution_map = {
                    "30s": "30s",
                    "1m": "1m",
                    "5m": "5m",
                    "15m": "15m",
                    "1H": "1H",
                    "4H": "4H",
                    "1D": "1D"
                }
                resolution = resolution_map.get(intervals[0] if intervals else "1m", "1m")
                
                raw_data = await self._get_kline_data_via_browser(token, resolution, limit)
                if raw_data:
                    # 解析浏览器获取的数据
                    klines = []
                    for item in raw_data:
                        timestamp_ms = int(item.get("time", 0))
                        timestamp = datetime.fromtimestamp(timestamp_ms / 1000)
                        
                        kline = StandardKlineData(
                            symbol=f"{token}/USD",
                            interval=intervals[0] if intervals else "1m",
                            timestamp=timestamp,
                            open=float(item.get("open", 0)),
                            high=float(item.get("high", 0)),
                            low=float(item.get("low", 0)),
                            close=float(item.get("close", 0)),
                            volume=float(item.get("volume", 0)),
                            quote_volume=float(item.get("volume", 0)),
                            token_address=token
                        )
                        klines.append(kline)
                    
                    klines.sort(key=lambda x: x.timestamp)
                    
                    if klines:
                        logger.info(f"✅ GMGN浏览器模式成功获取{len(klines)}根K线数据: {token}")
                        return klines
            
            # 尝试直接API获取K线数据
            # 注意：需要根据GMGN实际API文档调整端点
            klines = await self._get_kline_data(token, intervals, limit)
            
            if klines:
                logger.info(f"✅ GMGN成功获取{len(klines)}根K线数据: {token}")
                return klines
            else:
                logger.warning(f"❌ GMGN未获取到K线数据: {token}")
                return []
                
        except Exception as e:
            logger.error(f"GMGN获取K线数据失败: {e}")
            import traceback
            logger.debug(traceback.format_exc())
            return []
    
    async def _get_kline_data_via_browser(
        self,
        token: str,
        resolution: str = "1m",
        limit: int = 10
    ) -> Optional[List[Dict[str, Any]]]:
        """
        通过浏览器获取K线数据（绕过Cloudflare）
        
        需要安装Playwright: pip install playwright && playwright install chromium
        
        Args:
            token: Solana代币合约地址
            resolution: K线周期（1m, 5m, 15m等）
            limit: 返回的K线数量
            
        Returns:
            K线数据列表，如果失败返回None
        """
        try:
            from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError

            api_url = f"{self.BASE_URL}/api/v1/token_candles/sol/{token}?pool_type=tpool&resolution={resolution}&limit={limit}"
            kline_url = f"{self.BASE_URL}/kline/sol/{token}"

            logger.info(f"🌐 浏览器模式获取GMGN K线: {token}, resolution={resolution}, limit={limit}")

            # 读取代理（与 aiohttp 一致），如果配了就让浏览器也走代理
            proxy_url = os.getenv("GMGN_PROXY_URL") or os.getenv("TG_PROXY_URL")

            async with async_playwright() as p:
                launch_kwargs: Dict[str, Any] = {"headless": True}
                if proxy_url:
                    launch_kwargs["proxy"] = {"server": proxy_url}
                    logger.info(f"🌐 Playwright 使用代理: {proxy_url}")

                browser = await p.chromium.launch(**launch_kwargs)
                context = await browser.new_context(
                    user_agent=(
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/120.0.0.0 Safari/537.36"
                    )
                )
                page = await context.new_page()

                # 先尝试严格的 networkidle，如果超时则退而求其次用 load
                try:
                    await page.goto(kline_url, wait_until="networkidle", timeout=30000)
                except PlaywrightTimeoutError:
                    logger.warning(
                        f"⚠️  网络空闲等待超时，改用 load 事件重新加载: {kline_url}"
                    )
                    await page.goto(kline_url, wait_until="load", timeout=45000)

                # 再多等一会儿，确保页面脚本和 Cloudflare 检测完成
                await asyncio.sleep(3)

                # 执行JavaScript获取API数据
                result = await page.evaluate(f"""
                    async () => {{
                        const apiUrl = "{api_url}";
                        try {{
                            const response = await fetch(apiUrl, {{
                                method: 'GET',
                                headers: {{
                                    'Accept': 'application/json',
                                    'Referer': window.location.href,
                                    'Origin': 'https://www.gmgn.cc'
                                }}
                            }});
                            
                            if (!response.ok) {{
                                return {{ error: `HTTP错误: ${{response.status}}`, status: response.status }};
                            }}
                            
                            const data = await response.json();
                            return {{ success: true, data: data }};
                        }} catch (error) {{
                            return {{ error: error.message }};
                        }}
                    }}
                """)

                await browser.close()

                if result.get("error"):
                    logger.warning(f"❌ 浏览器模式获取数据失败: {result.get('error')}")
                    return None

                data = result.get("data", {})

                if data.get("code") != 0:
                    logger.warning(f"GMGN API返回错误: {data.get('message', 'Unknown error')}")
                    return None

                data_list = data.get("data", {}).get("list", [])

                if not data_list:
                    logger.warning(f"GMGN未返回K线数据: {token}")
                    return None

                logger.info(f"✅ 浏览器模式成功获取{len(data_list)}根K线数据: {token}")
                return data_list

        except ImportError:
            logger.warning("⚠️  Playwright未安装，无法使用浏览器模式。请运行: pip install playwright && playwright install chromium")
            return None
        except Exception as e:
            logger.error(f"❌ 浏览器模式获取GMGN K线失败: {e}")
            import traceback
            logger.debug(traceback.format_exc())
            return None
    
    async def _get_kline_data(
        self,
        token: str,
        intervals: List[str],
        limit: int
    ) -> List[StandardKlineData]:
        """
        获取K线数据
        
        API端点：https://www.gmgn.cc/api/v1/token_candles/sol/{token}
        
        参数：
        - pool_type: tpool (交易池类型)
        - resolution: 时间周期 (1m, 5m, 15m, 1H, 4H, 1D等)
        - limit: 返回数量 (最大501)
        
        响应格式：
        {
          "code": 0,
          "message": "success",
          "data": {
            "list": [
              {
                "time": 1768873380000,  // 时间戳（毫秒）
                "open": "0.00060755982",
                "high": "0.00060755982",
                "low": "0.00060695117",
                "close": "0.00060695117",
                "volume": "3891.87281863",  // 成交量（USD）
                "amount": "6412167.893397"  // 代币数量
              }
            ]
          }
        }
        
        Args:
            token: Solana代币合约地址
            intervals: K线周期列表（只支持单个周期，优先使用第一个）
            limit: 返回的K线数量（最大501）
            
        Returns:
            List[StandardKlineData]: K线数据列表
        """
        session = await self._get_session()
        
        # GMGN API端点
        BASE_URL = "https://www.gmgn.cc"
        url = f"{BASE_URL}/api/v1/token_candles/sol/{token}"
        
        # 时间周期映射（GMGN API 支持 30s、1m、5m 等）
        resolution_map = {
            "30s": "30s",
            "1m": "1m",
            "5m": "5m",
            "15m": "15m",
            "1H": "1H",
            "4H": "4H",
            "1D": "1D"
        }
        
        # 使用第一个周期（GMGN API一次只能请求一个周期）
        interval = intervals[0] if intervals else "1m"
        resolution = resolution_map.get(interval, "1m")
        
        # 限制limit最大为501（GMGN API限制）
        limit = min(limit, 501)
        
        params = {
            "pool_type": "tpool",
            "resolution": resolution,
            "limit": limit
        }
        
        # 添加浏览器headers以通过Cloudflare保护
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "application/json",
            "Referer": f"{BASE_URL}/kline/sol/{token}",
            "Origin": BASE_URL
        }
        
        proxy_url = os.getenv("GMGN_PROXY_URL") or os.getenv("TG_PROXY_URL")
        
        try:
            logger.debug(f"GMGN API请求: {url}, 参数={params}")
            
            async with session.get(
                url,
                params=params,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=15),
                proxy=proxy_url if proxy_url else None,
            ) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.warning(f"GMGN API错误: {response.status}, 响应: {error_text[:200]}")
                    return []
                
                data = await response.json()
                
                # 检查响应格式
                if data.get("code") != 0:
                    logger.warning(f"GMGN API返回错误: {data.get('message', 'Unknown error')}")
                    return []
                
                # 提取K线数据列表
                data_list = data.get("data", {}).get("list", [])
                
                if not data_list:
                    logger.warning(f"GMGN未返回K线数据: {token}")
                    return []
                
                logger.info(f"GMGN API成功获取{len(data_list)}根K线数据: {token}")
                
                # 转换为StandardKlineData格式
                klines = []
                for item in data_list:
                    # 时间戳是毫秒，转换为datetime
                    timestamp_ms = int(item.get("time", 0))
                    timestamp = datetime.fromtimestamp(timestamp_ms / 1000)
                    
                    kline = StandardKlineData(
                        symbol="",  # GMGN API不返回symbol，需要从其他地方获取
                        interval=interval,
                        timestamp=timestamp,
                        open=float(item.get("open", 0)),
                        high=float(item.get("high", 0)),
                        low=float(item.get("low", 0)),
                        close=float(item.get("close", 0)),
                        volume=float(item.get("volume", 0)),  # USD成交量
                        quote_volume=float(item.get("volume", 0)),  # 与volume相同
                        token_address=token
                    )
                    klines.append(kline)
                
                # 按时间从旧到新排序
                klines.sort(key=lambda x: x.timestamp)
                
                return klines
                
        except asyncio.TimeoutError:
            logger.error(f"GMGN API请求超时: {token}")
            return []
        except Exception as e:
            logger.error(f"GMGN获取K线数据失败: {e}")
            import traceback
            logger.debug(traceback.format_exc())
            return []
    
    async def is_available(self, token: str) -> bool:
        """检查token是否在GMGN上可用"""
        try:
            # TODO: 实现GMGN token可用性检查
            # 可能需要调用GMGN的token信息API
            return True
        except Exception:
            return False
    
    def get_source_name(self) -> str:
        return "GMGN"
    
    def supports_mode(self, mode: DataSourceMode) -> bool:
        """GMGN仅支持KLINE模式"""
        return mode == DataSourceMode.KLINE
    
    async def close(self):
        """关闭HTTP会话"""
        if self.session and not self.session.closed:
            await self.session.close()
