import re
from decimal import Decimal


QUESTIONS = {
    1: "Как вас зовут?",
    2: "Где вы находитесь? Укажите город, страну и, если знаете, часовой пояс.",
    3: "Сколько вам лет? Какое у вас образование и специальность?",
    4: "Чем вы увлекаетесь?",
    5: "Какой у вас опыт в разработке ботов? Как долго вы этим занимаетесь и что уже делали?",
    6: "Какая у вас желаемая и минимальная ставка в час?",
    7: "Есть ли ссылки на примеры ваших работ, например на чат-ботов или юзерботов в Telegram?",
}

PARTS = {
    1: ("name",),
    2: ("city", "country", "timezone"),
    3: ("age", "education", "specialty"),
    4: ("hobby",),
    5: ("duration", "projects", "no_experience"),
    6: ("rate", "minimum"),
    7: ("portfolio",),
}
PART_PROMPTS = {
    "city": "В каком городе вы находитесь?",
    "country": "В какой стране вы находитесь?",
    "age": "Сколько вам лет?",
    "education": "Какое у вас образование?",
    "specialty": "Какая у вас специальность?",
    "duration": "Как долго вы разрабатываете ботов?",
    "projects": "Что вы уже делали в разработке ботов?",
}
PART_LABELS = {
    "name": "имя", "city": "город", "country": "страна", "timezone": "часовой пояс",
    "age": "возраст", "education": "образование", "specialty": "специальность",
    "hobby": "увлечения", "duration": "стаж", "projects": "проекты", "no_experience": "опыт",
    "rate": "желаемая ставка", "minimum": "минимальная ставка", "portfolio": "портфолио",
}

NUMBER = re.compile(r"(?<!\S)(?:\*\*)?(?P<n>[1-7])(?:\ufe0f?\u20e3|[.):]| +[-–—])(?:\*\*)?(?![\d/])")
LINK = re.compile(r"(?:https?://|(?:t\.me|github\.com|gitlab\.com)/)\S+|(?<!\w)@[a-zA-Z0-9_]{5,}", re.I)
FILLER = re.compile(
    r"(?:спасибо(?: большое)?|понятно|ясно|привет|здравствуйте|добрый (?:день|вечер)|доброе утро|"
    r"добрый|сейчас|минуту|секунду|подождите|ок(?:ей)?|да|хорошо|(?:я\s+)?готов[а]?|"
    r"соглас(?:ен|на)|давайте)[,.! ]*", re.I,
)
NEGATIVE = re.compile(r"(?:нет(?:у)?(?:[, ]+(?:нет(?:у)?|и )?не было)?|не было|отсутствует)", re.I)
NO_LINK = re.compile(
    r"\b(?:ссылок|примеров|портфолио|публичных работ)\b.{0,45}\bнет(?:у)?\b|"
    r"\bнет(?:у)?\b.{0,30}\b(?:ссылок|примеров|портфолио)\b|"
    r"\b(?:ссылки|примеры|работы)\b.{0,40}\b(?:в профиле|под nda)\b|"
    r"\b(?:покажу|могу показать)\b.{0,40}\b(?:на собеседовании|по запросу|позже)\b|"
    r"\b(?:под nda|в профиле|не могу показать)\b", re.I,
)

