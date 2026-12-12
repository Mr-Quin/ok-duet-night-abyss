# 波次读数，和局内菜单里的放弃挑战、复位角色
import unittest

import numpy as np

from src.device.base import Device, Screen
from src.nav import text_zh as T
from src.run import mission as M
from src.run import waves as W


class TestReadWave(unittest.TestCase):

    def test_plain_count(self):
        self.assertEqual(W.read_wave(['0/2']), 0)
        self.assertEqual(W.read_wave(['3/5']), 3)

    def test_label_tail_in_front_of_the_count(self):
        # 保护目标的扼守标签很长，「波次」的「次」会落进识别框
        self.assertEqual(W.read_wave(['次1/2']), 1)

    def test_count_in_a_later_box(self):
        self.assertEqual(W.read_wave(['次', '1/2']), 1)

    def test_nothing_readable(self):
        self.assertIsNone(W.read_wave(['次']))
        self.assertIsNone(W.read_wave([]))
        self.assertIsNone(W.read_wave(None))


class HudGame(Device):
    def __init__(self, texts, in_run=True):
        self.texts = list(texts)
        self.in_run = in_run
        self.now = 0.0
        self.reads = 0

    def frame(self):
        return np.full((90, 160, 3), 255, np.uint8)

    def find(self, img, label, region=None, threshold=None):
        return self.in_run and label == 'lv_text'

    def ocr(self, img, threshold=None):
        self.reads += 1
        t = self.texts.pop(0) if len(self.texts) > 1 else self.texts[0]
        return [{'t': t, 'x': 0.5, 'y': 0.5}] if t else []

    def sleep(self, seconds):
        self.now += seconds


class TestWaves(unittest.TestCase):

    def test_a_read_wave_is_kept_while_the_text_cannot_be_read(self):
        game = HudGame(['1/3', ''])
        waves = W.Waves(game, lambda: game.now)
        self.assertEqual(waves.read(), 1)
        game.now += 1
        self.assertEqual(waves.read(), 1)

    def test_reads_are_spaced_out(self):
        game = HudGame(['1/3', '2/3'])
        waves = W.Waves(game, lambda: game.now)
        waves.read()
        waves.read()
        self.assertEqual(game.reads, 1)
        game.now += W.READ_EVERY
        self.assertEqual(waves.read(), 2)

    def test_nothing_is_read_outside_a_run(self):
        game = HudGame(['1/3'], in_run=False)
        self.assertEqual(W.Waves(game, lambda: game.now).read(), W.NO_WAVE)
        self.assertEqual(game.reads, 0)

    def test_started_waits_for_the_first_wave(self):
        game = HudGame([''] * 5 + ['0/2'])
        self.assertTrue(W.Waves(game, lambda: game.now).started(10))
        self.assertFalse(W.Waves(HudGame(['']), lambda: 0.0).started(0))

    def test_a_reset_forgets_the_last_wave(self):
        game = HudGame(['2/3'])
        waves = W.Waves(game, lambda: game.now)
        waves.read()
        waves.reset()
        self.assertEqual(waves.current, W.NO_WAVE)


def item(t, x, y):
    return {'t': t, 'x': x, 'y': y}


MENU = [item(T.RESUME, 0.63, 0.944), item(T.SETTINGS, 0.73, 0.944), item(T.GIVE_UP, 0.92, 0.944)]
CONFIRM = [item(T.EXIT_CONFIRM, 0.5, 0.45), item(T.CANCEL, 0.4, 0.56), item(T.CONFIRM, 0.6, 0.56)]
KEYS_TAB = [item(T.SETTINGS, 0.07, 0.026), item('按键', 0.142, 0.075)]
OTHER_TAB = [item(T.SETTINGS, 0.07, 0.026), item('其他', 0.351, 0.075), item('重置位置', 0.1, 0.757),
             item(M.RESET_BUTTON, 0.822, 0.758)]
RESET_ASK = [item('重置位置', 0.28, 0.4), item('尝试重置角色位置，是否确认？', 0.5, 0.47), item(T.CANCEL, 0.4, 0.58),
             item(T.CONFIRM, 0.6, 0.58)]


