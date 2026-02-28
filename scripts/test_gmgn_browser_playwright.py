"""
测试GMGN浏览器模式 - 使用Playwright
通过浏览器自动化绕过Cloudflare保护，获取GMGN K线数据
"""
import asyncio
import sys
import json
from pathlib import Path
from datetime import datetime

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from loguru import logger
from src.core.datasource import DataSourceMode, StandardKlineData


async def fetch_gmgn_kline_via_browser(token: str, resolution: str = "1m", limit: int = 10):
    """
    通过浏览器获取GMGN K线数据
    
    Args:
        token: Solana代币合约地址
        resolution: K线周期（1m, 5m, 15m等）
        limit: 返回的K线数量
        
    Returns:
        List[StandardKlineData]: K线数据列表
    """
    try:
        from playwright.async_api import async_playwright
        
        api_url = f"https://www.gmgn.cc/api/v1/token_candles/sol/{token}?pool_type=tpool&resolution={resolution}&limit={limit}"
        kline_url = f"https://www.gmgn.cc/kline/sol/{token}"
        
        logger.info(f"🌐 使用浏览器获取GMGN K线: {token}")
        logger.debug(f"   K线页面: {kline_url}")
        logger.debug(f"   API端点: {api_url}")
        
        async with async_playwright() as p:
            # 启动浏览器（headless=False可以看到浏览器窗口，headless=True后台运行）
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
            page = await context.new_page()
            
            # 导航到K线页面
            logger.info(f"📊 导航到K线页面...")
            await page.goto(kline_url, wait_until="networkidle", timeout=30000)
            
            # 等待页面加载完成
            await asyncio.sleep(2)
            
            # 执行JavaScript获取API数据
            logger.info(f"📡 执行JavaScript获取K线数据...")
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
                            return {{
                                error: `HTTP错误: ${{response.status}}`,
                                status: response.status
                            }};
                        }}
                        
                        const data = await response.json();
                        return {{
                            success: true,
                            data: data
                        }};
                    }} catch (error) {{
                        return {{
                            error: error.message
                        }};
                    }}
                }}
            """)
            
            await browser.close()
            
            # 检查结果
            if result.get("error"):
                logger.error(f"❌ 获取数据失败: {result.get('error')}")
                return []
            
            data = result.get("data", {})
            
            # 检查响应格式
            if data.get("code") != 0:
                logger.warning(f"GMGN API返回错误: {data.get('message', 'Unknown error')}")
                return []
            
            # 提取K线数据列表
            data_list = data.get("data", {}).get("list", [])
            
            if not data_list:
                logger.warning(f"GMGN未返回K线数据: {token}")
                return []
            
            logger.info(f"✅ 成功获取 {len(data_list)} 根K线数据")
            
            # 转换为StandardKlineData格式
            klines = []
            for item in data_list:
                timestamp_ms = int(item.get("time", 0))
                timestamp = datetime.fromtimestamp(timestamp_ms / 1000)
                
                kline = StandardKlineData(
                    symbol=f"{token}/USD",
                    interval=resolution,
                    timestamp=timestamp,
                    open=float(item.get("open", 0)),
                    high=float(item.get("high", 0)),
                    low=float(item.get("low", 0)),
                    close=float(item.get("close", 0)),
                    volume=float(item.get("volume", 0)),  # USD
                    quote_volume=float(item.get("volume", 0)),
                    token_address=token
                )
                klines.append(kline)
            
            # 按时间从旧到新排序
            klines.sort(key=lambda x: x.timestamp)
            
            return klines
            
    except ImportError:
        logger.error("❌ 未安装Playwright，请运行: pip install playwright && playwright install chromium")
        return []
    except Exception as e:
        logger.error(f"❌ 浏览器模式获取GMGN K线失败: {e}")
        import traceback
        logger.debug(traceback.format_exc())
        return []


async def test():
    token = sys.argv[1] if len(sys.argv) > 1 else "J948jWGHJsf13FWuZxWdajRuBXxPpgLy1hMCzisvBAGS"
    
    print("=" * 80)
    print(f"🧪 测试GMGN浏览器模式（Playwright）: {token}")
    print("=" * 80)
    
    klines = await fetch_gmgn_kline_via_browser(token, resolution="1m", limit=10)
    
    print(f"\n✅ 获取到 {len(klines)} 根K线\n")
    
    for i, k in enumerate(klines[:5], 1):
        print(f"K线 #{i}:")
        print(f"  时间: {k.timestamp.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"  开盘: ${k.open:.10f}")
        print(f"  最高: ${k.high:.10f}")
        print(f"  最低: ${k.low:.10f}")
        print(f"  收盘: ${k.close:.10f}")
        print(f"  成交量(USD): ${k.volume:,.2f}")
        print()
    
    if len(klines) > 5:
        print(f"... 还有 {len(klines) - 5} 根K线未显示\n")


if __name__ == "__main__":
    asyncio.run(test())
