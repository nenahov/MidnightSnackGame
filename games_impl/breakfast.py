from domain.person import Person
from domain.state_condition import StateCondition
from games_impl.photo_puzzle import KITCHEN
from games_impl.story_action import story_action


def breakfast_epilogue(person: Person) -> str:
    if "breakfastPlanned" not in person.inventory:
        return ""
    if "breakfastCup" not in person.inventory:
        return "🌤 Не до завтрака\nУ окна осталась одна кружка. София решила позвать папу в другой раз."
    if "ateSecretDessert" in person.inventory:
        return (
            "🌤 Папа понял намёк\nПапа заметил вторую кружку. Вместо десерта он приготовил тосты "
            "и оставил записку: «Жду тебя у окна»."
        )
    if "boxOpen" in person.inventory:
        return (
            "🌤 Папа понял намёк\nПапа закрыл коробку, но оставил обе кружки на столе. "
            "У зелёной он положил записку: «Попьём чаю, когда проснёшься»."
        )
    return (
        "🌤 Завтрак на двоих\nПапа увидел зелёную кружку рядом со своей. "
        "Когда София пришла, чай уже был разлит, а десерт разделён пополам."
    )


def breakfast_actions() -> list[StateCondition]:
    return [
        story_action(
            2, "takeSofiaCup", "Взять свою зелёную кружку ☕", "Комната",
            "София взяла с тумбочки свою зелёную кружку со звездой.",
            excludes=("sofiaCup", "breakfastCup"), add=("sofiaCup",),
        ),
        story_action(
            6, "leaveBreakfastCup", "Поставить свою кружку рядом с папиной ☕", KITCHEN,
            "София поставила зелёную кружку рядом с синей. Совсем как на рисунке.",
            requires=("boxUnlocked", "kitchenLight", "sofiaCup"),
            add=("breakfastPlanned", "breakfastCup"), remove=("sofiaCup",),
        ),
        story_action(
            6, "takeBreakfastCupBack", "Забрать свою кружку со стола", KITCHEN,
            "София убрала свою кружку. У окна снова стоит только папина.",
            requires=("breakfastCup", "kitchenLight"), add=("sofiaCup",), remove=("breakfastCup",),
        ),
    ]