NAME = r"меня зовут|мо[её] имя|(?:фио|имя(?: и фамилия)?)\s*[:—–-]"
PLACE_INTRO = r"(?:я\s+)?(?:живу|нахожусь|базируюсь)\s+(?:в\s+)?|я\s+(?:из|в)\s+"
PLACE_LABEL = re.compile(r"\b(?P<label>город|страна|стране)\b\s*[:—–-]?\s*", re.I)
COUNTRY = re.compile(
    r"\b(?:Беларус\w*|Россия|России|РФ|РБ|США|Китай|Китае|КНР|Казахстан\w*|Украин\w*|"
    r"Польш\w*|Герман\w*|Грузия|Грузии|Армени\w*|Турци\w*|Литв\w*|Латви\w*|Серби\w*|"
    r"Узбекистан\w*|Великобритани\w*|Израил\w*|United States|Belarus|Russia|China)\b", re.I,
)
TIMEZONE = re.compile(r"\b(?:(?:UTC|GMT)(?:\s*[+−-]\s*\d{1,2}(?::\d{2})?)?|МСК|Europe/[A-Za-z_]+)(?!\w)", re.I)
WORD = r"[^\W\d_]+(?:[-’'][^\W\d_]+)*"
SHORT_WORDS = re.compile(rf"{WORD}(?: +{WORD}){{0,4}}", re.UNICODE)
OFF_TOPIC = re.compile(r"\b(?:жд[её]м|позвон\w*|по телефону|новост\w*|в четверг|не знаю|не скажу)\b", re.I)
AGE_VALUE = r"\d{1,3}(?:[.,]\d{1,2})?"
AGE = re.compile(
    rf"\b(?:мне|лет|возраст)\s*[:—–-]?\s*(?P<prefix>{AGE_VALUE})(?!\d|[.,]\d)|"
    rf"(?<!\d[.,])\b(?P<suffix>{AGE_VALUE})\s*(?:лет|года?)\b", re.I,
)
AGE_START = re.compile(rf"^(?P<value>{AGE_VALUE})(?=\s*(?:[,;]|$))")
EDUCATION = re.compile(
    r"\b(?:незаконченн\w+\s+)?(?:высш\w+|средн\w+|начальн\w+|профессиональн\w+)"
    r"(?:\s+(?:специальн\w+|профессиональн\w+|образование))?|"
    r"\b(?:без образования|самоучк\w*|магистр\w*|бакалавр\w*|аспирант\w*|"
    r"университет\w*|институт\w*|колледж\w*|техникум\w*|школ[ауые]|вуз|бгу|бгуир|мгу)\b", re.I,
)
EDUCATION_LABEL = re.compile(r"\bобразование\b\s*[:—–-]?\s*", re.I)
SPECIALTY_LABEL = re.compile(r"\b(?:специальность|специализация|по профессии)\b\s*[:—–-]?\s*", re.I)
SPECIALTY = re.compile(
    r"\b(?:программист|разработчик|инженер|дизайнер|педагог|портной|экономист|аналитик|психолог|"
    r"математик|филолог|информатик|менеджер|юрист|переводчик|электрик|маркетолог|логист|"
    r"тестировщик|бухгалтер|без специальности)\b", re.I,
)
HOBBY_CUE = r"увлекаюсь|интересуюсь|(?:мо[её] )?хобби|увлечения|в свободное время"
HOBBY = HOBBY_CUE + r"|люблю"
DURATION = re.compile(
    r"\b(?:пол\s*года|полтора\s*года|год|неделю|месяц|несколько лет|недавно|давно)\b|\bс\s+20\d{2}\s*(?:года)?\b|"
    r"\b(?:\d+(?:[.,]\d+)?|один|два|две|три|четыре|пять|шесть|несколько)\s*"
    r"(?:лет|год(?:а|ов)?|месяц(?:а|ев)?|недел(?:и|ь)|дня|дней)\b", re.I,
)
NO_EXPERIENCE = re.compile(
    r"\b(?:опыта\b.{0,45}\bнет(?:у)?|нет(?:у)?\s+опыта|без опыта|"
    r"не\s+(?:делал|писал|разрабатывал|создавал)\w*\s+ботов|"
    r"ботов\s+(?:я\s+)?не\s+(?:делал|писал|разрабатывал|создавал)\w*|"
    r"только\s+начинаю|начинающ\w*|нулевой опыт|пока\s+ничего\s+не\s+делал\w*)\b", re.I,
)
BOT_WORK = re.compile(r"\b(?:\w*-)?(?:бот\w*|юзербот\w*|автоматизац\w*|агент\w*|парсер\w*|интеграц\w*)\b", re.I)
PROJECT = re.compile(
    r"\b(?:дела\w*|созда\w*|писа\w*|пиш\w*|разработ\w*|сдела\w*|собра\w*|запусти\w*|"
    r"проект\w*|для|принима\w*|уведом\w*|отслежива\w*|поддержива\w*|присыла\w*)\b", re.I,
)
RATE_VALUE = r"\d+(?:[ \u00a0]\d{3})*(?:[.,]\d{1,2})?"
RATE_UNIT = r"(?:₽|\$|€|руб(?:лей|ля)?\.?|бел\.\s*руб\.?|rub|byn|usd|eur)"
RATE_AMOUNT = re.compile(
    rf"(?:{RATE_UNIT}\s*)?{RATE_VALUE}(?:\s*[-–—]\s*{RATE_VALUE})?\s*(?:{RATE_UNIT}\s*)?"
    r"(?:(?:/|в\s+|за\s+)\s*(?:ч(?:ас)?|hour|h))?", re.I,
)
RATE_LABEL = re.compile(
    r"\b(?P<label>(?:желаемая|минимальная)\s+(?:и\s+минимальная\s+)?(?:почасовая\s+)?ставка|"
    r"желаемая|минимальная|минималка|минимум|(?:почасовая\s+)?ставка|оплата)\b"
    r"(?:\s+(?:в|за)\s+час)?\s*[:=—–-]?\s*", re.I,
)
RATE_DISCUSS = re.compile(
    r"(?:по договор[её]нности|договорная|обсуждается|(?:я\s+)?готов[а]?\s+обсудить(?: ставку)?|обсудим|"
    r"можно обсудить|договоримся|(?:пока\s+)?не определил(?:ся|ась)?)", re.I,
)

