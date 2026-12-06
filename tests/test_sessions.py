import asyncio
import itertools
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from aiogram import types

from GameKitchen import game, handle_query, send_help, send_welcome, show_private_status
from domain.person import Person
from session_store import SessionStore


class SessionTests(unittest.IsolatedAsyncioTestCase):
    chat_id = -100123
    user_id = 101
    key = chat_id, user_id

    def setUp(self):
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.path = Path(path)
        self.addCleanup(self.path.unlink, missing_ok=True)
        self.store = self.open_store()
        self.message_ids = itertools.count(1000)
        self.bot = SimpleNamespace(edit_message_reply_markup=AsyncMock())
        creator = patch.object(game, "create_person", side_effect=lambda: self.new_person())
        creator.start()
        self.addCleanup(creator.stop)

    def open_store(self):
        store = SessionStore(self.path)
        self.addCleanup(store.close)
        return store

    @staticmethod
    def new_person():
        return Person("София", "Женский", {"София", "pictureInKitchen", "code=6047"},
                      100, "Утолить голод", "Комната")

    def message(self, message_id=1, user_id=user_id):
        message = Mock(spec=types.Message)
        message.message_id = message_id
        message.chat = SimpleNamespace(id=self.chat_id, type="group")
        message.from_user = SimpleNamespace(id=user_id)
        message.sender_chat = None
        message.bot = self.bot

        def send(**_):
            return SimpleNamespace(message_id=next(self.message_ids))

        message.answer = AsyncMock(side_effect=send)
        message.answer_photo = AsyncMock(side_effect=send)
        return message

    def callback(self, menu_id, action, user_id=user_id):
        return SimpleNamespace(
            message=self.message(message_id=menu_id),
            from_user=SimpleNamespace(id=user_id),
            data=action,
            answer=AsyncMock(),
        )

    async def click(self, action):
        session = self.store.get(self.key)
        call = self.callback(session.menu_message_id, action)
        await handle_query(call, self.store)
        call.answer.assert_awaited_once_with()
        return call.message

    async def test_recovers_state_and_active_menu_after_restart(self):
        await send_welcome(self.message(), self.store)
        await self.click("shoesOn")
        await self.click("room->corridorLightOn")
        before = self.store.get(self.key)
        self.store.close()
        self.store = self.open_store()
        after = self.store.get(self.key)
        self.assertEqual(vars(before.person), vars(after.person))
        self.assertEqual(before.menu_message_id, after.menu_message_id)
        await self.click("kitchenLightOn")
        self.assertIn("kitchenLight", self.store.get(self.key).person.inventory)

    async def test_help_replaces_exact_menu_and_old_button_does_nothing(self):
        await send_welcome(self.message(), self.store)
        old_menu = self.store.get(self.key).menu_message_id
        help_message = self.message(message_id=old_menu + 100)
        await send_help(help_message, self.store)
        self.bot.edit_message_reply_markup.assert_awaited_once_with(
            chat_id=self.chat_id, message_id=old_menu, reply_markup=None,
        )
        new_menu = self.store.get(self.key).menu_message_id
        self.assertNotEqual(old_menu, new_menu)

        stale = self.callback(old_menu, "shoesOn")
        await handle_query(stale, self.store)
        stale.answer.assert_awaited_once()
        stale.message.answer.assert_not_awaited()
        self.assertNotIn("shoes", self.store.get(self.key).person.inventory)
        self.assertEqual(new_menu, self.store.get(self.key).menu_message_id)

    async def test_start_replaces_progress_and_old_menu(self):
        await send_welcome(self.message(), self.store)
        await self.click("shoesOn")
        old_menu = self.store.get(self.key).menu_message_id
        await send_welcome(self.message(), self.store)
        stale = self.callback(old_menu, "room->corridorLightOn")
        await handle_query(stale, self.store)
        session = self.store.get(self.key)
        self.assertEqual("Комната", session.person.location)
        self.assertNotIn("shoes", session.person.inventory)
        self.assertNotEqual(old_menu, session.menu_message_id)
        stale.message.answer.assert_not_awaited()

    async def test_two_group_players_cannot_use_each_others_menu(self):
        other_user = 102
        await send_welcome(self.message(), self.store)
        await send_welcome(self.message(user_id=other_user), self.store)
        other_menu = self.store.get((self.chat_id, other_user)).menu_message_id
        foreign = self.callback(other_menu, "shoesOn")
        await handle_query(foreign, self.store)
        foreign.answer.assert_awaited_once()
        foreign.message.answer.assert_not_awaited()
        self.bot.edit_message_reply_markup.assert_not_awaited()
        self.assertNotIn("shoes", self.store.get(self.key).person.inventory)
        self.assertNotIn("shoes", self.store.get((self.chat_id, other_user)).person.inventory)

        await self.click("shoesOn")
        self.assertIn("shoes", self.store.get(self.key).person.inventory)
        self.assertEqual(other_menu, self.store.get((self.chat_id, other_user)).menu_message_id)
        self.assertNotIn("shoes", self.store.get((self.chat_id, other_user)).person.inventory)

    async def test_ordinary_group_messages_do_not_start_games(self):
        message = self.message()
        await show_private_status(message, self.store)
        message.answer.assert_not_awaited()
        self.assertIsNone(self.store.get(self.key))

    async def test_competing_callbacks_from_same_menu_advance_only_once(self):
        await send_welcome(self.message(), self.store)
        menu_id = self.store.get(self.key).menu_message_id
        first = self.callback(menu_id, "shoesOn")
        second = self.callback(menu_id, "room->corridorLightOn")
        reached_ack = asyncio.Event()
        release_ack = asyncio.Event()

        async def hold_first():
            reached_ack.set()
            await release_ack.wait()

        first.answer.side_effect = hold_first
        task = asyncio.create_task(handle_query(first, self.store))
        await asyncio.wait_for(reached_ack.wait(), timeout=1)
        second_task = asyncio.create_task(handle_query(second, self.store))
        try:
            await asyncio.sleep(0)
            second.answer.assert_not_awaited()
        finally:
            release_ack.set()
            await asyncio.gather(task, second_task)
        session = self.store.get(self.key)
        self.assertIn("shoes", session.person.inventory)
        self.assertEqual("Комната", session.person.location)
        second.answer.assert_awaited_once()
        second.message.answer.assert_not_awaited()

    async def test_help_recovers_progress_after_failed_scene_delivery(self):
        await send_welcome(self.message(), self.store)
        old_menu = self.store.get(self.key).menu_message_id
        call = self.callback(old_menu, "room->corridorLightOn")
        call.message.answer.side_effect = RuntimeError("send failed")
        with self.assertRaisesRegex(RuntimeError, "send failed"):
            await handle_query(call, self.store)
        session = self.store.get(self.key)
        self.assertEqual("Коридор", session.person.location)
        self.assertIsNone(session.menu_message_id)

        help_message = self.message()
        await send_help(help_message, self.store)
        self.assertIn("Коридор", help_message.answer.call_args.kwargs["text"])
        self.assertIsNotNone(self.store.get(self.key).menu_message_id)

    async def test_clean_ending_has_no_menu_and_rejects_late_actions(self):
        await send_welcome(self.message(), self.store)
        for action in (
                "room->corridorLightOn", "kitchenLightOn", "corridor->kitchenLightOn",
                "openFridge", "takeCake", "eatCake", "closeFridge", "kitchen->corridorLightOn",
                "kitchenLightOff", "corridor->room", "sleep",
        ):
            await self.click(action)
        old_menu = self.store.get(self.key).menu_message_id
        final_message = await self.click("wakeUp")
        final_message.answer.assert_awaited_once()
        self.assertIn("Тихий перекус", final_message.answer.call_args.kwargs["text"])
        self.assertIsNone(final_message.answer.call_args.kwargs["reply_markup"])
        session = self.store.get(self.key)
        self.assertIsNone(session.menu_message_id)
        self.assertEqual([], game.get_conditions_for_person(session.person))
        self.assertIsNone(game.get_condition_by_id("shoesOn", session.person))

        # Also rejects a callback if a terminal session still has a recorded menu ID.
        self.store.save(self.key, session.person, menu_message_id=old_menu)
        stale = self.callback(old_menu, "shoesOn")
        await handle_query(stale, self.store)
        stale.answer.assert_awaited_once()
        stale.message.answer.assert_not_awaited()
        self.assertNotIn("shoes", self.store.get(self.key).person.inventory)

    async def test_ending_preserves_warnings_for_open_fridge_and_lights(self):
        await send_welcome(self.message(), self.store)
        for action in (
                "room->corridorLightOn", "kitchenLightOn", "corridor->kitchenLightOn",
                "openFridge", "takeCake", "eatCake", "kitchen->corridorLightOn", "corridor->room", "sleep",
        ):
            await self.click(action)
        final_message = await self.click("wakeUp")
        response = final_message.answer.call_args.kwargs
        self.assertIn("забыла выключить свет", response["text"])
        self.assertIn("забыла закрыть холодильник", response["text"])
        self.assertIsNone(response["reply_markup"])

    async def test_puzzle_menu_resumes_attempts_and_partial_code_after_restart(self):
        await send_welcome(self.message(), self.store)
        for action in (
                "room->corridorLightOn", "kitchenLightOn", "corridor->kitchenLightOn",
                "kitchenLookAround", "kitchenFindPicture", "inspectBox",
                "boxDigit1", "boxDigit2", "boxDigit3", "boxDigit4", "submitBoxCode",
                "boxDigit6", "boxDigit0",
        ):
            await self.click(action)
        self.store.close()
        self.store = self.open_store()
        help_message = self.message()
        await send_help(help_message, self.store)
        status = help_message.answer.call_args.kwargs["text"]
        self.assertIn("6 0 · ·", status)
        self.assertIn("Осталось попыток: 1", status)
        photo = await self.click("inspectPhoto")
        self.assertIn("🌙 Луна: 6", photo.answer.call_args.kwargs["text"])
        await self.click("boxDigit4")
        await self.click("boxDigit7")
        unlocked = await self.click("submitBoxCode")
        self.assertIn("Папе на утро", unlocked.answer.call_args.kwargs["text"])
        self.assertIn("boxUnlocked", self.store.get(self.key).person.inventory)

    async def test_tea_routine_retains_early_return_after_restart_and_help_is_free(self):
        await send_welcome(self.message(), self.store)
        for action in ("startTeaRoutine", "room->corridorLightOn", "kitchenLightOn"):
            await self.click(action)
        self.store.close()
        self.store = self.open_store()

        help_message = self.message()
        await send_help(help_message, self.store)
        self.assertIn("Ходов до её ухода: 3", help_message.answer.call_args.kwargs["text"])
        await self.click("listenToTea")
        story = self.store.get(self.key).person.story
        self.assertTrue(story.tea_light_noticed)
        self.assertEqual(2, story.tea_turn)

        await self.click("corridor->kitchenLightOn")
        final_message = await self.click("offerMomTea")
        self.assertIn("Чай на двоих", final_message.answer.call_args.kwargs["text"])
        self.assertIsNone(self.store.get(self.key).menu_message_id)

    async def test_breakfast_invitation_survives_restart_until_waking_up(self):
        await send_welcome(self.message(), self.store)
        for action in (
                "takeSofiaCup", "room->corridorLightOn", "kitchenLightOn", "corridor->kitchenLightOn",
                "inspectBox", "boxDigit6", "boxDigit0", "boxDigit4", "boxDigit7", "submitBoxCode",
                "closeBox", "leaveBreakfastCup",
        ):
            await self.click(action)
        self.store.close()
        self.store = self.open_store()

        for action in (
                "openFridge", "takeCake", "eatCake", "closeFridge", "kitchen->corridorLightOn",
                "kitchenLightOff", "corridor->room", "sleep",
        ):
            await self.click(action)
        final_message = await self.click("wakeUp")
        text = final_message.answer.call_args.kwargs["text"]
        self.assertIn("Хранительница секрета", text)
        self.assertIn("Завтрак на двоих", text)
