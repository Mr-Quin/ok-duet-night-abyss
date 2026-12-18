# 「如果」带一串步骤：条件成立才跑里面的步骤，里面的步骤和外面的一样解析、编号、写事实
import unittest

from src.routine.runner import run_steps
from src.routine.steps import Check, If, Loop, Step, StepError, describe, dump_steps, parse_steps
from src.step.result import MENU_DOTS
from tests.test_routine_blocks import NO_LETTERS, PRESETS, SPECS, Clock, FakeChild, FakeRoutine, v2
from tests.test_routine_checks import DOTS, LETTERS, NO_DOTS, FakeGame

DAILY = {'task': 'AutoDailyClaimTask'}
HAS_DOTS = ((MENU_DOTS, '是'),)


class TestParseIfSteps(unittest.TestCase):

    def check_error(self, raw, *fragments):
        with self.assertRaises(StepError) as ctx:
            parse_steps(raw, SPECS, PRESETS)
        for fragment in fragments:
            self.assertIn(fragment, str(ctx.exception))

    def test_round_trips_at_the_top_and_inside_a_loop(self):
        parsed = [
            Check('主菜单红点'),
            If(HAS_DOTS, steps=(Step('AutoDailyClaimTask'),)),
            Loop((Check('主菜单红点'), If(HAS_DOTS, steps=(Step('AutoDailyClaimTask'), If(NO_LETTERS, '结束循环'))),
                  Check()), times=3),
        ]
        raw = dump_steps(parsed)
        self.assertEqual(raw['steps'][1], {'if': [[MENU_DOTS, '是']], 'steps': [{'task': 'AutoDailyClaimTask',
                                                                                  'overrides': {}}]})
        self.assertEqual(parse_steps(raw, SPECS, PRESETS), parsed)

    def test_either_an_action_or_steps(self):
        when = [[MENU_DOTS, '是']]
        self.check_error(v2({'check': '主菜单红点'}, {'if': when, 'then': '结束流程', 'steps': [DAILY]}),
                         '第 2 步', '只能选一个')
        self.check_error(v2({'check': '主菜单红点'}, {'if': when}), '第 2 步', '结束流程')
        self.check_error(v2({'check': '主菜单红点'}, {'if': when, 'steps': []}), '第 2 步', '里没有步骤')

    def test_steps_inside_are_checked_and_numbered(self):
        self.check_error(v2({'check': '主菜单红点'}, {'if': [[MENU_DOTS, '是']], 'steps': [DAILY, {'task': 'Nope'}]}),
                         '第 2.2 步', 'Nope')

    def test_loop_actions_inside_need_a_loop_around(self):
        self.check_error(v2({'check': '委托密函'},
                            {'if': [[MENU_DOTS, '是']], 'steps': [{'if': [['密函还有', '否']], 'then': '结束循环'}]},
                            {'check': '主菜单红点'}), '只能放在循环里')
        parse_steps(v2({'loop': {'times': 2}, 'steps': [
            {'check': '委托密函'},
            {'if': [['密函还有', '是']], 'steps': [{'if': [['有无尽委托', '否']], 'then': '下一轮'}, DAILY]}]}),
            SPECS, PRESETS)

    def test_a_check_inside_counts_for_conditions_outside(self):
        parse_steps(v2({'if': [['上一步结果', '跑了']], 'steps': [{'check': '主菜单红点'}]},
                       {'if': [[MENU_DOTS, '是']], 'steps': [DAILY]}), SPECS, PRESETS)
        self.check_error(v2({'if': [['上一步结果', '跑了']], 'steps': [{'if': [[MENU_DOTS, '是']], 'steps': [DAILY]}]}),
                         MENU_DOTS, '检查主菜单红点')

    def test_an_if_does_not_count_as_a_loop_level(self):
        inner = {'loop': {'times': 2}, 'steps': [DAILY]}
        parse_steps(v2({'loop': {'times': 2}, 'steps': [{'if': [['上一步结果', '跑了']], 'steps': [inner]}]}), SPECS)
        self.check_error(v2({'loop': {'times': 2}, 'steps': [{'if': [['上一步结果', '跑了']], 'steps': [
            {'loop': {'times': 2}, 'steps': [inner]}]}]}), '最多嵌套两层')

    def test_reads_as_words(self):
        self.assertEqual(describe(If(HAS_DOTS, steps=(Step('AutoDailyClaimTask'),))), '如果主菜单有红点，则：')


class TestRunIfSteps(unittest.TestCase):

    def run_blocks(self, steps, tasks, dots=(DOTS,), letters=(LETTERS,)):
        self.clock = Clock()
        self.routine = FakeRoutine(self.clock)
        self.game = FakeGame(letters, dots)
        return run_steps(self.routine, steps, tasks, game=self.game, clock=self.clock)

    def test_runs_the_steps_only_when_the_condition_holds(self):
        daily = FakeChild('日常领奖')
        steps = [Check('主菜单红点'), If(HAS_DOTS, steps=(Step('Daily'),))]
        results = self.run_blocks(steps, {'Daily': daily})
        self.assertEqual(daily.count, 1)
        self.assertEqual([r.index for r in results], ['1', '2.1'])
        self.run_blocks(steps, {'Daily': daily}, dots=(NO_DOTS,))
        self.assertEqual(daily.count, 1)

    def test_the_last_result_inside_is_seen_after(self):
        daily, after = FakeChild('日常领奖'), FakeChild('之后')
        self.run_blocks([Check('主菜单红点'), If(HAS_DOTS, steps=(Step('Daily'),)),
                         If((('上一步结果', '跑了'),), steps=(Step('After'),))], {'Daily': daily, 'After': after})
        self.assertEqual((daily.count, after.count), (1, 1))

    def test_a_break_inside_ends_the_loop_around_it(self):
        book = FakeChild('自动夜航手册')
        daily = FakeChild('日常领奖')
        steps = [Loop((Check('主菜单红点'), If(HAS_DOTS, steps=(Step('Daily'), If(HAS_DOTS, '结束循环'))),
                       Step('Book')), times=3)]
        self.run_blocks(steps, {'Daily': daily, 'Book': book})
        self.assertEqual((daily.count, book.count), (1, 0))

    def test_says_when_it_skips(self):
        self.run_blocks([Check('主菜单红点'), If(HAS_DOTS, steps=(Step('Daily'),))], {'Daily': FakeChild('日常领奖')},
                        dots=(NO_DOTS,))
        self.assertIn('条件不满足', '\n'.join(self.routine.logs))


if __name__ == '__main__':
    unittest.main()
