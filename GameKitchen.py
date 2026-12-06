import asyncio
import logging
import os
from contextlib import closing
from pathlib import Path
from typing import Optional
from weakref import WeakValueDictionary

from aiogram import Bot, Dispatcher, types
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandStart

from domain.abstract_game import AbstractGame
from domain.person import Person
from games_impl.kitchen_game import KitchenGame
from session_store import SessionKey, SessionStore

PROJECT_DIR = Path(__file__).resolve().parent
logger = logging.getLogger(__name__)
dp = Dispatcher()
game: AbstractGame = KitchenGame()
session_locks: WeakValueDictionary[SessionKey, asyncio.Lock] = WeakValueDictionary()


def player_key(message: types.Message) -> Optional[SessionKey]:
    if message.from_user is None or message.sender_chat is not None:
        return None
    return message.chat.id, message.from_user.id


def get_markup(person: Person) -> Optional[types.InlineKeyboardMarkup]:
    rows = {}
    for action in sorted(game.get_conditions_for_person(person), key=lambda condition: condition.order):
        rows.setdefault(action.order, []).append(
            types.InlineKeyboardButton(text=action.name, callback_data=action.id)
        )
    return types.InlineKeyboardMarkup(inline_keyboard=list(rows.values())) if rows else None


async def remove_menu(message: types.Message, menu_id: Optional[int]) -> None:
    if menu_id is None:
        return
    try:
        await message.bot.edit_message_reply_markup(
            chat_id=message.chat.id, message_id=menu_id, reply_markup=None,
        )
    except TelegramAPIError as exc:
        # An inaccessible keyboard is still invalid in the session store.
        logger.warning("Не удалось убрать клавиатуру сообщения %s: %s", menu_id, exc)


async def send_scene(
        message: types.Message,
        store: SessionStore,
        key: SessionKey,
        person: Person,
        text: str,
        previous_menu_id: Optional[int],
        image: Optional[str] = None,
) -> None:
    # Keep the new state even if Telegram fails to send the next scene. /help can reopen it.
    store.save(key, person)
    await remove_menu(message, previous_menu_id)
    markup = get_markup(person)
    if image is not None:
        sent = await message.answer_photo(
            caption=text, photo=types.FSInputFile(PROJECT_DIR / image), reply_markup=markup,
        )
    else:
        sent = await message.answer(text=text, reply_markup=markup)
    if markup is not None:
        store.save(key, person, menu_message_id=sent.message_id)


@dp.message(CommandStart())
async def send_welcome(message: types.Message, store: SessionStore) -> None:
    key = player_key(message)
    if key is None:
        return
    async with session_locks.setdefault(key, asyncio.Lock()):
        previous = store.get(key)
        await send_scene(
            message, store, key, game.create_person(),
            "Ой, я проснулась в своей комнате от жуткого голода. Мне срочно нужно поесть!",
            previous.menu_message_id if previous else None,
        )


@dp.message(Command(commands=["about", "help"]))
async def send_help(message: types.Message, store: SessionStore) -> None:
    key = player_key(message)
    if key is None:
        return
    async with session_locks.setdefault(key, asyncio.Lock()):
        session = store.get(key)
        person = session.person if session else game.create_person()
        text = game.check_game_end(person)
        if not text:
            text = (
                f'Вы управляете персонажем «{person.name}». Сейчас вы в локации «{person.location}». '
                f'Цель: {person.goal}.'
            )
            scene = game.describe_scene(person)
            if scene:
                text += f"\n\n{scene}"
            text += game.get_person_inventory_description(person)
        await send_scene(message, store, key, person, text, session.menu_message_id if session else None)


@dp.callback_query()
async def handle_query(call: types.CallbackQuery, store: SessionStore) -> None:
    message = call.message
    if not isinstance(message, types.Message) or call.data is None:
        await call.answer("Это меню больше не доступно. Откройте /help.")
        return
    key = message.chat.id, call.from_user.id
    # One handler at a time may read, change and publish this player's state.
    async with session_locks.setdefault(key, asyncio.Lock()):
        session = store.get(key)
        if session is None or session.menu_message_id != message.message_id:
            await call.answer("Это не ваше активное меню. Откройте /help.")
            return
        person = session.person
        if game.check_game_end(person):
            await call.answer("Игра уже окончена. Начните заново: /start.")
            return
        action = game.get_condition_by_id(call.data, person)
        if action is None:
            await call.answer("Это действие недоступно. Откройте /help.")
            return

        await call.answer()
        text = game.apply_action(person, action)
        end_text = game.check_game_end(person)
        await send_scene(
            message, store, key, person, end_text or text, session.menu_message_id,
            image=None if end_text else action.img,
        )


@dp.message()
async def show_private_status(message: types.Message, store: SessionStore) -> None:
    if message.chat.type == ChatType.PRIVATE:
        await send_help(message, store)


async def main() -> None:
    from my_keys import API_TOKEN

    action_ids = [action.id for action in game.get_all_conditions()]
    if len(action_ids) != len(set(action_ids)):
        raise ValueError("Есть повторяющиеся id у игровых действий")
    db_path = Path(os.environ.get("MIDNIGHT_SNACK_DB", PROJECT_DIR / "midnight_snack.db"))
    with closing(SessionStore(db_path)) as store:
        await dp.start_polling(Bot(token=API_TOKEN), store=store)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