def reset_flow(after_confirm='run'):
    return {'run': ([], {'esc': 'menu'}),
            'menu': (MENU, {(0.73, 0.944): 'keys'}),
            'keys': (KEYS_TAB, {M.OTHER_TAB: 'other'}),
            'other': (OTHER_TAB, {(0.822, 0.758): 'ask'}),
            'ask': (RESET_ASK, {(0.6, 0.58): after_confirm}),
            'loading': ([], {})}


class MenuGame(Device):
    """screens 是一串画面上的文字；按键或点击把它推到 on 里对应的下一个画面。"""

    def __init__(self, screen, on):
        self.screen = screen
        self.on = on
        self.now = 0.0
        self.taps = []
        self.keys = []

    def read(self):
        return Screen(self.frame(), self.on[self.screen][0])

    def frame(self):
        return np.zeros((90, 160, 3), np.uint8)

    def find(self, img, label, region=None, threshold=None):
        return self.screen == 'run' and label == 'lv_text'

    def key(self, name, hold=None):
        self.keys.append(name)
        self.screen = self.on[self.screen][1].get(name, self.screen)

    def click(self, x, y):
        self.taps.append((x, y))
        self.screen = self.on[self.screen][1].get((x, y), self.screen)

    def sleep(self, seconds):
        self.now += seconds


class TestGiveUp(unittest.TestCase):

    def control(self, game):
        return M.MissionControl(game, {}, log=lambda msg: None, clock=lambda: game.now)

    def test_escape_opens_the_menu_then_give_up_is_confirmed(self):
        game = MenuGame('run', {'run': ([], {'esc': 'menu'}),
                                'menu': (MENU, {(0.92, 0.944): 'confirm'}),
                                'confirm': (CONFIRM, {(0.6, 0.56): 'leaving'}),
                                'leaving': ([], {})})
        self.control(game).give_up()
        self.assertEqual(game.keys, ['esc'])
        self.assertEqual(game.taps, [(0.92, 0.944), (0.6, 0.56)])
        self.assertEqual(game.screen, 'leaving')

    def test_a_menu_that_never_opens_is_stuck(self):
        game = MenuGame('run', {'run': ([], {})})
        with self.assertRaisesRegex(M.MissionStuck, '局内菜单'):
            self.control(game).give_up()

    def test_an_open_menu_is_used_without_pressing_escape(self):
        game = MenuGame('menu', {'menu': (MENU, {(0.92, 0.944): 'confirm'}),
                                 'confirm': (CONFIRM, {(0.6, 0.56): 'leaving'}),
                                 'leaving': ([], {})})
        self.control(game).give_up()
        self.assertEqual(game.keys, [])


class TestResetPosition(unittest.TestCase):

    def control(self, game):
        return M.MissionControl(game, {}, log=lambda msg: None, clock=lambda: game.now)

    def test_reset_goes_through_settings_other_and_confirms(self):
        game = MenuGame('run', reset_flow())
        self.assertTrue(self.control(game).reset_position())
        self.assertEqual(game.taps, [(0.73, 0.944), M.OTHER_TAB, (0.822, 0.758), (0.6, 0.58)])
        self.assertEqual(game.screen, 'run')

    def test_a_reset_that_does_not_come_back_to_the_run_says_so(self):
        game = MenuGame('run', reset_flow(after_confirm='loading'))
        self.assertFalse(self.control(game).reset_position())

    def test_a_tab_click_that_does_not_switch_is_retried(self):
        flow = reset_flow()
        flow['keys'] = (KEYS_TAB, {M.OTHER_TAB: 'slow'})
        flow['slow'] = (KEYS_TAB, {M.OTHER_TAB: 'other'})
        game = MenuGame('run', flow)
        self.assertTrue(self.control(game).reset_position())
        self.assertEqual(game.taps.count(M.OTHER_TAB), 2)

    def test_a_settings_page_without_the_reset_button_is_stuck(self):
        flow = reset_flow()
        flow['other'] = (OTHER_TAB[:3], {})
        with self.assertRaisesRegex(M.MissionStuck, '复位角色'):
            self.control(MenuGame('run', flow)).reset_position()


if __name__ == '__main__':
    unittest.main()
