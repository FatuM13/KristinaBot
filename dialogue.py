import json
import re
from dataclasses import asdict, dataclass, field

from questionnaire import (
    FILLER, LINK, NUMBER, PART_LABELS, PART_PROMPTS, PARTS, QUESTIONS, answer_text,
    clean, infer_field, needed_parts, parse_answer, split_fields,
)


VACANCY = "«Вайб-кодер: юзерботы и AI-агенты»"
GREETING = "Здравствуйте!"
OPEN = f"Вакансия {VACANCY} актуальна."
INVITE = "Готовы ответить на семь вопросов для первичного отбора?"
CLOSED = "Сейчас вакансия закрыта, отклики пока не принимаем. Спасибо за интерес!"
EDIT_HELP = "Для правки можно написать «Исправьте ставку на 600 ₽/час»."
CONSENT = re.compile(
    r"^(?:да[,.! ]+)?(?:конечно|(?:я )?соглас(?:ен|на)|(?:я )?готов(?:а)?|давайте|давай|хорошо|ок(?:ей)?|okay|ok|"
    r"ага|угу|без проблем|можно|задавайте|спрашивайте|погнали|да)\b", re.I,
)
DECLINE = re.compile(r"^(?:нет\b|не\s+(?:готов\w*|соглас\w*|сейчас)\b|(?:да,?\s+)?но\s+не\s+сейчас\b)", re.I)
PAUSE = re.compile(
    r"(?:(?:(?:отвечу|напишу|продолжим)\s+)?(?:позже|потом|давайте позже)|"
    r"(?:нет,?\s+|да,?\s+но\s+)?(?:не сейчас|сейчас не могу))(?=[,.! ]|$)", re.I,
)
RESUME = re.compile(r"(?:продолжим|продолжить|можно продолжить|давайте продолжим|(?:я\s+)?готов[а]?)[,.!? ]*", re.I)
EDIT = re.compile(
    r"^(?:поправка|исправление|на самом деле|(?:исправьте|измените|поменяйте|обновите))\b"
    r"[\s,:—–-]*(?:пожалуйста[\s,:—–-]*)?(?:в анкете\s+)?", re.I,
)
EDIT_TARGET = re.compile(
    r"^(?:(?:пункт|п\.)\s*(?P<number>[1-7])|(?P<label>город|страну|часовой пояс|имя|"
    r"возраст|образование|специальность|увлечения|хобби|опыт|стаж|проекты|"
    r"(?:минимальную\s+|желаемую\s+)?ставку|портфолио|ссылки))\s+(?:на|теперь)\s+", re.I,
)
EDIT_PARTS = {
    "город": "city", "страну": "country", "часовой пояс": "timezone", "имя": "name",
    "возраст": "age", "образование": "education", "специальность": "specialty",
    "увлечения": "hobby", "хобби": "hobby", "стаж": "duration", "проекты": "projects",
    "ставку": "rate", "желаемую ставку": "rate", "минимальную ставку": "minimum",
    "портфолио": "portfolio", "ссылки": "portfolio",
}
PURPOSE = re.compile(r"^(?:а\s+)?(?:зачем|для чего|что (?:мне )?сделать с анкетой)\b", re.I)
QUESTION_START = re.compile(
    r"\b(?:подскажите|уточните|расскажите|хотел[аи]? бы узнать|интересует|можно узнать|"
    r"что насч[её]т|как насч[её]т)\b|^(?:а\s+)?(?:какая|какой|какие|как|когда|сколько|где|есть ли|будет ли|можно ли)\b",
    re.I,
)
TOOLS_CUE = re.compile(
    r"(?:\b(?:ai|ии)[- ]инструменты\s*[:—–-]|\b(?:мои )?инструменты(?: (?:ai|ии))?\s*[:—–-]|"
    r"\b(?:из\s+(?:ai|ии)\s+)?(?:я\s+)?(?:ежедневно\s+)?(?:использую|пользуюсь|работаю\s+с)\s+)", re.I,
)
TOOL_NAME = re.compile(
    r"chat\s*gpt|чат\s*гпт|\bgpt\b|openai|codex|кодекс|copilot|копайлот|claude|opus|anthropic|"
    r"gemini|genini|antigravity|cursor|windsurf|vs\s*code|vscode|qwen|deepseek|grok|perplexity|"
    r"\b(?:zed|cline|aider|continue|replit|lovable|ollama|mistral|n8n)\b",
    re.I,
)
SENTENCE_BREAK = re.compile(
    r"(?<!\bруб\.)(?<=[.!?])\s+(?=[А-ЯЁA-Z]|\d)|(?<=\?)\s+|\n+|;\s*|"
    r",\s+(?=(?:а\s+)?(?:подскажите|уточните|какая у вас|сколько у вас|"
    r"(?:работа |работать )?удал[её]нно\?)|\d+(?:[.,]\d+)?\s*(?:₽|руб|\$|€|в час|лет\b)|"
    r"https?://)", re.I,
)
FAQ = (
    (r"удал[её]н|офис|формат работы|гибрид", "Работа полностью удалённая."),
    (r"график|занятост|часов|в неделю|совмеща|частичная", "График гибкий, 5–20 часов в неделю."),
    (r"ставк|оплат|зарплат|почасов|платят|заработ|сколько\s+(?:платите|предлагаете)",
     "Ставка от 150 до 1000 ₽/час. Конкретную ставку обсуждают по итогам тестового задания и собеседования."),
    (r"рост ставки|повыш|раст[её]т", "При успешных результатах ставка может расти."),
    (r"тестов|собеседован|следующ\w+\s+этап",
     "После анкеты — собеседование с руководителем. С ним можно обсудить возможное тестовое задание."),
    (r"задач|обязанност|чем занима|что (?:нужно |буду )?делать",
     "Задачи связаны с юзерботами, чат-ботами, AI-агентами, автоматизацией, таблицами, документами и интеграциями."),
    (r"требован|навык|python|red team|кого ищ|обязателен (?:ли )?опыт",
     "Ищем человека, хорошо знакомого с нейросетями, внимательного к деталям и срокам. Опыт с юзерботами, Python и Red Team будет плюсом."),
    (r"обуч|научи|наставнич", "Научим архитектуре — как собирать рабочие AI-системы."),
    (r"ссылк|портфолио", "Если ссылок на работы нет, так и напишите в анкете."),
)
MANAGER_QUESTION = re.compile(r"кто руководител|контакт|с кем связаться", re.I)
UNSPECIFIED = re.compile(
    r"договор|оформл|\bип\b|самозанят|налог|отпуск|аванс|оплачи\w*\s+(?:ли\s+)?тест|тест\w*\s+оплачи|"
    r"выплат|когда\s+(?:будет\s+)?(?:плат|собесед)|валют|доллар|способ\s+оплат|команд\w*\s+(?:сколько|размер)|"
    r"часов\s+в\s+(?:день|месяц)|(?:срок|дедлайн|содержание)\w*\s+тест|"
    r"какое\s+тестов\w+\s+задание|что\s+будет\s+в\s+тестовом", re.I,
)
ASK_MANAGER = "В объявлении этого нет. Уточните, пожалуйста, у руководителя."


