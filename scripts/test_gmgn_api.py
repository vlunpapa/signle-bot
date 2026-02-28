"""
测试GMGN API端点
"""
import asyncio
import aiohttp
import json
from datetime import datetime


async def test_gmgn_api():
    """测试GMGN K线API"""
    token = "ukHH6c7mMyiWCf1b9pnWe25TSpkDDt3H5pQZgZ74J82"
    
    # 从网络请求中发现的API端点
    url = f"https://www.gmgn.cc/api/v1/token_candles/sol/{token}"
    params = {
        "pool_type": "tpool",
        "resolution": "1m",
        "limit": 10
    }
    
    print("=" * 80)
    print(f"🧪 测试GMGN API端点")
    print("=" * 80)
    print(f"URL: {url}")
    print(f"参数: {params}")
    print("-" * 80)
    
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json",
        "Referer": "https://www.gmgn.cc/",
        "Origin": "https://www.gmgn.cc"
    }
    
    async with aiohttp.ClientSession(headers=headers) as session:
        try:
            async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=10)) as response:
                print(f"状态码: {response.status}")
                
                if response.status == 200:
                    data = await response.json()
                    print(f"\n✅ 成功获取数据")
                    print(f"数据类型: {type(data)}")
                    
                    if isinstance(data, list):
                        print(f"数据条数: {len(data)}")
                        print(f"\n前3条数据示例:")
                        for i, item in enumerate(data[:3], 1):
                            print(f"\n  K线 #{i}:")
                            print(f"   原始数据: {json.dumps(item, indent=4)}")
                    else:
                        print(f"数据内容: {json.dumps(data, indent=2, ensure_ascii=False)}")
                else:
                    text = await response.text()
                    print(f"❌ 请求失败: {response.status}")
                    print(f"响应内容: {text[:500]}")
                    
        except Exception as e:
            print(f"❌ 请求异常: {e}")
            import traceback
            traceback.print_exc()
    
    print("\n" + "=" * 80)
    
    # 测试市值K线端点
    print("\n测试市值K线端点:")
    url_mcap = f"https://www.gmgn.cc/api/v1/token_mcap_candles/sol/{token}"
    async with aiohttp.ClientSession(headers=headers) as session:
        try:
            async with session.get(url_mcap, params=params, timeout=aiohttp.ClientTimeout(total=10)) as response:
                print(f"状态码: {response.status}")
                if response.status == 200:
                    data = await response.json()
                    print(f"✅ 市值K线数据获取成功")
                    if isinstance(data, list):
                        print(f"数据条数: {len(data)}")
                        if len(data) > 0:
                            print(f"第一条数据: {json.dumps(data[0], indent=2, ensure_ascii=False)}")
        except Exception as e:
            print(f"❌ 请求异常: {e}")


if __name__ == "__main__":
    asyncio.run(test_gmgn_api())
