is_running = False
stop_requested = False
web_started = False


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