@dataclass
class Candidate:
    stage: str = "new"
    answers: dict[int, list[dict]] = field(default_factory=dict)
    tools: list[dict] = field(default_factory=list)
    conflicts: dict[str, dict] = field(default_factory=dict)
    attempts: int = 0
    paused: bool = False
    updating: bool = False

    def to_json(self):
        return json.dumps(asdict(self), ensure_ascii=False)

    @classmethod
    def from_json(cls, value):
        data = json.loads(value)
        saved = {int(number): answers for number, answers in data.pop("answers").items()}
        if "conflicts" in data:
            return cls(answers=saved, **data)
        candidate = cls(**data)
        for number, fragments in saved.items():
            for fragment in fragments:
                if answer_text(fragment["text"]) == str(number):
                    continue
                candidate.remember(number, parse_answer(number, fragment["text"], candidate.needed(number)),
                                   fragment["message_id"])
        if candidate.stage == "complete" and (candidate.missing() or candidate.conflicts):
            candidate.stage = "answers"
            candidate.updating = True
        return candidate

    def parts(self, number):
        return {answer["part"]: answer["text"] for answer in self.answers.get(number, [])}

    def needed(self, number):
        return needed_parts(number, self.parts(number))

    def missing(self):
        return {number: parts for number in QUESTIONS if (parts := self.needed(number))}

    def focus(self):
        if self.conflicts:
            conflict = next(iter(self.conflicts.values()))
            return conflict["number"], tuple(conflict["values"])
        return next(iter(self.missing().items()), (None, ()))

    def apply(self, number, values, message_id, remove=()):
        overwritten = values.keys() | set(remove)
        kept = [entry for entry in self.answers.get(number, []) if entry["part"] not in overwritten]
        self.answers[number] = kept + [
            {"part": part, "text": text, "message_id": message_id} for part, text in values.items()
        ]

    def resolve(self, key, accept):
        conflict = self.conflicts.pop(key)
        if accept:
            self.apply(conflict["number"], conflict["values"], conflict["message_id"], conflict["remove"])

    def remember(self, number, values, message_id, *, replace=False):
        current = self.parts(number)
        if number == 2 and {"city", "country"} <= values.keys():
            location = {part: current[part] for part in ("city", "country") if part in current}
            different = any(not same_answer(old, values[part]) for part, old in location.items())
            if different and not replace:
                pending = self.conflicts.get("location")
                if pending and pending["values"] == values:
                    self.resolve("location", True)
                    return True
                self.conflicts.pop("city", None)
                self.conflicts.pop("country", None)
                return self.offer("location", number, ", ".join(location.values()), values, message_id)
            if self.conflicts.pop("location", None):
                self.apply(number, values, message_id)
                return True
        opposite = ()
        if number == 5 and values:
            parts = ("duration", "projects") if "no_experience" in values else ("no_experience",)
            opposite = tuple(part for part in parts if part in current)
        if opposite:
            if replace:
                self.conflicts.pop("experience", None)
                for part in PARTS[5]:
                    self.conflicts.pop(part, None)
                self.apply(number, values, message_id, opposite)
                return True
            conflict = self.conflicts.get("experience")
            if conflict and conflict["values"] == values:
                self.resolve("experience", True)
                return True
            return self.offer("experience", number, " / ".join(current[part] for part in opposite),
                              values, message_id, opposite)

        changed = False
        if replace and number == 2 and values:
            changed = bool(self.conflicts.pop("location", None))
        if replace and number == 5 and values:
            changed = bool(self.conflicts.pop("experience", None))
        if number == 5 and "experience" in self.conflicts and values and all(
            same_answer(current.get(part, ""), text) for part, text in values.items()
        ):
            self.resolve("experience", False)
            changed = True
        for part, text in values.items():
            old = current.get(part)
            pending = self.conflicts.get(part)
            if old is None or replace:
                self.conflicts.pop(part, None)
                if old is None or not same_answer(old, text) or pending:
                    self.apply(number, {part: text}, message_id)
                    changed = True
            elif same_answer(old, text):
                if pending:
                    self.resolve(part, False)
                    changed = True
            elif pending and same_answer(pending["values"][part], text):
                self.resolve(part, True)
                changed = True
            elif part == "portfolio" and LINK.search(old) and LINK.search(text):
                links = [link.rstrip(",") for link in LINK.findall(old) + LINK.findall(text)]
                joined = ", ".join(dict.fromkeys(links))
                if joined != old:
                    self.apply(number, {part: joined}, message_id)
                    changed = True
            else:
                changed |= self.offer(part, number, old, {part: text}, message_id)
        return changed

    def offer(self, key, number, previous, values, message_id, remove=()):
        pending = self.conflicts.get(key)
        if pending and pending["values"] == values:
            return False
        self.conflicts[key] = {
            "number": number, "previous": previous, "values": values,
            "message_id": message_id, "remove": list(remove),
        }
        return True

    def compiled(self):
        lines = [f"Анкета на вакансию {VACANCY}"]
        for number in QUESTIONS:
            values = self.parts(number)
            if number == 3 or number == 6 and "minimum" in values:
                answer = " / ".join(f"{PART_LABELS[part]} — {values[part]}" for part in PARTS[number] if part in values)
            else:
                answer = ", ".join(values[part] for part in PARTS[number] if part in values)
            lines.append(f"{number}. {answer}")
        if self.tools:
            lines.append("AI-инструменты: " + " / ".join(item["text"] for item in self.tools))
        return "\n".join(lines)


