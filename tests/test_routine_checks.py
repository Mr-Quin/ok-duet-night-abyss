# 流程能检查的东西：登记表、解析时谁写哪项事实、跑的时候只看要看的、主菜单红点怎么读
import ast
import os
import unittest

from src.routine import checks as K
from src.routine.game import Game
from src.routine.runner import run_steps
from src.routine.steps import Check, If, StepError, Wait, dump_steps, parse_steps
from src.step.result import FACTS, FACT_TEXT, MENU_DOTS
from tests.test_claims import MENU, screen
from tests.test_routine_blocks import PRESETS, SPECS, Clock, FakeChild, FakeRoutine, v2

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestRegistry(unittest.TestCase):

    def test_every_fact_a_check_writes_is_known_and_has_words(self):
        for probe in K.CHECKS.values():
            for name in probe.facts:
                self.assertIn(name, FACTS)
                for value in FACTS[name]:
                    self.assertIn((name, value), FACT_TEXT)

    def test_each_fact_comes_from_one_check(self):
        names = [n for p in K.CHECKS.values() for n in p.facts]
        self.assertEqual(len(names), len(set(names)))

    def test_probes_for_picks_only_the_checks_needed(self):
        self.assertEqual([p.name for p in K.probes_for([MENU_DOTS])], ['主菜单红点'])
        self.assertEqual([p.name for p in K.probes_for(['密函还有', MENU_DOTS, '有无尽委托'])],
                         ['委托密函', '主菜单红点'])

    def test_the_registry_does_not_pull_in_the_game(self):
        with open(os.path.join(ROOT, 'src/routine/checks.py'), encoding='utf-8') as f:
            tree = ast.parse(f.read())
        mods = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        mods |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        self.assertEqual(set(), {m for m in mods if m.startswith('src.') and not m.startswith('src.step')})


class TestParseChecks(unittest.TestCase):

    def check_error(self, raw, *fragments):
        with self.assertRaises(StepError) as ctx:
            parse_steps(raw, SPECS, PRESETS)
        for fragment in fragments:
            self.assertIn(fragment, str(ctx.exception))

    def test_unknown_check_lists_the_known_ones(self):
        self.check_error(v2({'check': '天气'}), '天气', '委托密函', '主菜单红点')

    def test_both_checks_round_trip(self):
        parsed = [Check('委托密函'), Check('主菜单红点'), Wait(until=((MENU_DOTS, '否'),), every=10, most=60)]
        self.assertEqual(parse_steps(dump_steps(parsed), SPECS, PRESETS), parsed)

    def test_waiting_on_a_check_without_rotation_needs_an_interval(self):
        self.check_error(v2({'wait': {'until': [[MENU_DOTS, '否']], 'most': 60}}), '主菜单红点', '隔几分钟')

    def test_waiting_on_the_last_result_is_refused(self):
        self.check_error(v2({'wait': {'until': [['上一步结果', '跑了']], 'most': 10}}), '上一步结果')

    def test_a_condition_needs_something_that_writes_it(self):
        when = {'if': [[MENU_DOTS, '是']], 'then': '结束流程'}
        self.check_error(v2({'check': '委托密函'}, when), MENU_DOTS, '检查主菜单红点')
        parse_steps(v2({'check': '主菜单红点'}, when), SPECS, PRESETS)
        parse_steps(v2({'wait': {'until': [[MENU_DOTS, '否']], 'every': 5, 'most': 30}}, when), SPECS, PRESETS)

    def test_a_wait_writes_everything_its_check_reads(self):
        parse_steps(v2({'wait': {'until': [['密函还有', '是']], 'most': 60}},
                       {'if': [['有无尽委托', '否']], 'then': '结束流程'}), SPECS, PRESETS)


class FakeGame:
    def __init__(self, letters, dots):
        self.letters_seen, self.dots_seen = list(letters), list(dots)
        self.calls = []

    def world(self):
        self.calls.append('world')

    def letters(self):
        self.calls.append('letters')
        return self.letters_seen.pop(0) if len(self.letters_seen) > 1 else self.letters_seen[0]

    def menu_dots(self):
        self.calls.append('menu_dots')
        return self.dots_seen.pop(0) if len(self.dots_seen) > 1 else self.dots_seen[0]


DOTS, NO_DOTS = {MENU_DOTS: '是'}, {MENU_DOTS: '否'}
LETTERS = {'有无尽委托': '是', '密函还有': '是'}


class TestRunChecks(unittest.TestCase):

    def run_blocks(self, steps, tasks=None, letters=(LETTERS,), dots=(DOTS,)):
        self.clock = Clock()
        self.routine = FakeRoutine(self.clock)
        self.game = FakeGame(letters, dots)
        return run_steps(self.routine, steps, tasks or {}, game=self.game, clock=self.clock)

    def test_a_check_reads_only_its_own_screen(self):
        results = self.run_blocks([Check('主菜单红点')])
        self.assertEqual(self.game.calls, ['menu_dots'])
        self.assertEqual(results[0].line(), '第 1 步 检查主菜单红点：主菜单有红点')

    def test_the_letter_check_still_reads_the_same(self):
        results = self.run_blocks([Check()])
        self.assertEqual(self.game.calls, ['letters'])
        self.assertEqual(results[0].line(), '第 1 步 检查委托密函：有无尽委托，还有密函')

    def test_a_condition_on_the_check_steers_the_routine(self):
        daily = FakeChild('日常领奖')
        self.run_blocks([Check('主菜单红点'), If(((MENU_DOTS, '否'),), '结束流程'), Check()], {'Daily': daily},
                        dots=(NO_DOTS,))
        self.assertEqual(self.game.calls, ['menu_dots'])

    def test_a_wait_on_both_reads_both_each_time(self):
        until = ((MENU_DOTS, '否'), ('有无尽委托', '否'))
        self.run_blocks([Wait(until=until, every=10, most=60)], dots=(DOTS, NO_DOTS))
        self.assertEqual(self.game.calls, ['letters', 'menu_dots', 'world', 'letters', 'menu_dots'])


class FakeNav:
    def __init__(self, frames):
        self.gone = []
        self.b = self
        self.frames = list(frames)
        self.slept = 0

    def go(self, target):
        self.gone.append(type(target).__name__)

    def read(self):
        return self.frames.pop(0) if len(self.frames) > 1 else self.frames[0]

    def sleep(self, seconds):
        self.slept += seconds


class TestReadingMenuDots(unittest.TestCase):

    def test_a_dot_on_any_reward_tile(self):
        nav = FakeNav([screen(MENU, dots=[(0.313, 0.621)])])
        self.assertEqual(Game(lambda: nav).menu_dots(), DOTS)
        self.assertEqual(nav.gone, ['MainMenu'])

    def test_no_dot(self):
        self.assertEqual(Game(lambda: FakeNav([screen(MENU)])).menu_dots(), NO_DOTS)

    def test_waits_for_the_tiles_to_be_drawn(self):
        nav = FakeNav([screen(), screen(MENU, dots=[(0.121, 0.507)])])
        self.assertEqual(Game(lambda: nav).menu_dots(), DOTS)
        self.assertGreater(nav.slept, 0)

    def test_gives_up_when_the_tiles_never_show(self):
        from src.nav import NavError
        with self.assertRaises(NavError):
            Game(lambda: FakeNav([screen()])).menu_dots()


if __name__ == '__main__':
    unittest.main()
