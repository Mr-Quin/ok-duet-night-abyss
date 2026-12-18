# 带设置的检查：看委托密函的哪一栏、找哪种无尽委托；等待也带同样的设置
import unittest

from src.preset import nightbook as B
from src.routine import checks as K
from src.routine.game import Game, letter_facts
from src.routine.runner import run_steps
from src.routine.steps import Check, StepError, Wait, describe, dump_steps, parse_steps
from tests.test_routine_blocks import PRESETS, SPECS, Clock, FakeRoutine, FakeNav, board, v2

OFFERED = (('有无尽委托', '是'),)
DEFENCE = {'密函委托': '扼守'}


class TestDeclaredArgs(unittest.TestCase):

    def test_the_letter_check_takes_a_column_and_a_mode(self):
        params = K.CHECKS['委托密函'].params
        self.assertEqual(params.defaults(), {'密函': '任意', '密函委托': '任意'})
        for name in ('密函', '密函委托'):
            self.assertEqual(params.params[name].options, B.SIGNATURE.params[name].options)

    def test_the_menu_check_takes_nothing(self):
        self.assertEqual(K.CHECKS['主菜单红点'].params.defaults(), {})


class TestParseArgs(unittest.TestCase):

    def check_error(self, raw, *fragments):
        with self.assertRaises(StepError) as ctx:
            parse_steps(raw, SPECS, PRESETS)
        for fragment in fragments:
            self.assertIn(fragment, str(ctx.exception))

    def test_a_check_with_args_round_trips(self):
        raw = v2({'check': '委托密函', 'with': {'密函': '武器', '密函委托': '扼守'}})
        parsed = parse_steps(raw, SPECS, PRESETS)
        self.assertEqual(parsed, [Check('委托密函', {'密函': '武器', '密函委托': '扼守'})])
        self.assertEqual(dump_steps(parsed), raw)

    def test_a_check_without_args_is_saved_as_before(self):
        self.assertEqual(dump_steps([Check('主菜单红点')])['steps'], [{'check': '主菜单红点'}])

    def test_an_arg_the_check_does_not_take(self):
        self.check_error(v2({'check': '主菜单红点', 'with': {'密函': '武器'}}), '第 1 步', '主菜单红点', '密函')

    def test_a_value_not_on_the_list(self):
        self.check_error(v2({'check': '委托密函', 'with': {'密函委托': '驱离'}}), '第 1 步', '密函委托', '扼守')

    def test_args_must_be_a_dict(self):
        self.check_error(v2({'check': '委托密函', 'with': ['武器']}), '第 1 步', '字典')

    def test_a_wait_carries_args_for_its_check(self):
        raw = v2({'wait': {'until': [['有无尽委托', '是']], 'every': 0, 'most': 70, 'with': DEFENCE}})
        parsed = parse_steps(raw, SPECS, PRESETS)
        self.assertEqual(parsed, [Wait(until=OFFERED, most=70, args=DEFENCE)])
        self.assertEqual(dump_steps(parsed), raw)

    def test_a_wait_without_args_is_saved_as_before(self):
        saved = dump_steps([Wait(until=OFFERED, most=70)])['steps'][0]
        self.assertEqual(saved, {'wait': {'until': [['有无尽委托', '是']], 'every': 0, 'most': 70}})

    def test_a_wait_arg_must_belong_to_a_check_it_reads(self):
        self.check_error(v2({'wait': {'until': [['主菜单有红点', '否']], 'every': 5, 'most': 30,
                                      'with': {'密函': '武器'}}}), '第 1 步', '密函')

    def test_describe_names_the_args(self):
        self.assertEqual(describe(Check('委托密函', {'密函': '武器', '密函委托': '扼守'})),
                         '检查委托密函（密函：武器，密函委托：扼守）')
        self.assertEqual(describe(Wait(until=OFFERED, most=70, args=DEFENCE)),
                         '等到有无尽委托（密函委托：扼守；每次轮换后检查，最多等 70 分钟）')


class FakeGame:
    def __init__(self, *seen):
        self.seen = list(seen)
        self.calls = []

    def world(self):
        self.calls.append(('world', {}))

    def letters(self, **args):
        self.calls.append(('letters', args))
        return self.seen.pop(0) if len(self.seen) > 1 else self.seen[0]

    def menu_dots(self, **args):
        self.calls.append(('menu_dots', args))
        return {'主菜单有红点': '否'}


class TestRunWithArgs(unittest.TestCase):

    def run_blocks(self, steps, *seen):
        self.clock = Clock()
        self.game = FakeGame(*seen)
        return run_steps(FakeRoutine(self.clock), steps, {}, game=self.game, clock=self.clock)

    def test_a_check_hands_its_args_to_the_game(self):
        results = self.run_blocks([Check('委托密函', DEFENCE)], {'有无尽委托': '否', '密函还有': '是'})
        self.assertEqual(self.game.calls, [('letters', DEFENCE)])
        self.assertEqual(results[0].line(), '第 1 步 检查委托密函（密函委托：扼守）：没有无尽委托，还有密函')

    def test_a_wait_hands_its_args_to_the_check_each_time(self):
        until = (('有无尽委托', '是'), ('主菜单有红点', '是'))
        self.run_blocks([Wait(until=until, every=10, most=30, args=DEFENCE)],
                        {'有无尽委托': '否', '密函还有': '是'}, {'有无尽委托': '是', '密函还有': '是'})
        self.assertEqual(self.game.calls, [('letters', DEFENCE), ('menu_dots', {}), ('world', {}),
                                           ('letters', DEFENCE), ('menu_dots', {})])


def letters_board():
    return board(('角色', 0.15, 0.4), ('持有数 3', 0.15, 0.43), ('探险/无尽', 0.1, 0.72),
                 ('武器', 0.37, 0.4), ('持有数 0', 0.37, 0.43), ('扼守/无尽', 0.32, 0.72),
                 ('魔之楔', 0.6, 0.4), ('持有数 5', 0.6, 0.43), ('驱离', 0.55, 0.72))


class TestReadingOneColumn(unittest.TestCase):

    def test_any_column_any_endless(self):
        self.assertEqual(letter_facts(letters_board()), {'有无尽委托': '是', '密函还有': '是'})

    def test_a_mode_only_in_a_column_without_letters(self):
        self.assertEqual(letter_facts(letters_board(), 密函委托='扼守'), {'有无尽委托': '否', '密函还有': '是'})

    def test_one_column_with_letters_and_the_mode(self):
        self.assertEqual(letter_facts(letters_board(), 密函='角色', 密函委托='探险'),
                         {'有无尽委托': '是', '密函还有': '是'})

    def test_one_column_without_letters(self):
        self.assertEqual(letter_facts(letters_board(), 密函='武器'), {'有无尽委托': '否', '密函还有': '否'})

    def test_one_column_without_the_mode(self):
        self.assertEqual(letter_facts(letters_board(), 密函='魔之楔'), {'有无尽委托': '否', '密函还有': '是'})

    def test_a_column_whose_name_was_not_read_is_not_taken_as_empty(self):
        scr = board(('角色', 0.15, 0.4), ('持有数 3', 0.15, 0.43), ('探险/无尽', 0.1, 0.72))
        self.assertIsNone(letter_facts(scr, 密函='武器'))

    def test_the_game_passes_the_args_on(self):
        nav = FakeNav([letters_board()])
        self.assertEqual(Game(lambda: nav).letters(密函='武器'), {'有无尽委托': '否', '密函还有': '否'})


if __name__ == '__main__':
    unittest.main()
