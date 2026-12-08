import argparse
import asyncio
import io
import logging
import os
import re
from contextlib import closing
from pathlib import Path

from dotenv import load_dotenv
from telethon import TelegramClient, events, types
from telethon.errors import RPCError

from dialogue import advance
from storage import CandidateStore


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
LOGGER = logging.getLogger(__name__)


async def deliver(event, store, candidate_id, pending):
    while pending:
        reply = pending[0]
        try:
            if len(reply.encode("utf-16-le")) <= 8192:
                await event.respond(reply, parse_mode=None, link_preview=False)
            else:
                # Telegram caps message text. A long questionnaire still fits in one file message.
                attachment = io.BytesIO(reply.encode("utf-8"))
                attachment.name = "anketa.txt"
                await event.respond(file=attachment, caption="Ваша анкета для пересылки.")
        except Exception as error:
            LOGGER.warning("Ответ кандидату не доставлен (%s).", type(error).__name__)
            return False
        pending = pending[1:]
        store.save_pending(candidate_id, pending)
    return True


def register_handler(client, store, vacancy_open, test_ids=None, *, manager_username="", manager_id=None):
    @client.on(events.NewMessage(incoming=True, func=lambda event: event.is_private))
    async def on_message(event):
        nonlocal manager_id
        if event.out or not event.is_private or event.sender_id is None:
            return
        if test_ids is not None and event.sender_id not in test_ids:
            return
        sender = await event.get_sender()
        if not isinstance(sender, types.User) or sender.bot or sender.is_self or sender.deleted:
            return

        candidate_id = sender.id
        if (
            manager_id is None and manager_username and sender.username
            and sender.username.casefold() == manager_username.lstrip("@").casefold()
        ):
            manager_id = candidate_id
        state, last_message_id, pending = store.load(candidate_id)
        if event.id > last_message_id:
            hidden_links = [
                entity.url for entity, _ in event.message.get_entities_text(types.MessageEntityTextUrl)
            ]
            replies = advance(
                state, event.raw_text or "", event.id, vacancy_open, hidden_links,
                is_manager=candidate_id == manager_id, manager_username=manager_username,
            )
            pending.extend(replies)
            store.save(candidate_id, state, event.id, pending)
        await deliver(event, store, candidate_id, pending)

    return on_message


def settings():
    load_dotenv(ROOT / ".env")
    api_id = os.getenv("API_ID", "").strip()
    api_hash = os.getenv("API_HASH", "").strip()
    if not api_id.isascii() or not api_id.isdecimal() or int(api_id) <= 0:
        raise ValueError("Укажите числовой API_ID в .env или в переменной окружения.")
    if not re.fullmatch(r"[a-fA-F0-9]{32}", api_hash):
        raise ValueError("Укажите API_HASH из API development tools в .env или в окружении.")
    vacancy_open = os.getenv("VACANCY_OPEN", "true").strip().lower()
    if vacancy_open not in {"true", "false"}:
        raise ValueError("Укажите VACANCY_OPEN=true или VACANCY_OPEN=false.")
    expected_username = os.getenv("EXPECTED_USERNAME", "").strip().lstrip("@").casefold()
    manager_username = os.getenv("MANAGER_USERNAME", "").strip().lstrip("@")
    if manager_username and not re.fullmatch(r"[a-zA-Z0-9_]{4,32}", manager_username):
        raise ValueError("Укажите корректный Telegram username в MANAGER_USERNAME.")
    return int(api_id), api_hash, vacancy_open == "true", expected_username, manager_username


async def run(args):
    api_id, api_hash, vacancy_open, expected_username, manager_username = settings()
    if vacancy_open and not args.login_only and not manager_username:
        raise ValueError("Укажите Telegram username руководителя в MANAGER_USERNAME.")
    DATA_DIR.mkdir(exist_ok=True)
    client = TelegramClient(
        DATA_DIR / "recruiting.session", api_id, api_hash,
        sequential_updates=True, catch_up=False,
    )

    try:
        await client.start(
            phone=lambda: input("Номер аккаунта для откликов (+код страны): ").strip(),
            code_callback=lambda: input("Код из Telegram: ").strip(),
        )
        account = await client.get_me()
        if not isinstance(account, types.User) or account.bot or not account.username:
            raise ValueError("Для откликов нужен пользовательский аккаунт с публичным @username.")
        if expected_username and account.username.casefold() != expected_username:
            raise ValueError(f"В сессии открыт @{account.username}. Ожидается @{expected_username}.")
        if args.login_only:
            LOGGER.info("Вход выполнен, сессия сохранена для @%s.", account.username)
            return

        manager_id = None
        if manager_username:
            try:
                manager = await client.get_entity(f"@{manager_username}")
                if isinstance(manager, types.User):
                    manager_id = manager.id
            except (RPCError, OSError, ValueError):
                LOGGER.warning("Не удалось получить Telegram ID руководителя по @%s.", manager_username)

        test_ids = None
        if args.test_users:
            test_ids = set()
            for username in args.test_users:
                user = await client.get_entity(username)
                if not isinstance(user, types.User) or user.bot or user.is_self or user.deleted:
                    raise ValueError(f"{username} должен быть отдельным аккаунтом кандидата.")
                test_ids.add(user.id)
            if len(test_ids) != 2:
                raise ValueError("Укажите два разных аккаунта кандидатов.")

        database = "test-candidates.sqlite3" if test_ids is not None else "candidates.sqlite3"
        with closing(CandidateStore(DATA_DIR / database)) as store:
            register_handler(
                client, store, vacancy_open, test_ids,
                manager_username=manager_username, manager_id=manager_id,
            )
            LOGGER.info("@%s принимает новые личные сообщения%s.", account.username,
                        " от двух тестовых кандидатов" if test_ids is not None else "")
            try:
                await client.run_until_disconnected()
            finally:
                await client.disconnect()
    finally:
        await client.disconnect()


def main():
    parser = argparse.ArgumentParser(description="Автоматический помощник по вакансии в Telegram")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--login-only", action="store_true", help="сохранить сессию и выйти")
    mode.add_argument("--test-users", nargs=2, metavar="USERNAME", help="принять сообщения только от двух кандидатов")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        asyncio.run(run(args))
    except (ValueError, EOFError) as error:
        parser.exit(1, f"{error}\n" if str(error) else "Первый вход нужно выполнить в интерактивном терминале.\n")
    except KeyboardInterrupt:
        LOGGER.info("Помощник остановлен.")


if __name__ == "__main__":
    main()