def same_answer(first, second):
    return " ".join(first.casefold().replace("ё", "е").split()) == " ".join(second.casefold().replace("ё", "е").split())


def is_question(text):
    without_links = LINK.sub("", text)
    return "?" in without_links or bool(QUESTION_START.search(without_links))


def faq_reply(question, manager_username):
    if re.search(r"актуаль|ваканси\w*\s+(?:ещ[её]\s+)?открыт|принимаете\s+отклики", question, re.I):
        return OPEN
    if UNSPECIFIED.search(question):
        return ASK_MANAGER
    answers = [reply for pattern, reply in FAQ if re.search(pattern, question, re.I)]
    if manager_username and MANAGER_QUESTION.search(question):
        answers.append(f"Контакт руководителя — @{manager_username.lstrip('@')}.")
    if not answers and re.search(r"условия|что предлагаете", question, re.I):
        answers = [reply for _, reply in FAQ[:3]]
    return " ".join(answers) or ASK_MANAGER


def questionnaire(state):
    instructions = "Можно ответить по номерам, обычным текстом или несколькими сообщениями."
    if state.answers:
        instructions += " Ответы, которые вы уже прислали, учтены."
    questions = "\n".join(f"{number}. {question}" for number, question in QUESTIONS.items())
    return f"Спасибо! Вот семь вопросов.\n\n{questions}\n\n{instructions}"


