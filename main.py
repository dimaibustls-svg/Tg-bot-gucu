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
)

API_ID = int(os.environ["TG_API_ID"])
API_HASH = os.environ["TG_API_HASH"]
SESSION_STRING = os.environ["TG_SESSION_STRING"]

BROADCAST_LIMIT = int(os.environ.get("TG_BROADCAST_LIMIT", "50"))

VARIANTS = [
    """Девочки кому интересно от 14 до 25 лет
Простое прохождение верификации в бибинто ... 10 акаунтов! за подробностями пишите в лс""",
]

DEFAULT_TARGET_CHATS = [
    "chatik_piarvz",
    "vzaimnaya7",
    "piarv",
    "chat_piarvz1",
    "vzpiar_77",
    "piarchat99999",
    "vz_chatikpiar",
    "vzaimka91",
]


def parse_targets() -> list[int | str]:
    raw = os.environ.get("TG_TARGET_CHATS", "").strip()
    items = raw.split(",") if raw else DEFAULT_TARGET_CHATS
    targets: list[int | str] = []
    for item in items:
        val = (
            item.strip()
            .removeprefix("https://t.me/")
            .removeprefix("http://t.me/")
            .lstrip("@")
        )
        if not val:
            continue
        if val.lstrip("-").isdigit():
            targets.append(int(val))
        else:
            targets.append(val)
    return targets


client = TelegramClient(
    StringSession(SESSION_STRING),
    API_ID,
    API_HASH,
    connection_retries=10,
    retry_delay=5,
)
is_running = False
stop_requested = False
web_started = False


async def healthcheck(request):
    return web.Response(text="OK")


async def start_web():
    global web_started
    if web_started:
        return
    app = web.Application()
    app.router.add_get("/", healthcheck)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 8080))
    await web.TCPSite(runner, "0.0.0.0", port).start()
    web_started = True


async def resolve_target(target: int | str):
    if isinstance(target, int):
        return target
    return await client.get_entity(target)


async def broadcast_worker(limit: int = BROADCAST_LIMIT):
    global is_running, stop_requested
    is_running = True
    stop_requested = False
    sent = skipped = 0
    try:
        targets = parse_targets()
        if not targets:
            await client.send_message("me", "Список целей пуст — рассылка отменена.")
            return

        batch = random.sample(targets, min(limit, len(targets)))

        for raw_target in batch:
            if stop_requested:
                break
            try:
                peer = await resolve_target(raw_target)
                await client.send_message(peer, random.choice(VARIANTS))
                sent += 1
                for _ in range(int(random.uniform(8, 16))):
                    if stop_requested:
                        break
                    await asyncio.sleep(1)
            except FloodWaitError as e:
                skipped += 1
                await asyncio.sleep(e.seconds + 5)
            except (UserBannedInChannelError, ChatWriteForbiddenError, ChannelPrivateError):
                skipped += 1
            except Exception as ex:
                print(f"[skip] {raw_target}: {ex}")
                skipped += 1
    finally:
        is_running = False
        stopped = stop_requested
        stop_requested = False
        status = "Остановлено" if stopped else "Готово"
        try:
            await client.send_message(
                "me",
                f"{status}: отправлено {sent}, пропущено {skipped} (из {len(parse_targets())} в списке).",
            )
        except Exception:
            pass


@client.on(events.NewMessage(outgoing=True, pattern=r"^\.send$"))
async def trigger(event):
    if is_running:
        await event.reply("Задача уже выполняется.")
        return
    await event.reply("Запускаю проход по заданным чатам.")
    asyncio.create_task(broadcast_worker())


@client.on(events.NewMessage(outgoing=True, pattern=r"^\.stop$"))
async def stop_trigger(event):
    global stop_requested
    if not is_running:
        await event.reply("Сейчас ничего не запущено.")
        return
    stop_requested = True
    await event.reply("Останавливаю рассылку...")


async def main():
    await start_web()
    while True:
        try:
            if not client.is_connected():
                await client.connect()
            if not await client.is_user_authorized():
                await client.start()
            print("Telethon подключён.")
            await client.run_until_disconnected()
        except asyncio.CancelledError:
            raise
        except Exception as ex:
            print(f"[reconnect] {ex}")
        await asyncio.sleep(10)


if __name__ == "__main__":
    asyncio.run(main())
