import random
from typing import Optional

from domain.abstract_game import AbstractGame
from domain.person import Person
from domain.state_condition import StateCondition
from games_impl.breakfast import breakfast_actions, breakfast_epilogue
from games_impl.photo_puzzle import puzzle_actions, puzzle_scene
from games_impl.tea_routine import CLEAR_TURN, advance_tea, tea_actions, tea_status

PHOTO_FOUND = "София нашла старый снимок кота у холодильника. На обороте что-то написано."
ENDING_TEXTS = {
    "quiet": "🌙 Тихий перекус\nСофия утолила голод и вернулась в постель. Ночью никто не проснулся.",
    "keeper": "🔐 Хранительница секрета\nСофия разгадала код, но оставила папин десерт на утро.",
    "dessert": "🍫 Особый десерт\nНочью всё обошлось, но утром папа заметил пустую коробку.",
    "honest": "🤝 Честный разговор\nСофия рассказала, почему встала ночью. Они с мамой перекусили и убрали за собой.",
    "caught": "💡 Попалась\nСофия попробовала проскользнуть в комнату, но мама уже стояла в коридоре.",
    "teaQuiet": "🌙 Успела между глотками\nСофия дождалась, когда кухня освободится, тихо перекусила и вернулась в постель.",
    "teaTogether": "☕ Чай на двоих\nВместо того чтобы прятаться, София села с мамой за стол. Они поделили тост и заварили чай.",
    "teaCaught": "💡 Кто оставил свет?\nСофия сделала вид, что просто проходила. Мама улыбнулась и проводила её в комнату.",
}


class KitchenGame(AbstractGame):

    def create_person(self) -> Person:
        person = Person('София', 'Женский', {'София'}, 100, 'Утолить голод', 'Комната')
        if random.randint(0, 100) <= 20:
            # С вероятностью 20% включим свет в коридоре
            person.inventory.add('corridorLight')

        if random.randint(0, 100) <= 50:
            # С вероятностью 50% оставляем фото либо в коридоре, либо на кухне
            person.inventory.add('pictureInCorridor')
        else:
            person.inventory.add('pictureInKitchen')

        # Случайный шифр из 4 неповторяющихся цифр
        digits = random.sample(range(10), 4)
        # Преобразуем список цифр в строку
        code = ''.join(map(str, digits))
        person.inventory.add('code=' + code)
        return person

    def get_all_conditions(self) -> list[StateCondition]:
        return game_conditions

    def apply_action(self, person: Person, action: StateCondition) -> str:
        text = super().apply_action(person, action)
        if not action.consumes_turn:
            return text
        event = advance_tea(person)
        return "\n\n".join(filter(None, (text, event)))

    def describe_scene(self, person: Person) -> str:
        return "\n\n".join(filter(None, (puzzle_scene(person), tea_status(person))))

    def check_game_end(self, person: Person) -> Optional[str]:
        ending = person.story.ending
        if ending is None:
            if person.health <= 0:
                return "Игра окончена."
            if "end" not in person.inventory:
                return None
            if "ateSecretDessert" in person.inventory:
                ending = "dessert"
            elif "boxUnlocked" in person.inventory and "boxOpen" not in person.inventory:
                ending = "keeper"
            elif person.story.tea_turn == CLEAR_TURN:
                ending = "teaQuiet"
            else:
                ending = "quiet"

        paragraphs = [ENDING_TEXTS[ending]]
        if person.inventory.intersection({"corridorLight", "kitchenLight"}):
            paragraphs.append("Ты забыла выключить свет!")
        if "fridge" in person.inventory:
            paragraphs.append("Ты забыла закрыть холодильник! Утром это заметят.")
        if "boxOpen" in person.inventory:
            paragraphs.append("Коробка с десертом осталась открытой.")
        if ending in {"quiet", "keeper", "dessert", "teaQuiet"}:
            morning = breakfast_epilogue(person)
            if morning:
                paragraphs.append(morning)
        paragraphs.append("Игра окончена." if ending in {"caught", "teaCaught"} else "Игра окончена 🏆")
        return "\n\n".join(paragraphs)

    def get_person_inventory_description(self, person: Person) -> str:
        # В person.inventory лежат признаки и предметы
        # Если в inventory_descriptions есть описание, то в результирующей строке вставляется описание
        # А иначе ничего не добавляем
        res = ''
        for item in inventory_descriptions:
            if item in person.inventory:
                res += f'{inventory_descriptions[item]}\n'
        if res != '':
            res = '\n\nЧто есть на текущий момент:\n' + res
        return res