# Only cues that can start a new answer inside an unpunctuated message.
FIELD_CUE = re.compile(
    rf"(?<!\w)(?:(?P<q1>{NAME})|(?P<q2>{PLACE_INTRO}|город|страна|локация\s*[:—–-])|"
    rf"(?P<q3>мне\s+(?=\d)|лет\s+(?=\d)|возраст|образование|специальность|по профессии)|"
    rf"(?P<q4>{HOBBY_CUE})|(?P<q5>опыт(?:а)?\s+(?:работы|в разработке|разработки)|"
    r"опыт\s*[:—–-]|стаж\s*[:—–-]|проекты\s*[:—–-])|"
    r"(?P<q6>(?:желаемая\s+)?(?:и\s+)?(?:минимальная\s+)?(?:почасовая\s+)?ставк[аи]|"
    r"минималка|оплата\s*[:—–-])|"
    r"(?P<q7>ссылок\b|ссылки(?:\s+на\b|\s*[:—–-])|портфолио|примеры работ))(?!(?<=\w)\w)", re.I,
)


def clean(text):
    return text.strip(" \t\r\n;•🙂👍🙌").strip()


def answer_text(text):
    return clean(text).strip(" ,:.!—–«»")


def needed_parts(number, parts):
    if (number == 5 and "no_experience" in parts) or (number == 6 and "minimum" in parts):
        return ()
    optional = {"timezone", "no_experience", "minimum"}
    return tuple(part for part in PARTS[number] if part not in optional and part not in parts)


def split_fields(text, number):
    start = 0
    for cue in FIELD_CUE.finditer(text):
        field = int(cue.lastgroup[1:])
        if number == field:
            continue
        if cue.start() and answer_text(text[start:cue.start()]):
            yield number, text[start:cue.start()]
        start, number = cue.start(), field
    yield number, text[start:]


def short_answer(text):
    return bool(SHORT_WORDS.fullmatch(text) and not OFF_TOPIC.search(text) and not FILLER.fullmatch(text))


def location_values(text, expected):
    text = re.sub(rf"^(?:{PLACE_INTRO}|локация\s*[:—–-]\s*|из\s+)", "", text, flags=re.I)
    values = {}
    if zone := TIMEZONE.search(text):
        values["timezone"] = zone[0]
        text = re.sub(r"\bчасовой пояс\s*[:—–-]?\s*$", "", text[:zone.start()], flags=re.I) + text[zone.end():]
    labels = list(PLACE_LABEL.finditer(text))
    if labels:
        ends = [match.start() for match in labels[1:]] + [len(text)]
        for match, end in zip(labels, ends):
            place = answer_text(text[match.end():end])
            if short_answer(place):
                values["city" if match["label"].casefold() == "город" else "country"] = place
        return values

    parts = [answer_text(piece) for piece in re.split(r"[,/()]|\s+[–—]\s+", text) if answer_text(piece)]
    if len(parts) == 2 and all(short_answer(piece) for piece in parts):
        first, second = parts
        if COUNTRY.fullmatch(first) and COUNTRY.fullmatch(second):
            values["country"] = first
        elif COUNTRY.fullmatch(first):
            values.update(city=second, country=first)
        else:
            values.update(city=first, country=second)
    elif len(parts) == 1:
        place = parts[0]
        if country := COUNTRY.search(place):
            city = answer_text(place[:country.start()] + " " + place[country.end():])
            if not city or short_answer(city):
                values["country"] = country[0]
                if city:
                    values["city"] = city
        elif short_answer(place) and not re.match(r"^(?:по|до|через|около|звонок)\b", place, re.I):
            part = "country" if expected == ("country",) else "city"
            values[part] = place
    return values


def background_values(text, expected):
    values = {}
    age = AGE.search(text)
    at_start = AGE_START.match(text)
    number = at_start["value"] if at_start else None
    if age:
        number = age["prefix"] or age["suffix"]
    if number and 0 < Decimal(number.replace(",", ".")) <= 125:
        values["age"] = number
    remaining = AGE.sub("", text)
    if not age and at_start:
        remaining = text[at_start.end():]

    if specialty := SPECIALTY_LABEL.search(remaining):
        following = EDUCATION_LABEL.search(remaining, specialty.end())
        end = following.start() if following else len(remaining)
        value = answer_text(remaining[specialty.end():end])
        if short_answer(value):
            values["specialty"] = value
        remaining = f"{remaining[:specialty.start()]} {remaining[end:]}"
    if education := EDUCATION.search(remaining):
        values["education"] = education[0]
        trailing = answer_text(remaining[education.end():])
        if trailing and short_answer(trailing) and "specialty" not in values:
            values["specialty"] = trailing
    elif label := EDUCATION_LABEL.search(remaining):
        value = answer_text(remaining[label.end():])
        if short_answer(value):
            values["education"] = value
    else:
        remaining = answer_text(remaining)
        if short_answer(remaining):
            if SPECIALTY.search(remaining) or expected == ("specialty",):
                values["specialty"] = remaining
            elif expected == ("education",):
                values["education"] = remaining
    return values


