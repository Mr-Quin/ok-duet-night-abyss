# 导航层界面判据测试：真实截图 + 真实 OCR，走 ok-script 后端
import os
import unittest

from ok.test.TaskTestCase import TaskTestCase

from src.config import config
from src.nav import screens as S
from src.nav import text_zh as T
from src.device.okscript import OkScriptDevice
from src.run import exploration as X
from src.run import observe as O
from src.run.kit import Kit
from src.tasks.AutoDefence import AutoDefence
from src.walk.marker_walk import MarkerWalk

NAV = 'tests/images/nav/'
IMAGES = 'tests/images/'
LETTER = 'tests/images/letter/'

# 每张截图应当认成的阶段
PHASES = {
    'action_dialog_calamity.png': O.ROUND_DIALOG,
    'action_dialog_defence.png': O.ROUND_DIALOG,
    'action_dialog_explore.png': O.ROUND_DIALOG,
    'action_dialog_letter.png': O.ROUND_DIALOG,
    'esc_menu.png': O.ESC_MENU,
    'hud_explore_round1.png': O.IN_RUN,
    'letter/explore_prompt.png': O.OTHER,
    'letter/explore_quick_solve.png': O.OTHER,
    'letter/explore_solved.png': O.OTHER,
    'letter/letter_popup.png': O.LETTER,
    'letter/letter_start.png': O.OTHER,
    'letter/letter_tab.png': O.OTHER,
    'letter_reward.png': O.LETTER_REWARD,
    'letter_select_after_result.png': O.LETTER,
    'letter_select_from_ingame.png': O.LETTER,
    'letter_select_from_start.png': O.LETTER,
    'manual_select_after_comm.png': O.MANUAL,
    'manual_select_after_result.png': O.MANUAL,
    'manual_select_from_start.png': O.MANUAL,
    'manual_select_next_round.png': O.MANUAL,
    'nav/book_boss.png': O.OTHER,
    'nav/commission_bounty.png': O.OTHER,
    'nav/commission_letters.png': O.OTHER,
    'nav/commission_tasks.png': O.OTHER,
    'nav/dungeon_menu_nothing_earned.png': O.ESC_MENU,
    'nav/dungeon_to_objective.png': O.IN_RUN,
    'nav/event_splash.png': O.OTHER,
    'nav/exit_confirm.png': O.OTHER,
    'nav/main_menu.png': O.OTHER,
    'nav/menu_map.png': O.OTHER,
    'nav/nightbook_lv30_top.png': O.OTHER,
    'nav/nightbook_lv60_panel_edge.png': O.OTHER,
    'nav/nightbook_lv65_bottom.png': O.OTHER,
    'nav/nightbook_lv65_top.png': O.OTHER,
    'nav/page_maze.png': O.OTHER,
    'nav/reward_popup.png': O.OTHER,
    'nav/round_dialog_auto.png': O.ROUND_DIALOG,
    'nav/round_dialog_auto_done.png': O.ROUND_DIALOG,
    'nav/result_battle_stats.jpg': O.RESULT,
    'nav/start_letter.png': O.START,
    'nav/start_mission_lv60.png': O.START,
    'nav/start_nightbook_lv30.png': O.START,
    'nav/world.png': O.IN_RUN,
    'reset_confirm.png': O.OTHER,
    'result_commission.png': O.RESULT,
    'result_defence.png': O.RESULT,
    'result_expel.png': O.RESULT,
    'result_explore.png': O.RESULT,
    'result_letter.png': O.RESULT,
    'settings_other.png': O.OTHER,
    'start_screen_3.png': O.OTHER,
    'start_screen_3_1.png': O.OTHER,
    'start_screen_defence.png': O.START,
    'start_screen_expel.png': O.START,
    'start_screen_explore_attr.png': O.START,
    'start_screen_hedge.png': O.START,
    'start_screen_letter.png': O.START,
    'start_screen_other_layout.png': O.START,
    'start_screen_survey.png': O.START,
    'syr_hud.png': O.IN_RUN,
    'syr_hud_fighting.png': O.IN_RUN,
    'syr_result.png': O.OTHER,
    'syr_start.png': O.OTHER,
    'theatre_esc_menu.png': O.ESC_MENU,
    'theatre_fighting.png': O.IN_RUN,
    'theatre_fighting_layer2.png': O.IN_RUN,
    'theatre_restart_confirm.png': O.OTHER,
    'theatre_result_fail.png': O.OTHER,
    'theatre_result_win.png': O.OTHER,
    'theatre_start.png': O.IN_RUN,
    'ult_toggle_off.png': O.OTHER,
    'ult_toggle_on.png': O.OTHER,
}


