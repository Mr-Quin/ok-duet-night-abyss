# 流程步骤的解析和检查
import unittest

from src.routine.steps import (PresetSpec, PresetStep, Step, StepError, TaskSpec, dump_steps, parse_steps,
                               spec_of)
from src.step.result import ENDLESS, LETTERS_LEFT

SPECS = {
    'AutoDailyClaimTask': TaskSpec('AutoDailyClaimTask', '日常领奖', {'历练': True, '声名': True}),
    'AutoNightbookTask': TaskSpec(
        'AutoNightbookTask', '自动夜航手册',
        {'刷几次': 0, '每局轮次': 3, '超时时间': 90.0, '来源': '夜航手册'},
        {'来源': {'type': 'drop_down', 'options': ['夜航手册', '委托', '委托密函']}, '每局轮次': {'min': 1, 'max': 10}}),
    'AutoFishTask': TaskSpec('AutoFishTask', '自动钓鱼', {}),
    'RoutineTask': TaskSpec('RoutineTask', '流程', {}),
}

def letters_from_the_letter_source(settings):
    return (ENDLESS, LETTERS_LEFT) if settings.get('来源') == '委托密函' else ()


PRESETS = {'刷魔之楔': PresetSpec('刷魔之楔', 'AutoNightbookTask', {'来源': '夜航手册'}, letters_from_the_letter_source),
           '自动夜航手册': PresetSpec('自动夜航手册', 'AutoNightbookTask', {}, letters_from_the_letter_source)}


def steps(*items):
    return {'version': 1, 'steps': list(items)}


class TestParseSteps(unittest.TestCase):

    def check_error(self, raw, *fragments):
        with self.assertRaises(StepError) as ctx:
            parse_steps(raw, SPECS, PRESETS)
        for fragment in fragments:
            self.assertIn(fragment, str(ctx.exception))

    def test_valid_steps_keep_order_and_overrides(self):
        parsed = parse_steps(steps(
            {'task': 'AutoNightbookTask', 'overrides': {'刷几次': 1, '来源': '委托'}},
            {'task': 'AutoDailyClaimTask'},
        ), SPECS, PRESETS)
        self.assertEqual(parsed, [PresetStep('自动夜航手册', {'刷几次': 1, '来源': '委托'}),
                                  Step('AutoDailyClaimTask', {})])

    def test_duplicate_steps_are_allowed(self):
        parsed = parse_steps(steps({'task': 'AutoDailyClaimTask'}, {'task': 'AutoDailyClaimTask'}), SPECS)
        self.assertEqual(len(parsed), 2)

    def test_round_trips_through_dump(self):
        parsed = [PresetStep('自动夜航手册', {'刷几次': 2}), Step('AutoDailyClaimTask', {})]
        self.assertEqual(parse_steps(dump_steps(parsed), SPECS, PRESETS), parsed)

    def test_int_accepted_for_float_setting(self):
        parsed = parse_steps(steps({'task': 'AutoNightbookTask', 'overrides': {'超时时间': 120}}), SPECS, PRESETS)
        self.assertEqual(parsed[0].overrides['超时时间'], 120.0)

    def test_unknown_task(self):
        self.check_error(steps({'task': 'NoSuchTask'}), '第 1 步', 'NoSuchTask')

    def test_task_not_on_allowlist(self):
        self.check_error(steps({'task': 'AutoFishTask'}), '自动钓鱼', '不支持放进流程')

    def test_routine_inside_routine(self):
        self.check_error(steps({'task': 'AutoDailyClaimTask'}, {'task': 'RoutineTask'}), '第 2 步', '不支持放进流程')

    def test_unknown_setting(self):
        self.check_error(steps({'task': 'AutoDailyClaimTask', 'overrides': {'协会X': True}}), '协会X', '没有设置')

    def test_bad_types(self):
        self.check_error(steps({'task': 'AutoNightbookTask', 'overrides': {'刷几次': '1'}}), '刷几次', 'int')
        self.check_error(steps({'task': 'AutoNightbookTask', 'overrides': {'刷几次': True}}), '刷几次', 'int')
        self.check_error(steps({'task': 'AutoDailyClaimTask', 'overrides': {'历练': 1}}), '历练', 'bool')
        self.check_error(steps({'task': 'AutoNightbookTask', 'overrides': {'来源': 1}}), '来源', 'str')

    def test_option_not_in_drop_down(self):
        self.check_error(steps({'task': 'AutoNightbookTask', 'overrides': {'来源': '密函'}}), '来源', '不在可选项里')

    def test_out_of_range(self):
        self.check_error(steps({'task': 'AutoNightbookTask', 'overrides': {'每局轮次': 0}}), '每局轮次', '超出 1 到 10')
        self.check_error(steps({'task': 'AutoNightbookTask', 'overrides': {'每局轮次': 11}}), '每局轮次', '超出 1 到 10')

    def test_bad_shape(self):
        self.check_error([], '字典')
        self.check_error({'version': 3, 'steps': []}, '版本')
        self.check_error({'version': 1, 'steps': {}}, '列表')
        self.check_error(steps('AutoDailyClaimTask'), '第 1 步', 'task')
        self.check_error(steps({'task': 'AutoDailyClaimTask', 'overrides': []}), 'overrides')


