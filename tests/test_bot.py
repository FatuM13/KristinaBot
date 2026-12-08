import json
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from telethon import types

from bot import register_handler
from dialogue import Candidate, advance
from questionnaire import QUESTIONS
from storage import CandidateStore


MANAGER_USERNAME = "example_recruiter"


class TelegramStub:
    def on(self, builder):
        self.builder = builder

        def register(handler):
            self.handler = handler
            return handler

        return register


def event(candidate_id, message_id, text, *, outgoing=False, bot=False, private=True):
    return SimpleNamespace(
        id=message_id, sender_id=candidate_id, out=outgoing, is_private=private, raw_text=text,
        message=types.Message(message_id, types.PeerUser(candidate_id), message=text),
        get_sender=AsyncMock(return_value=types.User(candidate_id, bot=bot)), respond=AsyncMock(),
    )


class BotTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.database = Path(directory.name) / "candidates.sqlite3"

    async def send(self, client, candidate_id, message_id, text):
        update = event(candidate_id, message_id, text)
        await client.handler(update)
        return [call.args[0] for call in update.respond.await_args_list]

    async def test_two_candidates_resume_after_restart(self):
        first, second = 100001, 100002
        with closing(CandidateStore(self.database)) as store:
            client = TelegramStub()
            register_handler(
                client, store, vacancy_open=True, test_ids={first, second}, manager_username=MANAGER_USERNAME,
            )
            greeting, = await self.send(client, first, 1, "Здравствуйте! Использую ChatGPT и Codex.")
            self.assertIn("Вакансия «Вайб-кодер: юзерботы и AI-агенты» актуальна", greeting)
            self.assertIn("Готовы ответить на семь вопросов", greeting)
            self.assertNotIn("перечислите", greeting)
            questionnaire, = await self.send(client, first, 2, "Ок")
            self.assertEqual([line for line in questionnaire.splitlines() if line[:1].isdigit()],
                             [f"{n}. {question}" for n, question in QUESTIONS.items()])
            followup, = await self.send(client, first, 3, "1. Олег\n2. Тбилиси, Грузия\n3. 31, высшее, аналитик")
            self.assertNotIn("Как вас зовут", followup)
            self.assertNotIn("часовой пояс", followup)
            self.assertIn("4. Чем вы увлекаетесь?", followup)

            greeting, = await self.send(client, second, 4, "Здравствуйте! Работа удалённая? Сколько часов в неделю?")
            self.assertIn("полностью удалённая", greeting)
            self.assertIn("5–20 часов", greeting)
            await self.send(client, second, 5, "Готова")
            followup, = await self.send(client, second, 6, "Меня зовут Анна. Живу в Минске, Беларусь. Мне 29 лет, высшее образование, инженер. Люблю бегать.")
            self.assertIn("Какой у вас опыт", followup)
            self.assertNotIn("Чем вы увлекаетесь", followup)
            reply, = await self.send(client, second, 7, "Какая ставка? Работаете по договору?")
            self.assertIn("150 до 1000 ₽/час", reply)
            self.assertIn("Уточните, пожалуйста, у руководителя", reply)
            paused, = await self.send(client, first, 7, "позже")
            self.assertEqual(paused, "Хорошо, продолжим, когда вам будет удобно.")

        with closing(CandidateStore(self.database)) as reopened:
            new_client = TelegramStub()
            register_handler(
                new_client, reopened, vacancy_open=True, test_ids={first, second}, manager_username=MANAGER_USERNAME,
            )
            self.assertEqual(reopened.load(first)[0].stage, "answers")
            self.assertTrue(reopened.load(first)[0].paused)
            self.assertEqual(reopened.load(second)[0].stage, "answers")
            followup, = await self.send(new_client, first, 8, "4. Настольные игры\n5. Делаю ботов для магазинов полгода")
            self.assertIn("6. Какая у вас желаемая", followup)
            self.assertNotIn("7. Есть ли ссылки", followup)
            await self.send(new_client, first, 9, "500")
            await self.send(new_client, second, 10, "Два года пишу ботов для заявок. 700 ₽/час.")
            done1, form1 = await self.send(new_client, first, 11, "Ссылок нет")
            done2, form2 = await self.send(new_client, second, 12, "https://t.me/example_bot")

            for reply in (done1, done2):
                self.assertIn(f"@{MANAGER_USERNAME}", reply)
                self.assertIn("перешлите анкету ниже", reply)
            self.assertIn("AI-инструменты: ChatGPT и Codex", form1)
            self.assertIn("Ссылок нет", form1)
            self.assertNotIn("Анна", form1)
            self.assertIn("https://t.me/example_bot", form2)
            self.assertNotIn("Олег", form2)
            self.assertEqual(reopened.load(first)[0].stage, "complete")
            self.assertEqual(reopened.load(second)[0].stage, "complete")
            self.assertEqual(await self.send(new_client, second, 12, "https://t.me/example_bot"), [])

    async def test_filters_outgoing_groups_channels_bots_and_outside_test(self):
        with closing(CandidateStore(self.database)) as store:
            client = TelegramStub()
            register_handler(client, store, vacancy_open=True, test_ids={101, 102})
            for rejected in (event(101, 1, "Привет", outgoing=True), event(101, 2, "Привет", private=False),
                             event(101, 3, "Привет", bot=True), event(555, 4, "Привет")):
                await client.handler(rejected)
                rejected.respond.assert_not_awaited()
            self.assertEqual(store.load(101)[0].stage, "new")
            self.assertEqual(store.load(555)[0].stage, "new")
            for peer, outgoing in ((types.PeerUser(101), True), (types.PeerChat(101), False),
                                   (types.PeerChannel(101), False), (types.PeerUser(101), False)):
                message = types.Message(1, peer, datetime.now(timezone.utc), "Привет", out=outgoing)
                built = client.builder.build(types.UpdateNewMessage(message, pts=1, pts_count=1))
                client.builder.resolved = True
                expected = isinstance(peer, types.PeerUser) and not outgoing
                self.assertEqual(bool(client.builder.filter(built)), expected)

    async def test_retry_preserves_order_and_avoids_reprocessing_duplicate(self):
        with closing(CandidateStore(self.database)) as store:
            client = TelegramStub()
            register_handler(client, store, vacancy_open=True)
            failed = event(101, 1, "Здравствуйте")
            failed.respond.side_effect = OSError("connection interrupted")
            with self.assertLogs("bot", level="WARNING"):
                await client.handler(failed)
            self.assertEqual(len(store.load(101)[2]), 1)
        with closing(CandidateStore(self.database)) as store:
            client = TelegramStub()
            register_handler(client, store, vacancy_open=True)
            greeting, questionnaire = await self.send(client, 101, 2, "Да")
            self.assertIn("Готовы ответить на семь вопросов", greeting)
            self.assertIn("Вот семь вопросов", questionnaire)
            self.assertEqual(await self.send(client, 101, 2, "Да"), [])

    async def test_manager_handoff_and_saved_correction(self):
        with closing(CandidateStore(self.database)) as store:
            client = TelegramStub()
            register_handler(client, store, vacancy_open=True, manager_username=MANAGER_USERNAME, manager_id=101)
            await self.send(client, 101, 1, "Здравствуйте")
            await self.send(client, 101, 2, "Готов")
            done, form = await self.send(
                client, 101, 3, "1. Иван\n2. Минск, Беларусь\n3. 28, высшее, инженер\n"
                "4. Шахматы\n5. Без опыта\n6. 700\n7. Нет",
            )
            self.assertIn("анкета готова", done)
            self.assertNotIn(f"@{MANAGER_USERNAME}", done)
            self.assertIn("6. 700", form)
        with closing(CandidateStore(self.database)) as store:
            client = TelegramStub()
            register_handler(client, store, vacancy_open=True, manager_username=MANAGER_USERNAME, manager_id=101)
            reply, updated = await self.send(client, 101, 4, "Исправьте ставку на 600 ₽/час")
            self.assertIn("Обновил анкету", reply)
            self.assertNotIn(f"@{MANAGER_USERNAME}", reply)
            self.assertIn("6. 600 ₽/час", updated)
            self.assertEqual(store.load(101)[0].parts(6), {"rate": "600 ₽/час"})

    async def test_invalid_legacy_completion_is_reopened(self):
        old = {
            "stage": "complete", "tools": [],
            "answers": {n: [{"text": str(n), "message_id": 3}] for n in QUESTIONS},
        }
        with closing(CandidateStore(self.database)) as store:
            with store.db:
                store.db.execute(
                    "INSERT INTO candidates VALUES (?, ?, ?, ?)",
                    (101, json.dumps(old), 3, json.dumps(["Спасибо, анкета заполнена!", "Анкета на вакансию …"])),
                )
            client = TelegramStub()
            register_handler(client, store, vacancy_open=True)
            reply, = await self.send(client, 101, 4, "Меня зовут Иван")
            self.assertIn("Где вы находитесь?", reply)
            self.assertEqual(store.load(101)[0].stage, "answers")
            self.assertEqual(store.load(101)[0].parts(1), {"name": "Иван"})


