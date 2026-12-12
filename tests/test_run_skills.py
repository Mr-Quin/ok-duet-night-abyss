# 技能槽：按设定的频率放，到点才放，各种技能按对键
import unittest

import numpy as np

from src.device.base import Device
from src.run import skills as K

KEYS = {'combat': 'e', 'ultimate': 'q', 'geniemon': 'z'}


class Hands(Device):
    def __init__(self, shown=(), cost=None, in_run=True):
        self.shown = set(shown)
        self.cost = cost
        self.in_run = in_run
        self.now = 0.0
        self.did = []

    def frame(self):
        return np.zeros((90, 160, 3), np.uint8)

    def find(self, img, label, region=None, threshold=None):
        return label in self.shown or (label == 'lv_text' and self.in_run)

    def ocr(self, img, threshold=None):
        return [] if self.cost is None else [{'t': str(self.cost), 'x': 0.5, 'y': 0.5}]

    def key(self, name, hold=None):
        self.did.append(('key', name, hold))

    def key_down(self, name):
        self.did.append(('down', name))

    def key_up(self, name):
        self.did.append(('up', name))

    def attack(self, hold=None):
        self.did.append(('attack', hold))

    def sleep(self, seconds):
        self.now += seconds


def skills(hands, **settings):
    return K.Skills(hands, settings, KEYS, lambda: hands.now, jitter=lambda a, b: 1.0)


class TestTicking(unittest.TestCase):

    def test_each_slot_fires_on_its_own_interval(self):
        hands = Hands()
        s = skills(hands, 技能1='战技', 技能1_释放频率=5.0, 技能2='魔灵支援', 技能2_释放频率=2.0)
        for _ in range(11):
            s.tick()
            hands.now += 1
        self.assertEqual(hands.did.count(('key', 'e', K.TAP)), 3)
        self.assertEqual(hands.did.count(('key', 'z', K.TAP)), 6)

    def test_unused_slots_press_nothing(self):
        hands = Hands()
        skills(hands).tick()
        self.assertEqual(hands.did, [])

    def test_a_reset_fires_every_slot_on_the_next_tick(self):
        hands = Hands()
        s = skills(hands, 技能1='终结技', 技能1_释放频率=60.0)
        s.tick()
        s.tick()
        s.reset()
        s.tick()
        self.assertEqual(hands.did.count(('key', 'q', K.TAP)), 2)

    def test_the_wait_after_a_skill_is_slept(self):
        hands = Hands()
        skills(hands, 技能1='战技', 技能1_释放后等待=0.7).tick()
        self.assertAlmostEqual(hands.now, 0.7)

    def test_the_interval_is_jittered(self):
        hands = Hands()
        s = K.Skills(hands, {'技能1': '战技', '技能1_释放频率': 10.0}, KEYS, lambda: hands.now,
                     jitter=lambda a, b: b)
        s.tick()
        self.assertEqual(s.due[0], 12.0)


class TestCasting(unittest.TestCase):

    def cast(self, skill, hands=None, **settings):
        hands = hands or Hands()
        skills(hands, 技能1=skill, **settings).tick()
        return hands.did

    def test_keys(self):
        self.assertEqual(self.cast(K.COMBAT), [('key', 'e', K.TAP)])
        self.assertEqual(self.cast(K.ULTIMATE), [('key', 'q', K.TAP)])
        self.assertEqual(self.cast(K.GENIEMON), [('key', 'z', K.TAP)])

    def test_ctrl_combat_holds_control_around_the_skill(self):
        self.assertEqual(self.cast(K.CTRL_COMBAT), [('down', 'CONTROL'), ('key', 'e', K.TAP), ('up', 'CONTROL')])

    def test_attacks(self):
        self.assertEqual(self.cast(K.ATTACK), [('attack', None)])
        self.assertEqual(self.cast(K.HEAVY, 重击长按时间=2.0), [('attack', 2.0)])

    def test_suyi_casts_only_when_the_ultimate_is_off(self):
        self.assertEqual(self.cast(K.SUYI, Hands(shown={'suyi_q_off'})), [('key', 'q', K.TAP)])
        self.assertEqual(self.cast(K.SUYI, Hands(shown={'suyi_q_on'})), [('attack', None)])

    def test_a_toggled_ultimate_is_pressed_only_while_it_shows_a_cost(self):
        self.assertEqual(self.cast(K.KEEP_ON, Hands(cost=30)), [('key', 'q', K.TAP)])
        self.assertEqual(self.cast(K.KEEP_ON, Hands(cost=0)), [])
        self.assertEqual(self.cast(K.KEEP_ON, Hands()), [])


class TestReady(unittest.TestCase):

    def test_combat_detection_waits_for_the_fight(self):
        s = skills(Hands())
        self.assertTrue(s.ready(True, True))
        self.assertFalse(s.ready(False, True))

    def test_without_combat_detection_being_in_the_run_is_enough(self):
        self.assertTrue(skills(Hands()).ready(False, False))
        self.assertFalse(skills(Hands(in_run=False)).ready(False, False))


if __name__ == '__main__':
    unittest.main()
