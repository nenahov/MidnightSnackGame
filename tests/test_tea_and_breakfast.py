import unittest

from domain.person import Person
from games_impl.kitchen_game import KitchenGame
from games_impl.tea_routine import TEA_ENCOUNTER


class TeaAndBreakfastTests(unittest.TestCase):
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

    def kitchen(self):
        self.play("room->corridorLightOn", "kitchenLightOn", "corridor->kitchenLightOn")

    def snack(self):
        self.play("openFridge", "takeCheese", "eatCheese", "closeFridge")

    def finish(self):
        self.play("kitchen->corridorLightOn", "kitchenLightOff", "corridor->room", "sleep", "wakeUp")
        return self.game.check_game_end(self.person)

    def open_box(self):
        self.play("inspectBox", "boxDigit0", "boxDigit7", "boxDigit4", "boxDigit3", "submitBoxCode")

    def test_waiting_for_kitchen_to_clear_unlocks_quiet_tea_ending(self):
        self.assertIn("через три хода", self.play("startTeaRoutine"))
        self.play("room->corridorLightOn", "listenToTea", "listenToTea")
        self.assertEqual(1, self.person.story.tea_turn)
        self.play("waitForTea")
        self.assertIn("Чайник зашипел", self.play("waitForTea"))
        self.assertIn("Мама сейчас на кухне", self.game.describe_scene(self.person))
        self.play("waitForTea")
        self.assertIn("кухня снова свободна", self.play("waitForTea"))
        self.assertIsNone(self.game.get_condition_by_id("waitForTea", self.person))
        self.play("kitchenLightOn", "corridor->kitchenLightOn")
        self.snack()
        self.assertIn("Успела между глотками", self.finish())

    def test_light_can_bring_mom_early_and_hiding_is_an_ending(self):
        self.person.inventory.add("picture")
        self.play("startTeaRoutine", "room->corridorLightOn")
        self.assertIn("На кухне свет?", self.play("kitchenLightOn"))
        self.assertEqual(2, self.person.story.tea_turn)
        self.assertTrue(self.person.story.tea_light_noticed)
        self.assertIn("Мама заметила Софию", self.play("corridor->kitchenLightOn"))
        self.assertEqual(TEA_ENCOUNTER, self.person.location)
        self.assertEqual(
            {"offerMomTea", "sneakPastMomTea"}, {a.id for a in self.game.get_conditions_for_person(self.person)},
        )
        self.play("sneakPastMomTea")
        self.assertIn("Кто оставил свет?", self.game.check_game_end(self.person))
        self.assertEqual([], self.game.get_conditions_for_person(self.person))

    def test_sofia_can_approach_mom_deliberately_with_a_cup(self):
        self.play("takeSofiaCup", "startTeaRoutine", "room->corridorLightOn", "waitForTea")
        self.assertIsNone(self.game.get_condition_by_id("bringMomCup", self.person))
        self.play("waitForTea", "bringMomCup")
        self.assertIn("Чай на двоих", self.game.check_game_end(self.person))
        self.assertEqual([], self.game.get_conditions_for_person(self.person))

    def test_no_cup_is_needed_to_accept_tea_once_mom_notices_sofia(self):
        self.play("startTeaRoutine", "room->corridorLightOn", "waitForTea", "corridor->kitchenLightOff")
        self.play("offerMomTea")
        self.assertIn("Чай на двоих", self.game.check_game_end(self.person))
        self.assertIn("fed", self.person.inventory)

    def test_examining_hallway_and_photo_does_not_spend_time(self):
        self.person.inventory.update({"picture", "corridorLight"})
        self.play("startTeaRoutine", "room->corridorLightOff", "corridorLookAround", "inspectPhoto")
        self.assertEqual(1, self.person.story.tea_turn)

    def test_cups_without_unlocking_box_are_not_a_breakfast_invitation(self):
        self.play("takeSofiaCup")
        self.kitchen()
        self.assertIsNone(self.game.get_condition_by_id("leaveBreakfastCup", self.person))
        self.snack()
        ending = self.finish()
        self.assertIn("Тихий перекус", ending)
        self.assertNotIn("🌤", ending)

    def test_sofia_can_wait_out_tea_then_unlock_shared_breakfast(self):
        self.play("takeSofiaCup", "startTeaRoutine", *("waitForTea",) * 5)
        self.kitchen()
        self.open_box()
        self.play("closeBox", "leaveBreakfastCup")
        self.snack()
        ending = self.finish()
        self.assertIn("Хранительница секрета", ending)
        self.assertIn("Завтрак на двоих", ending)

    def test_second_cup_still_sends_a_note_when_dessert_is_eaten(self):
        self.play("takeSofiaCup")
        self.kitchen()
        self.open_box()
        self.play("eatSecretDessert", "closeBox", "leaveBreakfastCup")
        ending = self.finish()
        self.assertIn("Особый десерт", ending)
        self.assertIn("Папа понял намёк", ending)

    def test_retrieving_placed_cup_changes_morning_scene(self):
        self.play("takeSofiaCup")
        self.kitchen()
        self.open_box()
        self.play("closeBox", "leaveBreakfastCup", "takeBreakfastCupBack")
        self.snack()
        self.assertIn("Не до завтрака", self.finish())