class DialogueTest(unittest.TestCase):
    def test_numbered_single_message_and_optional_fields(self):
        state = Candidate()
        advance(state, "Здравствуйте!", 1)
        advance(state, "Конечно", 2)
        result = advance(state, "1️⃣ Ирина 2️⃣ Ереван, Армения 3️⃣ 32, высшее, программист 4️⃣ Бег "
                                "5️⃣ Нет опыта 6️⃣ 500 ₽/час 7️⃣ Ссылок нет", 3)
        self.assertEqual(len(result), 2)
        self.assertEqual(state.stage, "complete")

    def test_partial_subfields_only_prompt_for_missing_details(self):
        state = Candidate()
        advance(state, "Здравствуйте!", 1)
        advance(state, "Да", 2)
        reply, = advance(state, "1. Иван\n2. Минск\n3. 28, высшее\n4. Шахматы\n5. Делаю ботов для магазинов\n6. 700\n7. Нет", 3)
        self.assertIn("В какой стране", reply)
        for unexpected in ("Как вас зовут", "Какая у вас специальность", "Как долго вы разрабатываете", "Есть ли ссылки"):
            self.assertNotIn(unexpected, reply)
        result = advance(state, "Беларусь\nИнженер\n2 года", 4)
        self.assertEqual(len(result), 2)
        self.assertEqual(state.stage, "complete")

    def test_closed_and_question_without_consent(self):
        state = Candidate()
        reply, = advance(state, "Привет", 1, vacancy_open=False)
        self.assertIn("вакансия закрыта", reply)
        self.assertNotIn("Готовы", reply)
        reply, = advance(state, "Можно работать удалённо?", 2)
        self.assertIn("полностью удалённая", reply)
        self.assertEqual(state.stage, "consent")

    def test_consent_phrase_does_not_become_a_name(self):
        state = Candidate()
        advance(state, "Здравствуйте!", 1)
        reply, = advance(state, "Да, я готов ответить на вопросы", 2)
        self.assertIn("Вот семь вопросов", reply)
        self.assertEqual(state.answers, {})

    def test_numbered_placeholders_leave_form_incomplete(self):
        state = Candidate(stage="answers")
        advance(state, "\n".join(f"{n}. {n}" for n in QUESTIONS), 3)
        self.assertEqual(state.answers, {})
        advance(state, "2. Польша\n3. Высшее, дизайнер\n5. 8 месяцев", 4)
        reply, = advance(state, "разрабатывал ботов для расписания", 5)
        self.assertEqual(state.stage, "answers")
        self.assertEqual(state.parts(2), {"country": "Польша"})
        self.assertEqual(state.parts(5), {"duration": "8 месяцев", "projects": "разрабатывал ботов для расписания"})
        self.assertIn("Как вас зовут?", reply)
        self.assertNotIn("анкета готова", reply)

    def test_off_topic_pause_and_unpunctuated_answers(self):
        state = Candidate(stage="answers")
        advance(state, "На столе лежит тетрадь а за окном идёт дождь", 3)
        pause, = advance(state, "Услышимся в четверг по телефону по Москве", 4)
        self.assertTrue(state.paused)
        self.assertIn("вернуться позже", pause)
        self.assertEqual(state.answers, {})
        advance(state, "Страна Грузия город Тбилиси лет 400 образование учился на инженера "
                       "увлекаюсь плаванием опыта в разработке ботов у меня нету "
                       "желаемая минимальная ставка в час заполню после разговора", 5)
        self.assertFalse(state.paused)
        self.assertEqual(state.parts(2), {"country": "Грузия", "city": "Тбилиси"})
        self.assertNotIn("age", state.parts(3))
        self.assertEqual(state.parts(6), {})
        self.assertEqual(state.parts(4), {"hobby": "плаванием"})
        self.assertFalse(state.conflicts)
        advance(state, "Я нахожусь в стране Армения город Ереван", 6)
        self.assertEqual(state.parts(2), {"country": "Грузия", "city": "Тбилиси"})
        advance(state, "второй", 7)
        advance(state, "Увлекаюсь рисованием ссылок на работы пока нету", 8)
        self.assertEqual(state.parts(2), {"country": "Армения", "city": "Ереван"})
        self.assertEqual(state.parts(7), {"portfolio": "ссылок на работы пока нету"})
        self.assertEqual(state.stage, "answers")

    def test_multiple_answers_resume_and_explicit_correction(self):
        state = Candidate(stage="answers")
        advance(state, "Меня зовут Анна. 2. Минск, Беларусь", 1)
        advance(state, "позже", 2)
        state = Candidate.from_json(state.to_json())
        reply, = advance(state, "продолжим", 3)
        self.assertIn("Сколько вам лет?", reply)
        advance(state, "28,5 лет образование высшее специальность инженер "
                       "увлекаюсь шахматами и йогой ссылок на работы нету", 4)
        self.assertEqual(state.parts(3), {"age": "28,5", "education": "высшее", "specialty": "инженер"})
        self.assertEqual(state.parts(4), {"hobby": "шахматами и йогой"})
        advance(state, "Я нахожусь в стране Россия город Москва", 5)
        self.assertIn("location", state.conflicts)
        advance(state, "Поправка, страна Россия город Москва", 6)
        self.assertFalse(state.conflicts)
        self.assertEqual(state.parts(2), {"country": "Россия", "city": "Москва"})
        advance(state, "5. Нет опыта\n6. Готов обсудить", 7)
        self.assertEqual(state.stage, "complete")