def next_question(state):
    if state.conflicts:
        key, conflict = next(iter(state.conflicts.items()))
        label = {"experience": "опыт", "location": "локация"}.get(key, PART_LABELS.get(key))
        previous = conflict["previous"]
        alternative = " / ".join(conflict["values"].values())
        return (f"Уточните, какой ответ сохранить ({label}): «{previous}» или «{alternative}»? "
                "Можно написать «первый» или «второй».")
    number, missing = state.focus()
    if number in (2, 3, 5) and missing != needed_parts(number, {}):
        prompt = PART_PROMPTS[missing[0]]
    else:
        prompt = QUESTIONS[number]
    return f"{number}. {prompt}"


def mark_sections(text):
    markers = list(NUMBER.finditer(text))
    if not markers:
        yield None, text
        return
    yield None, text[:markers[0].start()]
    ends = [marker.start() for marker in markers[1:]] + [len(text)]
    for marker, end in zip(markers, ends):
        yield int(marker.group("n")), text[marker.end():end]


def remember_tools(state, text, message_id, opening):
    for match in TOOLS_CUE.finditer(text):
        value = clean(text[match.end():]).strip("., ")
        if value and (opening or TOOL_NAME.search(value) or "инструменты" in match[0].lower()):
            if not any(value.casefold() == item["text"].casefold() for item in state.tools):
                state.tools.append({"text": value, "message_id": message_id})
            return clean(text[:match.start()].rstrip(", "))
    if TOOL_NAME.search(text) and re.fullmatch(r"[\w /+,()&.\-]+", text) and len(text.split()) <= 10:
        if all(TOOL_NAME.search(part) for part in re.split(r"\s+(?:и|and)\s+|[,/]", text, flags=re.I) if part.strip()):
            if not any(text.casefold() == item["text"].casefold() for item in state.tools):
                state.tools.append({"text": text, "message_id": message_id})
            return ""
    return text


def edit_target(text):
    target = EDIT_TARGET.match(text)
    if not target:
        return text, None, None
    if target["number"]:
        return text[target.end():], int(target["number"]), None
    part = EDIT_PARTS.get(target["label"].casefold())
    number = next(number for number, parts in PARTS.items() if part in parts) if part else 5
    return text[target.end():], number, part


def read_message(state, text, message_id, hidden_links, manager_username, *, edit=False):
    preferred, part = None, None
    if edit:
        text, preferred, part = edit_target(text)
    responses = []
    changed = False
    recognized = False
    for numbered, block in mark_sections(text):
        for chunk in re.split(SENTENCE_BREAK, block):
            value = clean(chunk)
            if not value:
                continue
            if is_question(value):
                responses.append(faq_reply(value, manager_username))
                continue
            if state.stage == "complete" and not edit:
                continue
            if numbered is not None and answer_text(value) == str(numbered):
                continue
            if numbered is None and preferred is None:
                original = value
                value = remember_tools(state, value, message_id, state.stage in {"new", "consent"})
                changed |= original != value
            for labelled, section in split_fields(value, numbered or preferred):
                use_focus = state.stage == "answers" and (not edit or not preferred)
                focus, expected = state.focus() if use_focus else (None, ())
                number = labelled or infer_field(answer_text(section), focus)
                if number is None:
                    continue
                target_part = part if number == preferred else None
                hints = (target_part,) if target_part else expected if focus == number else state.needed(number)
                values = parse_answer(number, section, hints, explicit=labelled is not None)
                if target_part == "minimum" and "rate" in values:
                    values = {"minimum": values["rate"]}
                recognized |= bool(values)
                changed |= state.remember(number, values, message_id, replace=edit)
    if hidden_links and (state.stage != "complete" or edit):
        links = ", ".join(dict.fromkeys(link for link in hidden_links if LINK.fullmatch(link)))
        if links:
            recognized = True
            changed |= state.remember(7, {"portfolio": links}, message_id, replace=edit)
    if state.stage == "new":
        responses = [response for response in responses if response != OPEN]
    return " ".join(dict.fromkeys(responses)), changed, recognized


def completion(state, is_manager, recipient):
    state.stage = "complete"
    state.paused = False
    state.attempts = 0
    status = "Обновил анкету." if state.updating else "Спасибо, анкета готова."
    state.updating = False
    instruction = ("Собранные ответы ниже." if is_manager else
                   f"Чтобы договориться о собеседовании, перешлите анкету ниже {recipient}.")
    return [f"{status} {instruction} {EDIT_HELP}", state.compiled()]


