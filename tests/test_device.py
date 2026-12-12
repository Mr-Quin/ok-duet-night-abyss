# OkScriptDevice 发给游戏的输入要和直接调 ok-script 任务时完全一样
import unittest

import numpy as np

from src.device.okscript import OkScriptDevice


class Box:
    def __init__(self, name, x=0, y=0, width=10, height=10):
        self.name, self.x, self.y, self.width, self.height = name, x, y, width, height


class FakeTask:
    height = 1440

    def __init__(self):
        self.calls = []

    def send_key_down(self, key):
        self.calls.append(('send_key_down', key))

    def send_key_up(self, key):
        self.calls.append(('send_key_up', key))

    def send_key(self, key, down_time=0.02):
        self.calls.append(('send_key', key, down_time))

    def move_mouse_relative(self, dx, dy):
        self.calls.append(('move_mouse_relative', dx, dy))

    def log_info(self, msg):
        self.calls.append(('log_info', msg))

    def screenshot(self, name, frame=None):
        self.calls.append(('screenshot', name))

    def click_relative_random(self, x1, y1, x2, y2):
        self.calls.append(('click_relative_random', x1, y1, x2, y2))

    def move_relative(self, x, y):
        self.calls.append(('move_relative', x, y))

    def sleep(self, seconds):
        self.slept = seconds

    def click(self):
        self.calls.append(('click',))

    def mouse_down(self):
        self.calls.append(('mouse_down',))

    def mouse_up(self):
        self.calls.append(('mouse_up',))

    def box_of_screen(self, x0, y0, x1, y1, name=None):
        return (x0, y0, x1, y1)

    def find_one(self, label, frame=None, box=None, threshold=0):
        self.calls.append(('find_one', label, box, threshold))
        return object() if label == 'here' else None

    def ocr(self, frame=None, target_height=0, threshold=0):
        self.calls.append(('ocr', threshold))
        return [Box(' 29米 ')]


class TestOkScriptDevice(unittest.TestCase):
    def setUp(self):
        self.task = FakeTask()
        self.dev = OkScriptDevice(self.task)

    def test_held_keys_and_turns_go_straight_to_the_task(self):
        self.dev.key_down('w')
        self.dev.turn(12, -3)
        self.dev.key_up('w')
        self.assertEqual(self.task.calls, [('send_key_down', 'w'), ('move_mouse_relative', 12, -3), ('send_key_up', 'w')])

    def test_a_tap_keeps_the_task_default_unless_held(self):
        self.dev.key('esc')
        self.dev.key('space', hold=0.1)
        self.assertEqual(self.task.calls, [('send_key', 'esc', 0.02), ('send_key', 'space', 0.1)])

    def test_ocr_threshold_can_be_lowered_per_call(self):
        img = np.zeros((40, 160, 3), np.uint8)
        self.assertEqual([i['t'] for i in self.dev.ocr(img, threshold=0.5)], ['29米'])
        self.dev.ocr(img)
        self.assertEqual([c for c in self.task.calls if c[0] == 'ocr'], [('ocr', 0.5), ('ocr', 0.6)])

    def test_find_is_a_template_match_on_the_given_frame(self):
        img = np.zeros((900, 1600, 3), np.uint8)
        self.assertTrue(self.dev.find(img, 'here', region=(0.1, 0.2, 0.3, 0.4)))
        self.assertFalse(self.dev.find(img, 'gone', threshold=0.9))
        self.assertEqual(self.task.calls, [('find_one', 'here', (0.1, 0.2, 0.3, 0.4), 0),
                                           ('find_one', 'gone', None, 0.9)])

    def test_a_click_is_the_tasks_human_like_click_then_the_mouse_moves_away(self):
        self.dev.click(0.33, 0.69)
        self.assertEqual(self.task.calls, [('click_relative_random', 0.33, 0.69, 0.33, 0.69), ('move_relative', 0.97, 0.5)])

    def test_an_attack_is_a_plain_click_or_a_held_left_button(self):
        self.dev.attack()
        self.dev.attack(hold=1.5)
        self.assertEqual(self.task.calls, [('click',), ('mouse_down',), ('mouse_up',)])
        self.assertEqual(self.task.slept, 1.5)

    def test_a_held_attack_lets_go_when_stopped(self):
        def stop(seconds):
            raise KeyboardInterrupt
        self.task.sleep = stop
        with self.assertRaises(KeyboardInterrupt):
            self.dev.attack(hold=1)
        self.assertEqual(self.task.calls[-1], ('mouse_up',))

    def test_log_and_snapshot(self):
        self.dev.log('hi')
        self.dev.snapshot('walk_lost')
        self.assertEqual(self.task.calls, [('log_info', 'hi'), ('screenshot', 'walk_lost')])


if __name__ == '__main__':
    unittest.main()
