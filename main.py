import asyncio
import os
import random
from aiohttp import web
from telethon import TelegramClient, events
from telethon.sessions import StringSession
from telethon.errors import (
    FloodWaitError,
    UserBannedInChannelError,
    ChatWriteForbiddenError,
    ChannelPrivateError,
    SlowModeWaitError,
)

# --- 1. ВЕБ-СЕРВЕР ДЛЯ RENDER (aiohttp) ---
async def handle(request):
    return web.Response(text="Bot is alive!")

async def start_web_server():
    app = web.Application()
    app.router.add_get("/", handle)
    runner = web.AppRunner(app)
    await runner.setup()

    port = int(os.environ.get("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    print(f"Веб-сервер запущен на порту {port}")


# --- 2. ПОДКЛЮЧЕНИЕ К TELEGRAM ---
API_ID = int(os.environ.get("API_ID", "37787095"))
API_HASH = os.environ.get("API_HASH", "8e8f268ad7ac6229969e7dcf75677b48")
SESSION_STRING = os.environ.get(
    "SESSION_STRING",
    "1BVtsOHQBuxsu6PoXmwGcF4twEvSvpRLmCQATzgWP5jfYw-naAFtOclSxgsfM3bLQ2-ahVuPDMYUZs1F3M9ABQJ0FJMNVsM7DgQgWsQNa6583zTE9Y7qBsXWjvQs7gxsuYnZOgsVZLAHkljKHRapNu6noDSwYeZkqL0KW68wAoH569nIHDCdllwF_exWbo5TLxtSD3y6UKFZOD-i3HrsCqc_naUUZzeeSUKlI5Bs-DOPE10HFxHzKzctY50uNiU3yr-n01blB9Ir9bvIX8WHRX3W_rL1qdm_DolEJ_k0BTm8N5BBC3iAR8ItM-O1zKngjaw-dfhiokpfyjFQARIaUM_PllvkPSDw=",
)

client = TelegramClient(StringSession(SESSION_STRING), API_ID, API_HASH)


# --- 3. ВАРИАНТЫ ТЕКСТА ДЛЯ БЕЗОПАСНОЙ РАССЫЛКИ ---
BROADCAST_VARIANTS = [
    (
        "салам алейкум! подключу/помогу встать на популярную проц площадку\n\n"
        "❗️траф гембла\n"
        "❗️ 93-103 курс\n"
        "❗️ все доказательства на руках\n\n"
        "воздух, скам и тд — не тратьте свое время."
    ),
    (
        "салам алейкум! подключу и помогу встать на популярную проц площадку\n\n"
        "❗️ траф гембла\n"
        "❗️ 93-103 курс\n"
        "❗️ все доказательства на руках\n\n"
        "воздух, скам и тд — не тратьте свое время."
    ),
    (
        "салам алейкум! подключу/помогу встать на популярную проц площадку\n\n"
        "❗️траф гембла \n"
        "❗️ 93-103 курс \n"
        "❗️ все доказательства на руках\n\n"
        "воздух, скам и тд — не тратьте свое время."
    ),
]

is_broadcasting = False
stop_requested = False


# --- 4. РАССЫЛКА ПО ЧАТАМ ---
async def start_broadcast_task():
    global is_broadcasting, stop_requested
    is_broadcasting = True
    stop_requested = False
    success_count = 0
    skipped_count = 0
    total_checked = 0
    consecutive_floods = 0

    try:
        await client.send_message("me", "🚀 Готовлю рассылку...")
        dialogs = await client.get_dialogs()

        valid_dialogs = []
        for dialog in dialogs:
            if not (dialog.is_group or dialog.is_channel):
                continue
            rights = getattr(dialog.entity, "default_banned_rights", None)
            if rights and getattr(rights, "send_messages", False):
                continue
            valid_dialogs.append(dialog)

        total_found = len(valid_dialogs)
        target_count = min(60, total_found)
        selected_dialogs = random.sample(valid_dialogs, target_count)

        await client.send_message(
            "me", f"🎯 Чатов в базе: {total_found}. Выбрано: {target_count} (пауза 15–35 сек)."
        )

        for idx, dialog in enumerate(selected_dialogs, start=1):
            if stop_requested:
                await client.send_message("me", "🛑 Рассылка остановлена командой .stop")
                break

            total_checked += 1
            try:
                current_text = random.choice(BROADCAST_VARIANTS)
                await client.send_message(dialog.id, current_text)
                success_count += 1
                consecutive_floods = 0
                print(f"[Успех {idx}/{target_count}] {dialog.title}")

                extra_pause = random.uniform(25.0, 45.0) if idx % 15 == 0 else 0.0
                await asyncio.sleep(random.uniform(15.0, 35.0) + extra_pause)

            except SlowModeWaitError as e:
                skipped_count += 1
                if e.seconds <= 60:
                    await asyncio.sleep(e.seconds + 2)

            except FloodWaitError as e:
                consecutive_floods += 1
                skipped_count += 1
                if e.seconds > 300 or consecutive_floods >= 3:
                    await client.send_message(
                        "me", f"⛔ Стоп из-за FloodWait ({e.seconds} сек)."
                    )
                    break
                await asyncio.sleep(e.seconds + 5)

            except (UserBannedInChannelError, ChatWriteForbiddenError, ChannelPrivateError):
                skipped_count += 1

            except Exception as ex:
                print(f"[Пропуск] {getattr(dialog, 'title', dialog.id)}: {ex}")
                skipped_count += 1

    except Exception as e:
        print(f"[Критическая ошибка]: {e}")
    finally:
        is_broadcasting = False
        stop_requested = False
        await client.send_message(
            "me",
            f"✅ **Рассылка завершена**\n"
            f"• Проверено: {total_checked}\n"
            f"• Успешно: {success_count}\n"
            f"• Пропущено/ошибки: {skipped_count}",
        )


# --- 5. КОМАНДЫ УПРАВЛЕНИЯ (ТОЛЬКО ОТ ТВОЕГО АККАУНТА) ---
@client.on(events.NewMessage(outgoing=True, pattern=r"^\.go$"))
async def run_broadcast(event):
    global is_broadcasting
    if is_broadcasting:
        await event.reply("⚠️ Рассылка уже идёт. Для остановки отправь `.stop`")
        return

    await event.reply("🚀 Запускаю рассылку...")
    asyncio.create_task(start_broadcast_task())


@client.on(events.NewMessage(outgoing=True, pattern=r"^\.stop$"))
async def stop_broadcast(event):
    global stop_requested
    if not is_broadcasting:
        await event.reply("ℹ️ Сейчас нет активной рассылки.")
        return

    stop_requested = True
    await event.reply("⏳ Останавливаю рассылку после текущего шага...")


# --- 6. ЗАПУСК ---
async def main():
    await start_web_server()
    print("Подключаемся к Telegram...")
    await client.start()
    print("Бот запущен!")
    await client.run_until_disconnected()

if __name__ == "__main__":
    asyncio.run(main())