def advance(state, text, message_id, vacancy_open=True, hidden_links=(), *, is_manager=False, manager_username=""):
    stage = state.stage
    value = clean(text)
    recipient = f"руководителю (@{manager_username.lstrip('@')})" if manager_username else "руководителю"
    edit = EDIT.match(value)
    consent = CONSENT.match(value)
    if consent and is_question(value) and not re.match(r"^(?:да|ок(?:ей)?|ok|готов[а]?|соглас(?:ен|на)|давайте)[,.!]", value, re.I):
        consent = None
    declined = DECLINE.match(value) and not is_question(value)
    if stage == "complete" and not edit:
        if PURPOSE.search(value):
            return ["Это сводка ваших ответов по вакансии. " + ("Её можно сохранить для себя." if is_manager else
                    f"Перешлите её {recipient}, чтобы договориться о собеседовании.")]
        faq, _, _ = read_message(state, value, message_id, (), manager_username)
        return [faq] if faq else []
    if not vacancy_open:
        if stage == "new":
            state.stage = "consent"
            return [f"{GREETING}\n\n{CLOSED}"]
        if not edit and not state.updating:
            return [CLOSED]

    if stage in {"consent", "answers"} and PAUSE.match(value):
        state.paused = True
        return ["Хорошо, продолжим, когда вам будет удобно."]
    if stage == "consent" and declined:
        return ["Хорошо, спасибо! Если захотите продолжить, просто напишите."]
    if stage == "answers" and re.match(r"^(?:не хочу|передумал[а]?|не буду)\b", value, re.I):
        state.paused = True
        return ["Хорошо. Если захотите вернуться к анкете, просто напишите."]
    if stage == "consent" and consent:
        value = value[consent.end():].lstrip(" ,.!—–")
    if edit:
        value = value[edit.end():]
    resume = state.paused and (RESUME.fullmatch(value) or FILLER.fullmatch(value) and consent)
    choice = answer_text(value).casefold()
    if state.conflicts and choice in {"первый", "второй"}:
        state.resolve(next(iter(state.conflicts)), choice == "второй")
        faq, changed, recognized = "", True, True
    elif resume:
        faq, changed, recognized = "", True, True
    else:
        faq, changed, recognized = read_message(
            state, value, message_id, hidden_links, manager_username, edit=bool(edit),
        )

    if stage == "new":
        state.stage = "consent"
        return ["\n\n".join(part for part in (f"{GREETING} {OPEN}", faq, INVITE) if part)]
    if stage == "consent":
        if consent:
            state.stage = "answers"
            state.paused = False
            state.attempts = 0
            replies = [questionnaire(state)]
            if not state.missing() and not state.conflicts:
                replies.extend(completion(state, is_manager, recipient))
            return [faq, *replies] if faq else replies
        if changed:
            reply = "Учту то, что вы уже прислали. Когда будете готовы продолжить, напишите «да»."
        elif faq or state.paused or state.attempts or FILLER.fullmatch(value):
            return [faq] if faq else []
        else:
            state.attempts = 1
            reply = "Когда будете готовы перейти к вопросам по вакансии, напишите «да»."
        return [f"{faq}\n\n{reply}" if faq else reply]
    if stage == "complete":
        if not changed:
            if faq:
                return [faq]
            if recognized:
                return ["В анкете уже указан этот ответ."]
            return ["Укажите, что нужно исправить и какой ответ сохранить. " + EDIT_HELP]
        state.updating = True
        state.stage = "answers"

    if changed:
        state.paused = False
        state.attempts = 0
    if not state.missing() and not state.conflicts:
        replies = completion(state, is_manager, recipient)
        return [faq, *replies] if faq else replies
    if not changed and (faq or state.paused or not value or FILLER.fullmatch(value)):
        return [faq] if faq else []
    if changed:
        reply = next_question(state)
        if not resume and not state.conflicts:
            reply = "Записал ответы.\n\n" + reply
    else:
        state.attempts += 1
        if state.attempts == 1:
            help_text = ("В этих пунктах пока нет ответов, которые можно записать." if NUMBER.search(value) else
                         "Не удалось понять, к какому пункту относится ответ. Можно указать его номер.")
            reply = help_text + "\n\n" + next_question(state)
        else:
            state.paused = True
            state.attempts = 0
            reply = "Можно указать номер пункта и ответить на него или вернуться позже. Я сохраню то, что есть."
    return [f"{faq}\n\n{reply}" if faq else reply]
