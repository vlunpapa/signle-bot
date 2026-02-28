import asyncio

from telegram import Bot


async def main():
    bot = Bot("8501157386:AAGoxZ21V0nlaIT2RaonQaYEup-8AIafdj8")
    chat_id = 1613793789
    try:
        msg = await bot.send_message(chat_id=chat_id, text="测试消息：你能看到这条吗？")
        print("已发送，message_id:", msg.message_id)
    except Exception as e:
        print("发送失败:", repr(e))


if __name__ == "__main__":
    asyncio.run(main())




