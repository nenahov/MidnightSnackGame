from domain.person import Person
from domain.state_condition import StateCondition
from games_impl.photo_puzzle import BOX, KITCHEN, LOCK
from games_impl.story_action import story_action

TEA_ENCOUNTER = "На кухне с мамой"
KETTLE_TURN = 3
CLEAR_TURN = 5
SAFE_LOCATIONS = {"Комната", "Коридор"}
KITCHEN_LOCATIONS = {KITCHEN, LOCK, BOX}

OPENING_CLUE = (
    "Щёлкнул чайник, а из гостиной слышен шелест страниц. "
    "Мама вернётся за чаем через три хода. Если на кухне загорится свет, она может прийти раньше."
)
LIGHT_CLUE = "Из гостиной слышно: «На кухне свет?» Мама закрыла книгу и пошла проверить."
KETTLE_CLUE = "Чайник зашипел. Слышно, как мама ставит кружку на кухонный стол."
CLEAR_CLUE = "Шаги затихли в гостиной. Мама унесла чай — кухня снова свободна."
ENCOUNTER_TEXT = "Мама заметила Софию у холодильника: «Не спится?» Рядом уже стоит чайник."


def _mom_in_kitchen(person: Person) -> bool:
    turn = person.story.tea_turn
    if turn is None:
        return False
    return turn < CLEAR_TURN and (turn >= KETTLE_TURN or person.story.tea_light_noticed)


def tea_status(person: Person) -> str:
    turn = person.story.tea_turn
    if turn is None:
        return ""
    if person.location == TEA_ENCOUNTER:
        return ENCOUNTER_TEXT
    if person.location not in SAFE_LOCATIONS | KITCHEN_LOCATIONS:
        return ""
    if turn >= CLEAR_TURN:
        return CLEAR_CLUE
    if _mom_in_kitchen(person):
        return "Мама сейчас на кухне. Ходов до её ухода: " + str(CLEAR_TURN - turn) + "."
    if turn == 0:
        return OPENING_CLUE
    return f"Из гостиной ещё слышен шелест страниц. Ходов до кипения: {KETTLE_TURN - turn}."


def advance_tea(person: Person) -> str:
    """Advance the routine one physical action, then check for an encounter."""
    turn = person.story.tea_turn
    if turn is None or turn >= CLEAR_TURN or person.location == TEA_ENCOUNTER or person.story.ending:
        return ""

    turn += 1
    person.story.tea_turn = turn
    event = ""
    if turn < KETTLE_TURN and "kitchenLight" in person.inventory and not person.story.tea_light_noticed:
        person.story.tea_light_noticed = True
        event = LIGHT_CLUE
    elif turn == KETTLE_TURN:
        event = KETTLE_CLUE
    elif turn == CLEAR_TURN:
        event = CLEAR_CLUE

    if person.location in KITCHEN_LOCATIONS and _mom_in_kitchen(person):
        person.location = TEA_ENCOUNTER
        return "\n\n".join(filter(None, (event, ENCOUNTER_TEXT)))
    return event


def _start_tea(person: Person) -> None:
    person.story.tea_turn = 0


def _have_tea(person: Person) -> None:
    person.story.ending = "teaTogether"


def _get_caught(person: Person) -> None:
    person.story.ending = "teaCaught"


def _can_wait(person: Person) -> bool:
    turn = person.story.tea_turn
    return person.location in SAFE_LOCATIONS and turn is not None and turn < CLEAR_TURN


def tea_actions() -> list[StateCondition]:
    tidy_up = ("fridge", "kitchenLight", "corridorLight", "boxOpen")
    return [
        story_action(
            4, "startTeaRoutine", "Прислушаться за дверью 👂", "Комната", tea_status,
            excludes=("fed",), predicate=lambda p: p.story.tea_turn is None, effect=_start_tea,
            consumes_turn=False,
        ),
        story_action(
            4, "listenToTea", "Прислушаться 👂", None, tea_status,
            predicate=lambda p: p.story.tea_turn is not None and p.location in SAFE_LOCATIONS,
            consumes_turn=False,
        ),
        story_action(
            4, "waitForTea", "Переждать один ход", None, "София выждала немного.",
            predicate=_can_wait,
        ),
        story_action(
            6, "bringMomCup", "Выйти к маме со своей кружкой ☕", "Коридор", "",
            requires=("sofiaCup",), predicate=_mom_in_kitchen, move=TEA_ENCOUNTER, add=("fed",),
            remove=tidy_up, effect=_have_tea,
        ),
        story_action(
            1, "offerMomTea", "Предложить выпить чаю вместе ☕", TEA_ENCOUNTER, "",
            add=("fed",), remove=tidy_up, effect=_have_tea,
        ),
        story_action(
            2, "sneakPastMomTea", "Сделать вид, что просто проходила", TEA_ENCOUNTER, "",
            effect=_get_caught,
        ),
    ]