inventory_descriptions = {'shoes': '🩰 Тапочки',
                          'picture': '🖼️ Фото',
                          'sofiaCup': '☕ Зелёная кружка Софии',
                          'breakfastCup': '☕ Две кружки стоят рядом у окна',
                          'cheese': '🧀 Сыр',
                          'meat': '🍖 Кусок мяса',
                          'cake': '🍪 Пирожное',
                          'fed': '😋 София перекусила',
                          'boxOpen': '🎁 Коробка с десертом открыта',
                          'corridorLight': '💡 Включен свет в коридоре',
                          'kitchenLight': '💡 Включен свет на кухне',
                          'fridge': '❄️ Открыт холодильник'
                          }

game_conditions = [
    # Комната
    StateCondition(1, 'shoesOn', 'Надеть тапочки 🩰', 'Комната', set(), set(), {'shoes'},
                   '', {'shoes'}, set(), 'В тапочках тепло и уютно!\nМожно идти дальше'),

    StateCondition(1, 'shoesOff', 'Снять тапочки 🩰', 'Комната', set(), {'shoes'}, set(),
                   '', set(), {'shoes'}, 'Тапочки долой!'),

    StateCondition(10, 'corridor->room', 'Зайти в комнату 🚪', 'Коридор', set(), set(), set(),
                   'Комната', set(), set(), 'Теперь я в своей комнате'),

    StateCondition(10, 'room->corridorLightOn', 'Выйти в коридор 🚪', 'Комната', set(), set(), {'corridorLight'},
                   'Коридор', set(), set(), 'Теперь я в коридоре и тут очень темно 👀'),

    StateCondition(10, 'room->corridorLightOff', 'Выйти в коридор 🚪', 'Комната', set(), {'corridorLight'}, set(),
                   'Коридор', set(), set(), 'Теперь я в коридоре и тут кто-то забыл выключить свет 💡'),

    # лечь на кровать после перекуса
    StateCondition(3, 'sleep', 'Поспать на кровати 🛌', 'Комната', set(), {'fed'}, {'shoes'},
                   'Сновидения', set(), set(), 'Теперь я сытый и можно поспать! 😴'),

    # Лежать и видеть сны
    StateCondition(2, 'sleep1', 'Видеть сны 💤', 'Сновидения', {'ateCheese', 'ateCake', 'picture'}, set(), {'ateMeat'},
                   '', set(), set(), 'Снится замечательный сон! 😇'),

    StateCondition(2, 'sleep2', 'Видеть сны 💤', 'Сновидения', set(), {'ateMeat'}, set(),
                   '', set(), set(), 'Снится кошмар! 👹👻😓'),

    StateCondition(10, 'wakeUp', 'Проснуться ⏰', 'Сновидения', set(), set(), set(),
                   'Комната', {'end'}, set(), 'Проснулся в своей комнате ☀️'),

    # Коридор
    StateCondition(5, 'corridorLightOn', 'Включить свет в коридоре💡', 'Коридор', set(), set(), {'corridorLight'},
                   '', {'corridorLight'}, set(), 'Теперь светлее 💡. Можно идти дальше.'),

    StateCondition(5, 'corridorLightOff', 'Выключить свет в коридоре', 'Коридор', set(), {'corridorLight'}, set(),
                   '', set(), {'corridorLight'}, 'Опять темно 👀'),

    StateCondition(3, 'corridorLookAround', 'Осмотреться 👀', 'Коридор', set(), {'corridorLight'},
                   {'corridorLookAround'}, '', {'corridorLookAround'}, set(), 'Пока светло - осмотрелись в коридоре',
                   consumes_turn=False),

    StateCondition(3, 'corridorFindPicture', 'Поднять листочек 🖼️', 'Коридор', set(),
                   {'pictureInCorridor', 'corridorLight', 'corridorLookAround'},
                   {'picture'}, '', {'picture'}, set(), PHOTO_FOUND, '1.png'),

    StateCondition(5, 'kitchenLightOn', 'Включить свет на кухне 💡', 'Коридор', set(), set(), {'kitchenLight'},
                   '', {'kitchenLight'}, set(), 'Теперь на кухне светло 💡'),

    StateCondition(5, 'kitchenLightOff', 'Выключить свет на кухне', 'Коридор', set(), {'kitchenLight'}, set(),
                   '', set(), {'kitchenLight'}, 'На кухне темно'),

    StateCondition(10, 'corridor->kitchenLightOff', 'Зайти на кухню 🚪', 'Коридор', set(), set(), {'kitchenLight'},
                   'Кухня', set(), set(), 'Кухня! Тут темно. Где же этот холодильник?!'),

    StateCondition(10, 'corridor->kitchenLightOn', 'Зайти на кухню 🚪', 'Коридор', set(), {'kitchenLight'}, set(),
                   'Кухня', set(), set(), 'Кухня! Вот и холодильник! Можно и перекусить 🤤'),

    # Кухня

    # открыть холодильник
    StateCondition(3, 'openFridge', 'Открыть холодильник ❄️', 'Кухня', set(), {'kitchenLight'}, {'fridge'},
                   '', {'fridge'}, set(), 'Посмотрим, что тут есть вкусненького?! 🤤'),
    # Взять из холодильника сыр
    StateCondition(1, 'takeCheese', 'Сыр! 🧀', 'Кухня', set(), {'fridge'}, {'cheese'},
                   '', {'cheese'}, set(), 'Взяли сыр 🧀'),
    # кусок мяса
    StateCondition(1, 'takeMeat', 'Кусок мяса! 🍖', 'Кухня', set(), {'fridge'}, {'meat'},
                   '', {'meat'}, set(), 'Взяли кусок мяса! 🍖'),
    # Пирожное
    StateCondition(1, 'takeCake', 'Пирожное! 🍪', 'Кухня', set(), {'fridge'}, {'cake'},
                   '', {'cake'}, set(), 'Взяли пирожное! 🍪'),
    # закрыть холодильник
    StateCondition(3, 'closeFridge', 'Закрыть холодильник ❄️', 'Кухня', set(), {'fridge'}, set(),
                   '', set(), {'fridge'}, 'Итак, я посреди кухни. Что делаем дальше?'),

    StateCondition(3, 'kitchenLookAround', 'Осмотреться 👀', 'Кухня', set(), {'kitchenLight'},
                   {'kitchenLookAround'}, '', {'kitchenLookAround'}, set(), 'Пока светло - осмотрелись на кухне',
                   consumes_turn=False),

    StateCondition(3, 'kitchenFindPicture', 'Поднять листочек 🖼️', 'Кухня', set(),
                   {'pictureInKitchen', 'kitchenLight', 'kitchenLookAround'}, {'picture'}, '', {'picture'}, set(),
                   PHOTO_FOUND, '1.png'),

    # из кухни в коридор
    StateCondition(10, 'kitchen->corridorLightOn', 'Выйти в коридор 🚪', 'Кухня', set(), set(), {'corridorLight'},
                   'Коридор', set(), set(), 'Теперь я в коридоре и тут очень темно 👀'),

    StateCondition(10, 'kitchen->corridorLightOff', 'Выйти в коридор 🚪', 'Кухня', set(), {'corridorLight'}, set(),
                   'Коридор', set(), set(), 'Теперь я в коридоре и тут светло 💡'),
    *puzzle_actions(),
    *tea_actions(),
    *breakfast_actions(),
]

for location in ("Комната", "Кухня"):
    for item, name, eaten in (
            ("cheese", "сыр 🧀", "ateCheese"),
            ("meat", "кусок мяса 🍖", "ateMeat"),
            ("cake", "пирожное 🍪", "ateCake"),
    ):
        game_conditions.append(StateCondition(
            2, f"eat{item.capitalize()}" + ("InRoom" if location == "Комната" else ""),
            f"Съесть {name}", location, set(), {item}, {"fed"}, "", {"fed", eaten}, {item},
            "Теперь София сыта. Можно возвращаться в постель.",
        ))
