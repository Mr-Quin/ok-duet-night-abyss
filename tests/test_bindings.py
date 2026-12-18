import os
import tempfile
import unittest

from src.run import bindings as K

INI = """[/Script/Engine.InputSettings]
ActionMappings=(ActionName="Avoid",bShift=False,bCtrl=False,bAlt=False,bCmd=False,Key=LeftShift)
ActionMappings=(ActionName="BulletJump",bShift=False,bCtrl=False,bAlt=False,bCmd=False,Key=Four)
ActionMappings=(ActionName="Interactive",bShift=False,bCtrl=False,bAlt=False,bCmd=False,Key=F)
ActionMappings=(ActionName="Skill1",bShift=False,bCtrl=False,bAlt=False,bCmd=False,Key=One)
ActionMappings=(ActionName="Skill2",bShift=False,bCtrl=False,bAlt=False,bCmd=False,Key=Two)
ActionMappings=(ActionName="Skill2",bShift=False,bCtrl=False,bAlt=False,bCmd=False,Key=Gamepad_RightShoulder)
ActionMappings=(ActionName="Skill3",bShift=False,bCtrl=False,bAlt=False,bCmd=False,Key=Z)
"""

MATCHING = {"Interact Key": "f", "Combat Key": "1", "Ultimate Key": "2", "Geniemon Key": "z",
            "Dodge Key": "lshift", "HelixLeap Key": "4"}


class TestBindings(unittest.TestCase):

    def test_keys_that_match_the_game_have_nothing_to_say(self):
        self.assertEqual(K.mismatches(MATCHING, INI), [])

    def test_the_ultimate_on_the_jump_key_is_reported_with_both_keys(self):
        keys = dict(MATCHING, **{"Ultimate Key": "4", "Geniemon Key": "2", "HelixLeap Key": "5"})
        self.assertEqual(K.mismatches(keys, INI), [
            "终结技：游戏里是 2，ok-dna 设的是 4",
            "魔灵支援：游戏里是 z，ok-dna 设的是 2",
            "螺旋飞跃：游戏里是 4，ok-dna 设的是 5",
        ])

    def test_letters_are_compared_without_case(self):
        self.assertEqual(K.mismatches(dict(MATCHING, **{"Geniemon Key": "Z"}), INI), [])

    def test_an_action_the_game_file_does_not_list_is_not_checked(self):
        self.assertEqual(K.mismatches(MATCHING, INI.replace('"Avoid"', '"Other"')), [])

    def test_the_game_file_is_found_next_to_the_exe(self):
        with tempfile.TemporaryDirectory() as root:
            exe = os.path.join(root, 'EM', 'Binaries', 'Win64', 'EM-Win64-Shipping.exe')
            ini = os.path.join(root, 'EM', 'Saved', 'Config', 'WindowsNoEditor', 'Input.ini')
            os.makedirs(os.path.dirname(ini))
            with open(ini, 'w', encoding='utf-8') as f:
                f.write(INI)
            self.assertEqual(K.check(dict(MATCHING, **{"Ultimate Key": "4"}), exe),
                             ["终结技：游戏里是 2，ok-dna 设的是 4"])

    def test_no_game_file_means_nothing_to_check(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(K.check(MATCHING, os.path.join(root, 'EM-Win64-Shipping.exe')), [])
            self.assertEqual(K.check(MATCHING, None), [])
