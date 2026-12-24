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

BROADCAST_LIMIT = int(os.environ.get("TG_BROADCAST_LIMIT", "50")

VARIANTS = [
    """Девочки кому интересно от 14 до 25 лет
Простое прохождение верификации в бибинто ... 10 акаунтов! за подробностями пишите в лс""",]




    


def parse_targets() -> list[int | str]:
    raw = os.environ.get("TG_TARGET_CHATS", "")
    targets: list[int | str] = []
    for item in raw.split(","):
        val = item.strip()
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
    entity = await client.get_entity(target)
    return entity


async def broadcast_worker(limit: int = BROADCAST_LIMIT):
    global is_running
    is_running = True
    sent = skipped = 0
    try:
        targets = parse_targets()
        if not targets:
            await client.send_message("me", "Список TG_TARGET_CHATS пуст — рассылка отменена.")
            return

        batch = random.sample(targets, min(limit, len(targets)))

        for raw_target in batch:
            try:
                peer = await resolve_target(raw_target)
                await client.send_message(peer, random.choice(VARIANTS))
                sent += 1
                await asyncio.sleep(random.uniform(8.0, 16.0))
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
        try:
            await client.send_message(
                "me",
                f"Готово: отправлено {sent}, пропущено {skipped} (из {len(parse_targets())} в списке).",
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