def experience_values(text, expected):
    if NO_EXPERIENCE.search(text) or NEGATIVE.fullmatch(text) or text == "0":
        return {"no_experience": "Нет опыта"}
    values = {}
    details = re.sub(r"^(?:опыт(?: работы| в разработке ботов)?|стаж|проекты)\s*[:—–-]\s*", "", text, flags=re.I)
    if duration := DURATION.search(details):
        values["duration"] = duration[0]
        details = answer_text(f"{details[:duration.start()].rstrip()} {details[duration.end():].lstrip()}")
    if details and (
        BOT_WORK.search(details) and PROJECT.search(details)
        or expected == ("projects",) and (
            PROJECT.search(details) or LINK.match(details) or (BOT_WORK.search(details) and len(details.split()) > 1)
        )
    ):
        values["projects"] = details
    return values


def rate_values(text):
    values = {}
    labels = list(RATE_LABEL.finditer(text))
    if labels and not answer_text(text[:labels[0].start()]):
        ends = [match.start() for match in labels[1:]] + [len(text)]
        for match, end in zip(labels, ends):
            value = re.sub(r"\s+и$", "", answer_text(text[match.end():end]), flags=re.I)
            if valid_rate(value):
                key = "minimum" if match["label"].casefold().startswith(("миним", "минимум")) else "rate"
                values[key] = value
        return values
    pieces = re.split(r"\s*/\s*(?=\d)", text, maxsplit=1)
    if all(valid_rate(piece) for piece in pieces):
        return dict(zip(("rate", "minimum"), pieces))
    return values


def valid_rate(text):
    if RATE_DISCUSS.fullmatch(text):
        return True
    return bool(RATE_AMOUNT.fullmatch(text) and re.search(r"[1-9]", text))


def parse_answer(number, text, expected=(), *, explicit=False):
    text = answer_text(text)
    if not text or FILLER.fullmatch(text):
        return {}
    if number == 1:
        name = re.sub(rf"^(?:{NAME})\s*", "", text, flags=re.I)
        if short_answer(name) and not NEGATIVE.fullmatch(name) and len(name.split()) <= 4 and (
            name != text or all(word[0].isupper() for word in name.split()) or explicit and " " not in name
        ):
            return {"name": name}
    elif number == 2:
        return location_values(text, expected)
    elif number == 3:
        return background_values(text, expected)
    elif number == 4:
        hobby = re.sub(rf"^(?:{HOBBY})\s*[:—–-]?\s*", "", text, flags=re.I)
        if re.search(r"[^\W\d_]", hobby) and not OFF_TOPIC.search(hobby):
            if explicit or hobby != text or NEGATIVE.fullmatch(hobby) or short_answer(hobby) or "," in hobby:
                return {"hobby": hobby}
    elif number == 5:
        return experience_values(text, expected)
    elif number == 6:
        return rate_values(text)
    elif number == 7:
        links = [match[0].rstrip(".,;!?)]") for match in LINK.finditer(text)]
        if links:
            return {"portfolio": ", ".join(dict.fromkeys(links))}
        if NO_LINK.search(text) or NEGATIVE.fullmatch(text):
            return {"portfolio": text}
    return {}


def infer_field(text, focus):
    if NO_LINK.search(text) or LINK.match(text):
        return 7
    if RATE_DISCUSS.fullmatch(text) or (
        RATE_AMOUNT.fullmatch(text) and re.search(r"[₽$€/]|руб|\b(?:rub|byn|usd|eur)\b|в час", text, re.I)
    ):
        return 6
    if NO_EXPERIENCE.search(text) or BOT_WORK.search(text) and (PROJECT.search(text) or DURATION.search(text)):
        return 5
    if COUNTRY.search(text) or TIMEZONE.search(text):
        return 2
    if (AGE.search(text) and not (focus == 5 and DURATION.fullmatch(text))) or EDUCATION.search(text):
        return 3
    if SPECIALTY.search(text) and focus == 3:
        return 3
    if re.match(rf"^(?:{HOBBY})\b", text, re.I):
        return 4
    return focus