class TestStartElement(TaskTestCase):
    task_class = AutoDefence

    config = config

    def test_the_chosen_enemy_element(self):
        self.set_image(IMAGES + 'start_screen_explore_attr.png')
        scr = OkScriptDevice(self.task).read()
        screen, info = S.classify(scr, S.load_atlas())
        self.assertEqual((screen, info.get('element')), ('start', '水'))


# 截图是游戏画面，不进公开仓库，只在本地有
@unittest.skipUnless(os.path.isdir(NAV), '没有 tests/images/nav/ 截图')
class TestNavScreens(TaskTestCase):
    task_class = AutoDefence

    config = config

    def read(self, path):
        self.set_image(path)
        backend = OkScriptDevice(self.task)
        scr = backend.read()
        return scr, S.classify(scr, S.load_atlas())

    def assertScreen(self, path, screen, **expected):
        _, (found, info) = self.read(path)
        self.assertEqual(found, screen, path)
        for key, value in expected.items():
            self.assertEqual(info.get(key), value, '%s: %s' % (path, key))
        return info

    # ---- 局外菜单 ----

    def test_world(self):
        self.assertScreen(NAV + 'world.png', 'world')

    def test_main_menu(self):
        self.assertScreen(NAV + 'main_menu.png', 'main_menu')

    def test_book_section(self):
        self.assertScreen(NAV + 'book_boss.png', 'book', section='梦魔残声')

    def test_commission_tabs(self):
        self.assertScreen(NAV + 'commission_tasks.png', 'commission', tab=T.TABS[0])
        self.assertScreen(NAV + 'commission_letters.png', 'commission', tab=T.TABS[2])
        self.assertScreen(NAV + 'commission_bounty.png', 'commission', tab=T.TABS[3])

    def test_menu_and_page_from_atlas(self):
        self.assertScreen(NAV + 'menu_map.png', 'menu', name='地图')
        self.assertScreen(NAV + 'page_maze.png', 'page', name='迷津')

    # ---- 夜航手册 ----

    def test_nightbook_selected_level(self):
        for level in (30, 65):
            scr, (screen, info) = self.read(NAV + 'nightbook_lv%d_top.png' % level)
            self.assertEqual((screen, info['tab']), ('commission', T.TABS[1]))
            self.assertEqual(S.selected_level(scr, info['levels']), level)

    def test_a_level_at_the_bottom_edge_is_not_taken_for_the_selected_one(self):
        # below the panel is the bright sand background
        scr, _ = self.read(NAV + 'nightbook_lv60_panel_edge.png')
        levels = {20: 0.25, 30: 0.33, 40: 0.40, 50: 0.47, 55: 0.54, 60: 0.62, 65: 0.69, 70: 0.76, 75: 0.80}
        self.assertEqual(S.selected_level(scr, levels), 60)
        self.assertEqual(S.selected_level(scr, {**levels, 80: 0.86}), 60)

    def test_nightbook_rows(self):
        scr, _ = self.read(NAV + 'nightbook_lv65_top.png')
        self.assertEqual([r['name'] for r in S.nightbook_rows(scr)][:2], ['霜狱野蜂暗箭', '浴血野蜂利刃'])
        scr, _ = self.read(NAV + 'nightbook_lv65_bottom.png')
        self.assertEqual(S.nightbook_rows(scr)[-1]['name'], '掠影野蜂利刃')

    # ---- 开始界面 ----

    def test_start_from_nightbook_with_auto_rounds(self):
        self.assertScreen(NAV + 'start_nightbook_lv30.png', 'start', via=T.TABS[1], mode='扼守/无尽', lv=30,
                          auto_on=True, auto_rounds=1)

    def test_auto_rounds_off_although_the_count_shows(self):
        self.assertScreen(NAV + 'start_auto_off.jpg', 'start', via=T.TABS[0], mode='扼守/无尽', lv=60,
                          auto_on=False, auto_rounds=1)

    def test_auto_rounds_on_with_the_buttons_under_the_switch(self):
        info = self.assertScreen(NAV + 'start_auto_on.png', 'start', via=T.TABS[0], mode='扼守/无尽', lv=60,
                                 auto_on=True, auto_rounds=1)
        self.assertAlmostEqual(info['auto_switch'][1], 0.632, delta=0.01)
        self.assertAlmostEqual(info['auto_buttons_y'], 0.694, delta=0.01)

    def test_start_from_commissions_with_tiers(self):
        info = self.assertScreen(NAV + 'start_mission_lv60.png', 'start', via=T.TABS[0], mode='扼守/无尽', lv=60,
                                 auto_on=False)
        self.assertEqual([t['lv'] for t in info['tiers']], [40, 50, 60, 70, 80])

    def test_start_from_letters(self):
        info = self.assertScreen(NAV + 'start_letter.png', 'start', via=T.TABS[2], mode='驱逐')
        self.assertIn('驱逐', [e['mode'] for e in info['entries']])

    def test_project_start_screen(self):
        self.assertScreen(IMAGES + 'start_screen_defence.png', 'start')

    # ---- 局内 ----

    def test_run_before_the_first_wave(self):
        self.assertScreen(NAV + 'dungeon_to_objective.png', 'dungeon', to_objective=True)

    def test_in_run_menu_with_nothing_earned(self):
        self.assertScreen(NAV + 'dungeon_menu_nothing_earned.png', 'dungeon_menu', nothing_earned=True)

    def test_exit_confirmation(self):
        self.assertScreen(NAV + 'exit_confirm.png', 'exit_confirm')

    def test_round_dialog_auto_rounds(self):
        self.assertScreen(NAV + 'round_dialog_auto.png', 'round_dialog', auto=(1, 1))
        self.assertScreen(NAV + 'round_dialog_auto_done.png', 'round_dialog', auto=None)

    def test_manual_popups(self):
        self.assertScreen(IMAGES + 'manual_select_from_start.png', 'manual_popup', before_run=True)
        self.assertScreen(IMAGES + 'manual_select_next_round.png', 'manual_popup', before_run=False)

    def test_reward_popup(self):
        self.assertScreen(NAV + 'reward_popup.png', 'blank_close')

    def test_event_splash_after_login(self):
        self.assertScreen(NAV + 'event_splash.png', 'splash')

    def test_result(self):
        self.assertScreen(IMAGES + 'result_defence.png', 'result')

    # ---- 走位与轮次 ----

    def test_marker_and_distance(self):
        self.set_image(NAV + 'dungeon_to_objective.png')
        seen = MarkerWalk(OkScriptDevice(self.task), 'lshift').find(self.task.frame)
        self.assertIsNotNone(seen)
        x, metres = seen
        self.assertLess(abs(x), 0.1)
        self.assertEqual(metres, 29)

    def test_phases(self):
        for name, phase in PHASES.items():
            path = IMAGES + name
            if not os.path.exists(path):
                continue
            with self.subTest(name):
                self.set_image(path)
                self.assertEqual(O.observe(OkScriptDevice(self.task)), phase)


    # ---- 技能 ----

    def test_a_toggle_ultimate_that_is_on_reads_no_cost(self):
        self.set_image(IMAGES + 'ult_toggle_on.png')
        self.assertFalse(self.task.ultimate_cost())
        self.set_image(IMAGES + 'ult_toggle_off.png')
        self.assertEqual(self.task.ultimate_cost(), 8)

    # ---- 委托密函 ----

    def test_letter_tab_lists_the_endless_missions(self):
        scr, (screen, info) = self.read(LETTER + 'letter_tab.png')
        self.assertEqual((screen, info['tab']), ('commission', T.TABS[2]))
        self.assertEqual(sorted(i['t'] for i in scr.items if T.ENDLESS in i['t']), ['扼守/无尽', '探险/无尽'])

    def test_letter_start_screen(self):
        self.assertScreen(LETTER + 'letter_start.png', 'start', via=T.TABS[2], mode='探险/无尽', column='角色',
                          auto_on=True)

    def test_letter_picker_before_the_run(self):
        self.assertScreen(LETTER + 'letter_popup.png', 'letter_popup', before_run=True)

    def test_exploration_device_prompts(self):
        explore = X.Exploration(Kit(OkScriptDevice(self.task), None, None, {}))
        for image, region, text in (('explore_prompt.png', X.PROMPT_BOX, X.PROMPT),
                                    ('explore_quick_solve.png', X.QUICK_SOLVE_BOX, X.QUICK_SOLVE),
                                    ('explore_solved.png', X.SOLVED_BOX, X.SOLVED)):
            with self.subTest(image=image):
                self.set_image(LETTER + image)
                self.assertTrue(explore.shows(region, text))
        self.set_image(LETTER + 'explore_solved.png')
        self.assertFalse(explore.shows(X.QUICK_SOLVE_BOX, X.QUICK_SOLVE))

if __name__ == '__main__':
    unittest.main()
