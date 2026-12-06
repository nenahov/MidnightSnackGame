import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from domain.person import Person, StoryProgress
from games_impl.kitchen_game import KitchenGame
from games_impl.photo_puzzle import BOX, LOCK, MOM
from session_store import SessionStore


class PhotoPuzzleTests(unittest.TestCase):
    def setUp(self):
        self.game = KitchenGame()
        self.person = Person("София", "Женский", {"code=0743", "pictureInKitchen"},
                             100, "Утолить голод", "Комната")

    def play(self, *action_ids):
        text = ""
        for action_id in action_ids:
            action = self.game.get_condition_by_id(action_id, self.person)
            self.assertIsNotNone(action, f"{action_id} is unavailable in {self.person.location}")
            text = self.game.apply_action(self.person, action)
        return text

    def go_to_kitchen(self):
        self.play("room->corridorLightOn", "kitchenLightOn", "corridor->kitchenLightOn")

    def enter(self, guess):
        return self.play(*(f"boxDigit{digit}" for digit in guess), "submitBoxCode")

    def return_to_bed(self):
        self.play("kitchen->corridorLightOn", "kitchenLightOff", "corridor->room", "sleep", "wakeUp")

    def test_both_photo_locations_give_consistent_clue_and_support_leading_zero(self):
        for photo_in_corridor in (False, True):
            with self.subTest(photo_in_corridor=photo_in_corridor):
                self.setUp()
                if photo_in_corridor:
                    self.person.inventory.remove("pictureInKitchen")
                    self.person.inventory.add("pictureInCorridor")
                    self.play("room->corridorLightOn", "corridorLightOn", "corridorLookAround",
                              "corridorFindPicture", "kitchenLightOn", "corridor->kitchenLightOn")
                else:
                    self.go_to_kitchen()
                    self.play("kitchenLookAround", "kitchenFindPicture")

                prompt = self.play("inspectBox")
                clue = self.play("inspectPhoto")
                order = prompt.splitlines()[0].removeprefix("Над клавишами нарисовано: ").removesuffix(".").split(" → ")
                digits = dict(line.split(": ") for line in clue.splitlines()[1:])
                self.assertNotEqual(list(digits), order)
                self.assertIn("После двух ошибок", prompt)
                self.assertEqual(self.person.location, LOCK)
                result = self.enter("".join(digits[symbol] for symbol in order))
                self.assertIn("Папе на утро", result)
                self.assertEqual(self.person.location, BOX)

    def test_abandoning_or_clear_input_does_not_refill_attempts(self):
        self.go_to_kitchen()
        self.play("inspectBox", "boxDigit0")
        self.assertIsNone(self.game.get_condition_by_id("submitBoxCode", self.person))
        self.play("resetBoxCode")
        self.assertEqual("", self.person.story.code_entry)
        self.assertIn("Неверный код", self.enter("9999"))
        self.assertNotIn("boxUnlocked", self.person.inventory)
        self.play("boxDigit1", "leaveLock", "inspectBox")
        self.assertEqual("", self.person.story.code_entry)
        self.assertEqual(1, self.person.story.code_attempts)
        self.play("boxDigit0", "boxDigit7", "boxDigit4", "boxDigit3")
        self.assertIsNone(self.game.get_condition_by_id("boxDigit5", self.person))
        self.play("submitBoxCode")
        self.assertEqual(BOX, self.person.location)

    def test_opening_and_respecting_the_note_gets_keeper_ending(self):
        self.go_to_kitchen()
        self.play("inspectBox")
        self.enter("0743")
        self.play("closeBox", "reopenBox", "closeBox", "openFridge", "takeCheese", "eatCheese", "closeFridge")
        self.return_to_bed()
        self.assertIn("Хранительница секрета", self.game.check_game_end(self.person))
        self.assertEqual([], self.game.get_conditions_for_person(self.person))

    def test_leaving_box_open_does_not_count_as_keeper_ending(self):
        self.go_to_kitchen()
        self.play("inspectBox")
        self.enter("0743")
        self.play("leaveBoxOpen", "openFridge", "takeCheese", "eatCheese", "closeFridge")
        self.return_to_bed()
        ending = self.game.check_game_end(self.person)
        self.assertNotIn("Хранительница секрета", ending)
        self.assertIn("Коробка с десертом осталась открытой", ending)

    def test_dessert_is_enough_to_feed_sofia_and_has_its_own_ending(self):
        self.go_to_kitchen()
        self.play("inspectBox")
        self.enter("0743")
        self.play("eatSecretDessert")
        self.assertIsNone(self.game.get_condition_by_id("eatSecretDessert", self.person))
        self.play("closeBox")
        self.return_to_bed()
        self.assertIn("Особый десерт", self.game.check_game_end(self.person))

    def test_two_wrong_guesses_lead_to_distinct_endings_with_mom(self):
        for action, ending in (("tellMom", "Честный разговор"), ("hideFromMom", "Попалась")):
            with self.subTest(action=action):
                self.setUp()
                self.go_to_kitchen()
                self.play("inspectBox")
                self.enter("1111")
                self.assertIn("Мама ждёт ответа", self.enter("2222"))
                self.assertEqual(MOM, self.person.location)
                self.assertEqual(2, self.person.story.code_attempts)
                self.assertIsNone(self.game.get_condition_by_id("leaveLock", self.person))
                self.play(action)
                self.assertIn(ending, self.game.check_game_end(self.person))
                self.assertEqual([], self.game.get_conditions_for_person(self.person))

    def test_taking_food_without_eating_does_not_finish_the_game(self):
        self.go_to_kitchen()
        self.play("openFridge", "takeCake", "closeFridge", "kitchen->corridorLightOn", "corridor->room")
        self.assertIsNone(self.game.get_condition_by_id("sleep", self.person))
        self.play("eatCakeInRoom", "sleep", "wakeUp")
        self.assertNotIn("cake", self.person.inventory)
        self.assertIn("Тихий перекус", self.game.check_game_end(self.person))

    def test_legacy_record_without_story_loads_with_a_clean_puzzle(self):
        # A previous release wrote Person as these six fields, with the original code in the inventory.
        original = {
            "name": self.person.name, "gender": self.person.gender, "inventory": list(self.person.inventory),
            "health": self.person.health, "goal": self.person.goal, "location": self.person.location,
        }
        fd, filename = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        path = Path(filename)
        self.addCleanup(path.unlink, missing_ok=True)
        with closing(SessionStore(path)) as store:
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("INSERT INTO game_sessions VALUES (?, ?, ?, ?)", (1, 2, json.dumps(original), 42))
            restored = store.get((1, 2))
        self.assertEqual(StoryProgress(), restored.person.story)
        self.assertIn("code=0743", restored.person.inventory)
        self.assertEqual(42, restored.menu_message_id)
