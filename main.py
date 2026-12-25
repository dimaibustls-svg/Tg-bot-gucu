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

API_ID = int(os.environ["TG_API_ID"])
API_HASH = os.environ["TG_API_HASH"]
SESSION_STRING = os.environ["TG_SESSION_STRING"]

BROADCAST_LIMIT = int(os.environ.get("TG_BROADCAST_LIMIT", "8"))
AUTO_BROADCAST = os.environ.get("TG_AUTO_BROADCAST", "1") == "1"

# Пауза между сообщениями внутри одного цикла (секунды)
MIN_MSG_DELAY = float(os.environ.get("TG_MIN_MSG_DELAY", "8"))
MAX_MSG_DELAY = float(os.environ.get("TG_MAX_MSG_DELAY", "16"))

# Пауза между циклами (секунды): по умолчанию 5–6 минут
MIN_CYCLE_DELAY = float(os.environ.get("TG_MIN_CYCLE_DELAY", "300"))
MAX_CYCLE_DELAY = float(os.environ.get("TG_MAX_CYCLE_DELAY", "360"))

# Тихий час (UTC), 0..23; -1 отключает
QUIET_START_UTC = int(os.environ.get("TG_QUIET_START_UTC", "-1"))
QUIET_END_UTC = int(os.environ.get("TG_QUIET_END_UTC", "-1"))

# Если FloodWait больше порога — прерываем текущий цикл
MAX_FLOOD_WAIT_SEC = int(os.environ.get("TG_MAX_FLOOD_WAIT_SEC", "900"))

VARIANTS = [
    """Девочки кому интересно от 14 до 25 лет
Простое прохождение верификации в бибинто плачу сразу на карту звездами нфт подарками на карту так же могу подписаться на вас с 10 акаунтов! за подробностями пишите в лс""",
    """Девочки от 14 до 25 лет, кому интересно: простое прохождение верификации в бибинто. Оплата сразу на карту, звёздами или NFT-подарками + подписка с 10 аккаунтов. За подробностями — в ЛС.""",
    """Кому актуально (14–25 лет): верификация в бибинто без запар. Плачу сразу на карту, звёздами или NFT-подарками, могу подписаться с 10 аккаунтов. Пишите в личку.""",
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


def is_quiet_hour() -> bool:
    if QUIET_START_UTC < 0 or QUIET_END_UTC < 0:
        return False
    from datetime import datetime, timezone

    h = datetime.now(timezone.utc).hour
    if QUIET_START_UTC <= QUIET_END_UTC:
        return QUIET_START_UTC <= h < QUIET_END_UTC
    return h >= QUIET_START_UTC or h < QUIET_END_UTC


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
last_report = "Ещё не запускалось."


async def sleep_interruptible(seconds: float) -> bool:
    remaining = max(0.0, seconds)
    while remaining > 0:
        if stop_requested:
            return False
        step = min(1.0, remaining)
        await asyncio.sleep(step)
        remaining -= step
    return not stop_requested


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


async def broadcast_worker(limit: int = BROADCAST_LIMIT, source: str = "manual"):
    global is_running, stop_requested, last_report
    if not client.is_connected() or not await client.is_user_authorized():
        return

    is_running = True
    stop_requested = False
    sent = skipped = consec_errors = 0
    reason = "Готово"

    try:
        targets = parse_targets()
        if not targets:
            reason = "Список целей пуст"
            return

        batch = targets[:]
        random.shuffle(batch)
        batch = batch[: min(limit, len(batch))]

        for idx, raw_target in enumerate(batch):
            if stop_requested:
                reason = "Остановлено"
                break

            try:
                peer = await resolve_target(raw_target)
                text = random.choice(VARIANTS)
                await client.send_message(peer, text)
                sent += 1
                consec_errors = 0
            except FloodWaitError as e:
                skipped += 1
                consec_errors += 1
                print(f"[flood] {raw_target}: {e.seconds}s")
                if e.seconds > MAX_FLOOD_WAIT_SEC:
                    reason = f"FloodWait {e.seconds}s (стоп цикла)"
                    break
                if not await sleep_interruptible(e.seconds + 15):
                    reason = "Остановлено"
                    break
                continue
            except SlowModeWaitError as e:
                skipped += 1
                print(f"[slowmode] {raw_target}: {e.seconds}s")
            except (UserBannedInChannelError, ChatWriteForbiddenError, ChannelPrivateError) as e:
                skipped += 1
                print(f"[perm] {raw_target}: {type(e).__name__}")
            except Exception as ex:
                skipped += 1
                consec_errors += 1
                print(f"[skip] {raw_target}: {ex}")

            if consec_errors >= 3:
                reason = "3 ошибки подряд (стоп цикла)"
                break

            if idx < len(batch) - 1:
                delay = random.uniform(MIN_MSG_DELAY, MAX_MSG_DELAY)
                if not await sleep_interruptible(delay):
                    reason = "Остановлено"
                    break
    finally:
        is_running = False
        stop_requested = False
        last_report = f"{reason} ({source}): отправлено {sent}, пропущено {skipped}."
        try:
            await client.send_message("me", last_report)
        except Exception:
            pass


@client.on(events.NewMessage(outgoing=True, pattern=r"^\.send$"))
async def trigger_send(event):
    if is_running:
        await event.reply("Задача уже выполняется.")
        return
    await event.reply("Запускаю проход.")
    asyncio.create_task(broadcast_worker(source="manual"))


@client.on(events.NewMessage(outgoing=True, pattern=r"^\.stop$"))
async def trigger_stop(event):
    global stop_requested
    if not is_running:
        await event.reply("Сейчас ничего не запущено.")
        return
    stop_requested = True
    await event.reply("Останавливаю...")


@client.on(events.NewMessage(outgoing=True, pattern=r"^\.status$"))
async def trigger_status(event):
    state = "running" if is_running else "idle"
    await event.reply(f"Статус: {state} | auto={int(AUTO_BROADCAST)}\n{last_report}")


async def auto_loop():
    await asyncio.sleep(25)
    while True:
        try:
            if AUTO_BROADCAST and not is_running and not is_quiet_hour():
                if client.is_connected() and await client.is_user_authorized():
                    await broadcast_worker(source="auto")
        except Exception as ex:
            print(f"[auto_loop] {ex}")

        delay = random.uniform(MIN_CYCLE_DELAY, MAX_CYCLE_DELAY)
        await asyncio.sleep(delay)


async def main():
    await start_web()
    asyncio.create_task(auto_loop())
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
