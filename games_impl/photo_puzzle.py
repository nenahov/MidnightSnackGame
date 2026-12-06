from domain.person import Person
from domain.state_condition import StateCondition
from games_impl.story_action import story_action as _action

KITCHEN = "Кухня"
LOCK = "Кодовый замок"
BOX = "Коробка с десертом"
MOM = "Встреча в коридоре"
MAX_ATTEMPTS = 2
SYMBOLS = ("🌙 Луна", "⭐ Звезда", "☀️ Солнце", "☁️ Облако")
PHOTO_ORDER = (2, 0, 3, 1)
BREAKFAST_HINT = "На обороте записки рисунок: синяя папина кружка и зелёная кружка Софии рядом у окна."
BOX_LABEL = f"На коробке записка: «Папе на утро». Внутри — шоколадный десерт.\n\n{BREAKFAST_HINT}"
MOM_PROMPT = "Замок громко запищал. В коридоре зажёгся свет: «София, это ты?» Мама ждёт ответа."


def _code(person: Person) -> str:
    return next((item[5:] for item in person.inventory if item.startswith("code=")), "")


def _photo_clue(person: Person) -> str:
    code = _code(person)
    lines = [f"{SYMBOLS[index]}: {code[index]}" for index in PHOTO_ORDER]
    return "На обороте старой фотографии есть четыре пометки:\n" + "\n".join(lines)


def lock_prompt(person: Person) -> str:
    symbols = " → ".join(SYMBOLS)
    attempts_left = MAX_ATTEMPTS - person.story.code_attempts
    digits = " ".join(person.story.code_entry.ljust(len(SYMBOLS), "·"))
    return (
        f"Над клавишами нарисовано: {symbols}.\n"
        "На замке — значок колокольчика. После двух ошибок он подаст громкий сигнал.\n"
        f"Осталось попыток: {attempts_left}.\nВвод: {digits}"
    )


def puzzle_scene(person: Person) -> str:
    if person.location == LOCK:
        return lock_prompt(person)
    if person.location == BOX:
        if "ateSecretDessert" in person.inventory:
            return f"В открытой коробке осталась только записка «Папе на утро».\n\n{BREAKFAST_HINT}"
        return BOX_LABEL
    if person.location == MOM:
        return MOM_PROMPT
    return ""


def _clear_code(person: Person) -> None:
    person.story.code_entry = ""


def _submit_code(person: Person) -> None:
    guess = person.story.code_entry
    _clear_code(person)
    if guess == _code(person):
        person.inventory.update({"boxUnlocked", "boxOpen"})
        person.location = BOX
    else:
        person.story.code_attempts += 1
        if person.story.code_attempts == MAX_ATTEMPTS:
            person.location = MOM


def _submit_result(person: Person) -> str:
    if person.location == BOX:
        return f"Замок тихо щёлкнул. {BOX_LABEL}"
    if person.location == MOM:
        return MOM_PROMPT
    return "Неверный код. Замок коротко мигнул.\n\n" + lock_prompt(person)


def _end_honestly(person: Person) -> None:
    person.story.ending = "honest"


def _end_caught(person: Person) -> None:
    person.story.ending = "caught"


def _type_digit(digit: str):
    def type_digit(person: Person) -> None:
        person.story.code_entry += digit

    return type_digit


def puzzle_actions() -> list[StateCondition]:
    actions = [
        _action(
            7, "inspectPhoto", "Перевернуть фото 🖼️", None, _photo_clue, requires=("picture",),
            predicate=lambda p: len(_code(p)) == len(SYMBOLS)
                                and p.location in {"Комната", "Коридор", KITCHEN, LOCK, BOX},
            consumes_turn=False,
        ),
        _action(
            7, "inspectBox", "Осмотреть коробку 🔒", KITCHEN, lock_prompt,
            requires=("kitchenLight",), excludes=("boxUnlocked",), move=LOCK,
            predicate=lambda p: len(_code(p)) == len(SYMBOLS) and p.story.code_attempts < MAX_ATTEMPTS,
        ),
        _action(
            7, "reopenBox", "Заглянуть в коробку", KITCHEN, puzzle_scene,
            requires=("kitchenLight", "boxUnlocked"), move=BOX, add=("boxOpen",),
        ),
        _action(
            8, "submitBoxCode", "Проверить код", LOCK, _submit_result,
            predicate=lambda p: len(p.story.code_entry) == len(SYMBOLS), effect=_submit_code,
        ),
        _action(
            8, "resetBoxCode", "Очистить ввод", LOCK, lock_prompt,
            predicate=lambda p: bool(p.story.code_entry), effect=_clear_code,
        ),
        _action(
            10, "leaveLock", "Отойти от коробки", LOCK, "София снова у холодильника.",
            move=KITCHEN, effect=_clear_code,
        ),
        _action(
            6, "eatSecretDessert", "Съесть подписанный десерт 🍫", BOX,
            "Очень вкусно… но теперь понятно, кому достанется только записка.",
            excludes=("ateSecretDessert",), add=("ateSecretDessert", "fed"),
        ),
        _action(
            10, "closeBox", "Закрыть коробку", BOX,
            "София закрыла коробку и вернулась к холодильнику.", move=KITCHEN, remove=("boxOpen",),
        ),
        _action(
            10, "leaveBoxOpen", "Отойти, не закрывая коробку", BOX,
            "София отошла, оставив коробку открытой.", move=KITCHEN,
        ),
        _action(
            1, "tellMom", "Признаться и помочь убрать", MOM, "",
            remove=("fridge", "kitchenLight", "corridorLight", "boxOpen"), effect=_end_honestly,
        ),
        _action(2, "hideFromMom", "Пробежать мимо и спрятаться", MOM, "", effect=_end_caught),
    ]
    for index, digit in enumerate("1234567890"):
        order = 2 + index // 3
        actions.append(_action(
            order, f"boxDigit{digit}", digit, LOCK, lock_prompt,
            predicate=lambda p: len(p.story.code_entry) < len(SYMBOLS), effect=_type_digit(digit),
        ))
    return actions
