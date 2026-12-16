# 开局、手册、密函、密函奖励、撤离这些按钮：点对地方，界面换了才算点到
import unittest

import numpy as np

from src.device.base import Device
from src.dna_ui.Defs import COORD, REF_HEIGHT, REF_WIDTH, REWARD_COUNT_BOX, Ui
from src.run import mission as M

START = (Ui.START_SCREEN_START,)
MANUAL = (Ui.MANUAL_SELECT_NOT_USE,)
LETTER = (Ui.LETTER_SELECT_NOT_USE,)
REWARD = (Ui.LETTER_REWARD_CONFIRM,)
RESULT = (Ui.RESULT_AGAIN_BTN,)
DIALOG = (Ui.ACTION_DIALOG_RETREAT,)
IN_RUN = ('lv_text',)


def at(coord):
    x, y = coord
    return round(x / REF_WIDTH, 4), round(y / REF_HEIGHT, 4)


def centre(box):
    x0, y0, x1, y1 = box
    return at(((x0 + x1) / 2, (y0 + y1) / 2))


class FakeGame(Device):
    """screen 是画面上能认出的模板；clicks 把点到的坐标接到下一个画面上，点别处没反应。"""

    def __init__(self, screen, clicks=None, texts=None, selected=None, width=1600):
        self.screen = screen
        self.clicks = dict(clicks or {})
        self.texts = texts or {}
        self.selected = selected
        self.width = width
        self.now = 0.0
        self.taps = []
        self.keys = []

    def frame(self):
        return np.zeros((self.width * 9 // 16, self.width, 3), np.uint8)

    def find(self, img, label, region=None, threshold=None):
        if label == 'reward_selected':
            return self.selected is not None and self.selected == self.reward_slot(region)
        return label in self.screen

    def reward_slot(self, region):
        return next(i for i, b in enumerate(REWARD_COUNT_BOX) if abs(region[0] - b[0] / REF_WIDTH) < 0.05)

    def ocr_region(self, scr, x0, y0, x1, y1, scale=2.0):
        self.scale = scale
        return [{'t': t, 'x': x0, 'y': y0} for box, t in self.texts.items()
                if abs(box[0] - x0) < 0.01 and abs(box[1] - y0) < 0.01]

    def click(self, x, y):
        spot = round(x, 4), round(y, 4)
        self.taps.append(spot)
        then = self.clicks.get(spot)
        if callable(then):
            then()
        elif then is not None:
            self.screen = then

    def key(self, name, hold=None):
        self.keys.append(name)

    def sleep(self, seconds):
        self.now += seconds


def control(game, **settings):
    return M.MissionControl(game, settings, log=lambda msg: None, clock=lambda: game.now)


class TestStart(unittest.TestCase):

    def test_the_start_button_is_pressed_until_the_next_popup_shows(self):
        game = FakeGame(START, {at(COORD.START_SCREEN_BTN): MANUAL})
        control(game).start()
        self.assertEqual(game.taps, [at(COORD.START_SCREEN_BTN)])

    def test_a_result_screen_starts_the_next_run_with_again(self):
        game = FakeGame(RESULT, {at(COORD.RESULT_AGAIN): LETTER})
        control(game).start()
        self.assertEqual(game.taps, [at(COORD.RESULT_AGAIN)])

    def test_a_run_that_starts_straight_away_counts_as_started(self):
        game = FakeGame(START, {at(COORD.START_SCREEN_BTN): IN_RUN})
        control(game).start()
        self.assertEqual(game.screen, IN_RUN)

    def test_a_start_button_that_does_nothing_is_stuck(self):
        game = FakeGame(START)
        with self.assertRaisesRegex(M.MissionStuck, '已点「开始」'):
            control(game).start()
        self.assertGreater(len(game.taps), 1)

    def test_no_start_button_at_all_is_stuck_without_clicking(self):
        game = FakeGame(())
        with self.assertRaisesRegex(M.MissionStuck, '没看到「开始」'):
            control(game).start()
        self.assertEqual(game.taps, [])


class TestDropRate(unittest.TestCase):

    def test_the_popup_before_the_run_is_confirmed_with_start_challenge(self):
        game = FakeGame(MANUAL, {at(COORD.MANUAL_CONFIRM): ()})
        control(game).drop_rate()
        self.assertEqual(game.taps, [at(COORD.MANUAL_CONFIRM)])

    def test_the_popup_between_rounds_has_one_button_in_the_middle(self):
        game = FakeGame(MANUAL, {at(COORD.MANUAL_CONFIRM_NEXT): ()})
        control(game).drop_rate(between_rounds=True, round_now=1)
        self.assertEqual(game.taps, [at(COORD.MANUAL_CONFIRM_NEXT)])

    def test_the_chosen_manual_is_picked_before_confirming(self):
        game = FakeGame(MANUAL, {at(COORD.MANUAL_CONFIRM): ()})
        control(game, 委托手册='200%').drop_rate()
        self.assertEqual(game.taps, [at(COORD.MANUAL_ITEM['200%']), at(COORD.MANUAL_CONFIRM)])

    def test_listed_rounds_get_the_manual_and_the_others_do_not(self):
        settings = {'委托手册': '800%', '委托手册指定轮次': '1,3'}
        for between, round_now, used in ((False, 0, True), (True, 1, False), (True, 2, True), (True, 0, False)):
            game = FakeGame(MANUAL, {at(COORD.MANUAL_CONFIRM): (), at(COORD.MANUAL_CONFIRM_NEXT): ()})
            control(game, **settings).drop_rate(between_rounds=between, round_now=round_now)
            self.assertEqual(at(COORD.MANUAL_ITEM['800%']) in game.taps, used, (between, round_now))

    def test_a_popup_that_never_closes_is_stuck(self):
        game = FakeGame(MANUAL)
        with self.assertRaisesRegex(M.MissionStuck, '委托手册'):
            control(game).drop_rate()


class TestLetter(unittest.TestCase):

    def test_the_first_letter_is_picked_from_the_second_slot_then_confirmed(self):
        game = FakeGame(LETTER, {at(COORD.LETTER_CONFIRM): ()})
        control(game).letter()
        self.assertEqual(game.taps, [centre(COORD.LETTER_FIRST), at(COORD.LETTER_CONFIRM)])

    def test_between_rounds_the_confirm_button_sits_further_left(self):
        game = FakeGame(LETTER, {at(COORD.LETTER_INGAME_CONFIRM): ()})
        control(game).letter(between_rounds=True)
        self.assertEqual(game.taps[-1], at(COORD.LETTER_INGAME_CONFIRM))

    def test_starting_directly_skips_picking_a_letter(self):
        game = FakeGame(LETTER, {at(COORD.LETTER_CONFIRM): ()})
        control(game, 自动处理密函=M.LETTER_HANDLE_START_DIRECTLY).letter()
        self.assertEqual(game.taps, [at(COORD.LETTER_CONFIRM)])

    def test_waiting_for_the_player_clicks_nothing(self):
        game = FakeGame(LETTER)
        with self.assertRaisesRegex(M.MissionStuck, '等待手动选择密函超时'):
            control(game, 自动处理密函=M.LETTER_HANDLE_WAIT_USER).letter()
        self.assertEqual(game.taps, [])
        self.assertGreaterEqual(game.now, M.USER_WAIT)

    def test_an_unknown_setting_picks_the_first_letter(self):
        game = FakeGame(LETTER, {at(COORD.LETTER_CONFIRM): ()})
        control(game, 自动处理密函=True).letter()
        self.assertEqual(game.taps[0], centre(COORD.LETTER_FIRST))


class TestLetterReward(unittest.TestCase):

    def counts(self, *numbers):
        return {M.ref_box(*box): f'持有数：{n}' for box, n in zip(REWARD_COUNT_BOX, numbers)}

    def test_the_default_reward_is_just_confirmed(self):
        game = FakeGame(REWARD, {at(COORD.LETTER_REWARD_CONFIRM): ()})
        control(game).letter_reward()
        self.assertEqual(game.taps, [at(COORD.LETTER_REWARD_CONFIRM)])

    def test_the_reward_held_least_is_picked_until_it_shows_the_tick(self):
        game = FakeGame(REWARD, {at(COORD.LETTER_REWARD_CONFIRM): ()}, texts=self.counts(22, 5, 36440))
        game.clicks[centre(REWARD_COUNT_BOX[1])] = lambda: setattr(game, 'selected', 1)
        control(game, 密函奖励偏好=M.LETTER_REWARD_COUNT_MIN).letter_reward()
        self.assertEqual(game.taps, [centre(REWARD_COUNT_BOX[1]), at(COORD.LETTER_REWARD_CONFIRM)])

    def test_no_reward_held_zero_times_keeps_the_default(self):
        game = FakeGame(REWARD, {at(COORD.LETTER_REWARD_CONFIRM): ()}, texts=self.counts(22, 5, 36440))
        control(game, 密函奖励偏好=M.LETTER_REWARD_COUNT_ZERO).letter_reward()
        self.assertEqual(game.taps, [at(COORD.LETTER_REWARD_CONFIRM)])

    def test_counts_are_read_larger_on_small_windows(self):
        game = FakeGame(REWARD, texts=self.counts(1, 2, 3), width=1600)
        control(game).reward_counts()
        self.assertEqual(game.scale, 2.0)
        game.width = 3200
        control(game).reward_counts()
        self.assertEqual(game.scale, 1.0)

    def test_unreadable_counts_are_stuck(self):
        game = FakeGame(REWARD, texts=self.counts(1, 2))
        with self.assertRaisesRegex(M.MissionStuck, '持有数'):
            control(game, 密函奖励偏好=M.LETTER_REWARD_COUNT_MAX).letter_reward()


class TestRetreatAndResult(unittest.TestCase):

    def test_retreat_is_pressed_until_the_dialog_goes_and_the_run_is_left(self):
        game = FakeGame(DIALOG + IN_RUN, {at(COORD.ACTION_RETREAT): ()})
        control(game).retreat()
        self.assertEqual(game.taps, [at(COORD.ACTION_RETREAT)])

    def test_a_retreat_that_keeps_the_run_going_is_stuck(self):
        game = FakeGame(DIALOG + IN_RUN, {at(COORD.ACTION_RETREAT): IN_RUN})
        with self.assertRaisesRegex(M.MissionStuck, '仍在局内'):
            control(game).retreat()

    def test_a_lost_run_says_try_again(self):
        self.assertTrue(control(FakeGame(RESULT, texts={M.RESULT_TITLE: '再接再厉'})).lost())
        self.assertFalse(control(FakeGame(RESULT, texts={M.RESULT_TITLE: '委托完成'})).lost())

    def test_a_loss_is_seen_once_the_title_has_faded_in(self):
        game = FakeGame(RESULT)
        read = game.ocr_region
        game.ocr_region = lambda *a, **k: read(*a, **k) if game.now >= 1.5 else []
        game.texts = {M.RESULT_TITLE: '再接再厉'}
        self.assertTrue(control(game).lost())

    def test_the_title_box_holds_the_title_where_a_loss_and_a_win_put_it(self):
        # 输了的结算多一行「今日剩余加成次数」，标题比赢了时高出一截
        lost, won = (0.553, 0.59), (0.617, 0.655)
        self.assertLessEqual(M.RESULT_TITLE[1], lost[0])
        self.assertGreaterEqual(M.RESULT_TITLE[3], won[1])

    def test_closing_the_menu_presses_escape(self):
        game = FakeGame(())
        control(game).close_menu()
        self.assertEqual(game.keys, ['esc'])


if __name__ == '__main__':
    unittest.main()
