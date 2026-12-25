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
Простое прохождение верификации в бибинто ... 10 акаунтов! за подробностями пишите в лс""",
    """Кому актуально (14–25 лет): верификация в бибинто, до 10 аккаунтов. Подробности в ЛС.""",
    """Девочки 14–25, есть вариант по верификации в бибинто (до 10 акков). Напишите в личку, всё объясню.""",
]

DEFAULT_TARGET_CHATS = [
    "chatik_piarvz",
    "vzaimnaya7",
    "piarv",
    "chat_piarvz1",
    "vzpiar_77",
    "piarchat99999",
    "vz_chatikpiar",
    "vzaimka9