class TestMigratedTask(unittest.TestCase):

    def test_the_nightbook_task_step_reads_as_its_preset(self):
        parsed = parse_steps(steps({'task': 'AutoNightbookTask', 'overrides': {'超时时间': 120}},
                                   {'task': 'AutoNightbookTask'}), SPECS, PRESETS)
        self.assertEqual(parsed, [PresetStep('自动夜航手册', {'超时时间': 120.0}), PresetStep('自动夜航手册', {})])

    def test_it_is_saved_in_the_preset_form(self):
        parsed = parse_steps(steps({'task': 'AutoNightbookTask', 'overrides': {'刷几次': 1}}), SPECS, PRESETS)
        self.assertEqual(dump_steps(parsed)['steps'], [{'preset': '自动夜航手册', 'overrides': {'刷几次': 1}}])

    def test_the_overrides_are_still_checked_against_the_task(self):
        for overrides, text in (({'刷几次': '1'}, 'int'), ({'没有': 1}, '没有设置'), ({'每局轮次': 0}, '超出 1 到 10')):
            with self.subTest(overrides=overrides), self.assertRaisesRegex(StepError, text):
                parse_steps(steps({'task': 'AutoNightbookTask', 'overrides': overrides}), SPECS, PRESETS)

    def test_settings_moved_into_the_routine_are_dropped(self):
        for overrides in ({'没有密函就跳过': True}, {'没有密函就跳过': False}, {'等委托最多几小时': 0}):
            with self.subTest(overrides=overrides):
                parsed = parse_steps(steps({'task': 'AutoNightbookTask', 'overrides': dict(overrides, 刷几次=1)},
                                           {'preset': '刷魔之楔', 'overrides': overrides}), SPECS, PRESETS)
                self.assertEqual(parsed, [PresetStep('自动夜航手册', {'刷几次': 1}), PresetStep('刷魔之楔', {})])

    def test_waiting_inside_the_preset_now_has_to_be_a_routine_step(self):
        with self.assertRaisesRegex(StepError, '第 1 步.*等到有无尽委托'):
            parse_steps(steps({'task': 'AutoNightbookTask', 'overrides': {'等委托最多几小时': 2}}), SPECS, PRESETS)

    def test_without_the_preset_the_error_names_it(self):
        with self.assertRaisesRegex(StepError, '自动夜航手册'):
            parse_steps(steps({'task': 'AutoNightbookTask'}), SPECS, {})


class TestPresetSteps(unittest.TestCase):

    def parse(self, *items):
        return parse_steps(steps(*items), SPECS, PRESETS)

    def test_a_step_can_name_a_preset_with_its_own_overrides(self):
        parsed = self.parse({'preset': '刷魔之楔', 'overrides': {'刷几次': 2}})
        self.assertEqual(parsed, [PresetStep('刷魔之楔', {'刷几次': 2})])

    def test_round_trips_through_dump(self):
        parsed = [PresetStep('刷魔之楔', {'刷几次': 2}), Step('AutoDailyClaimTask', {})]
        self.assertEqual(parse_steps(dump_steps(parsed), SPECS, PRESETS), parsed)

    def test_overrides_are_checked_against_the_task_that_runs_the_preset(self):
        with self.assertRaises(StepError) as ctx:
            self.parse({'preset': '刷魔之楔', 'overrides': {'每局轮次': 0}})
        self.assertIn('超出 1 到 10', str(ctx.exception))

    def test_unknown_preset(self):
        with self.assertRaises(StepError) as ctx:
            self.parse({'preset': '没有这个'})
        self.assertIn('找不到预设', str(ctx.exception))

    def test_a_preset_whose_task_is_missing(self):
        presets = {'钓鱼': PresetSpec('钓鱼', 'NoSuchTask', {})}
        with self.assertRaises(StepError) as ctx:
            parse_steps(steps({'preset': '钓鱼'}), SPECS, presets)
        self.assertIn('NoSuchTask', str(ctx.exception))

    def test_a_preset_that_reads_letters_allows_later_letter_conditions(self):
        parsed = self.parse({'loop': {'times': 3}, 'steps': [
            {'preset': '刷魔之楔', 'overrides': {'来源': '委托密函'}},
            {'if': [['密函还有', '否']], 'then': '结束循环'}]})
        self.assertEqual(len(parsed[0].steps), 2)

    def test_a_preset_that_does_not_read_letters_does_not(self):
        with self.assertRaisesRegex(StepError, '要先检查委托密函'):
            self.parse({'loop': {'times': 3}, 'steps': [
                {'preset': '刷魔之楔'}, {'if': [['密函还有', '否']], 'then': '结束循环'}]})

    def test_a_nightbook_task_step_on_the_book_source_does_not_either(self):
        with self.assertRaisesRegex(StepError, '要先检查委托密函'):
            parse_steps(steps({'task': 'AutoNightbookTask'}, {'if': [['密函还有', '否']], 'then': '结束流程'}),
                        SPECS, PRESETS)


class TestSpecOf(unittest.TestCase):

    def test_reads_task_attributes(self):
        class AutoDailyClaimTask:
            name = '日常领奖'
            default_config = {'历练': True}
            config_type = None

        spec = spec_of(AutoDailyClaimTask())
        self.assertEqual(spec, TaskSpec('AutoDailyClaimTask', '日常领奖', {'历练': True}, {}))


if __name__ == '__main__':
    unittest.main()
