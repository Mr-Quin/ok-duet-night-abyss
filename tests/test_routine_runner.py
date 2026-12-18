# 流程按顺序跑子任务：临时设置不落盘、停止交给流程、失败后停或继续、失败后按设置关游戏、没密函时按设置跳过
import json
import sys
import unittest
from unittest import mock

from ok.task.exceptions import FinishedException, TaskDisabledException
from ok.test.TaskTestCase import TaskTestCase

from src.config import config
from src.nav import NoLetters, NotOffered
from src.preset import nightbook
from src.routine.preflight import ANTI_CHEAT, LOGIN_REQUIRED, Blocked
from src.routine.runner import StepFailed, run_steps
from src.routine.steps import PresetSpec, PresetStep, Step, parse_steps, spec_of
from src.step.result import Failed, Result
from src.tasks.fullauto import RoutineTask as R
from src.tasks.fullauto.AutoDailyClaimTask import AutoDailyClaimTask
from src.tasks.fullauto.AutoNightbookTask import AutoNightbookTask


class SavedConfig(dict):
    def __init__(self, *args):
        super().__init__(*args)
        self.writes = []

    def __setitem__(self, key, value):
        self.writes.append(key)
        super().__setitem__(key, value)


class FakeRoutine:
    def __init__(self):
        self.info = {}
        self.logs = []

    def log_info(self, message, notify=False, screenshot=False):
        self.logs.append(message)


class FakeChild:
    def __init__(self, name, action=None):
        self.name = name
        self.config = SavedConfig({'刷几次': 0})
        self.info = {'own': True}
        self.evidence = None
        self.action = action
        self.seen = []
        self.calls = []
        self.sink = self.sunk_info = None

    def run(self):
        self.seen.append((dict(self.config), self.info))
        if self.action:
            return self.action()

    def call_preset(self, name, args, checkpoint=None, info=None):
        self.calls.append((name, args))
        self.sink, self.sunk_info = checkpoint, info
        if self.action:
            return self.action()


def boom():
    raise Exception('没找到关卡')


class TestRunSteps(unittest.TestCase):

    def setUp(self):
        self.routine = FakeRoutine()

    def test_a_result_says_what_the_task_reported(self):
        book = FakeChild('自动夜航手册', lambda: Result(note='打完 1 局（48 轮）'))
        results = run_steps(self.routine, [Step('Book')], {'Book': book})
        self.assertEqual(results[0].line(), '第 1 步 自动夜航手册：打完 1 局（48 轮）')

    def test_a_failed_result_keeps_what_happened_before_the_failure(self):
        def lose():
            raise Failed('没找到关卡', note='1 局失败（打完 48 轮）')
        book = FakeChild('自动夜航手册', lose)
        with self.assertRaises(StepFailed) as ctx:
            run_steps(self.routine, [Step('Book')], {'Book': book})
        self.assertEqual(ctx.exception.results[0].line(), '第 1 步 自动夜航手册失败：没找到关卡；1 局失败（打完 48 轮）')

    def test_a_step_starts_by_saying_what_it_will_do(self):
        class Described(FakeChild):
            def summary(self, settings):
                return f"打 {settings['刷几次']} 局"
        run_steps(self.routine, [Step('Book', {'刷几次': 2})], {'Book': Described('自动夜航手册')})
        self.assertIn('第 1 步开始：自动夜航手册（打 2 局）', self.routine.logs)

    def test_the_summary_has_one_line_per_step_with_the_last_run_of_repeated_ones(self):
        from src.routine.runner import StepResult, summary
        results = [StepResult('1', '检查委托密函', note='有无尽委托，还有密函'),
                   StepResult('2.1', '自动夜航手册', note='打完 1 局（20 轮）'),
                   StepResult('2.1', '自动夜航手册', note='没有开打', outcome='跳过'),
                   StepResult('3', '日常领奖', note='领了协会、声名')]
        self.assertEqual(summary(results), ['第 1 步 检查委托密函：有无尽委托，还有密函',
                                            '第 2.1 步 自动夜航手册（第 2 次）：跳过，没有开打',
                                            '第 3 步 日常领奖：领了协会、声名'])

    def test_runs_in_order_with_overrides_that_do_not_persist(self):
        order = []
        book = FakeChild('自动夜航手册', lambda: order.append('book'))
        daily = FakeChild('日常领奖', lambda: order.append('daily'))
        saved = book.config
        results = run_steps(self.routine, [Step('Book', {'刷几次': 1}), Step('Daily')],
                            {'Book': book, 'Daily': daily})
        self.assertEqual(order, ['book', 'daily'])
        self.assertEqual(book.seen[0][0], {'刷几次': 1})
        self.assertIs(book.seen[0][1], self.routine.info)
        self.assertIs(book.config, saved)
        self.assertEqual(saved, {'刷几次': 0})
        self.assertEqual(saved.writes, [])
        self.assertEqual(book.info, {'own': True})
        self.assertTrue(all(r.ok for r in results))
        self.assertIn('第 1 步 自动夜航手册：完成', self.routine.logs)

    def test_a_preset_step_calls_the_preset_with_its_overrides_and_leaves_the_task_alone(self):
        book = FakeChild('自动夜航手册')
        saved, info = book.config, book.info
        presets = {'刷魔之楔': PresetSpec('刷魔之楔', 'Book', {'等级': 'Lv.65', '刷几次': 5})}
        overrides = {'刷几次': 1}
        results = run_steps(self.routine, [PresetStep('刷魔之楔', overrides)], {'Book': book}, presets=presets)
        self.assertEqual(book.calls, [('刷魔之楔', {'刷几次': 1})])
        self.assertIsNot(book.calls[0][1], overrides)
        self.assertIs(book.config, saved)
        self.assertEqual(saved, {'刷几次': 0})
        self.assertEqual(saved.writes, [])
        self.assertIs(book.info, info)
        self.assertEqual(book.info, {'own': True})
        self.assertIsNone(book.evidence)
        self.assertEqual(results[0].title, '刷魔之楔')

    def test_a_preset_step_sends_its_checkpoints_and_progress_to_the_routine(self):
        self.routine.evidence = FakeEvidence()
        book = FakeChild('自动夜航手册')

        def play():
            book.sink('run1-start', '第 1 局开始')
        book.action = play
        presets = {'刷魔之楔': PresetSpec('刷魔之楔', 'Book', {})}
        run_steps(self.routine, [PresetStep('刷魔之楔')], {'Book': book}, presets=presets)
        self.assertIs(book.sunk_info, self.routine.info)
        self.assertEqual(self.routine.evidence.slugs, ['step1-start', 'run1-start', 'step1-done'])
        self.assertIn('第 1 局开始', self.routine.logs)

    def test_a_preset_step_starts_by_saying_what_the_merged_settings_will_do(self):
        class Described(FakeChild):
            def summary(self, settings):
                return f"{settings['等级']}，打 {settings['刷几次']} 局"
        presets = {'刷魔之楔': PresetSpec('刷魔之楔', 'Book', {'等级': 'Lv.65', '刷几次': 5})}
        run_steps(self.routine, [PresetStep('刷魔之楔', {'刷几次': 1})], {'Book': Described('自动夜航手册')},
                  presets=presets)
        self.assertIn('第 1 步开始：刷魔之楔（Lv.65，打 1 局）', self.routine.logs)

    def test_config_restored_after_failure(self):
        book = FakeChild('自动夜航手册', boom)
        saved = book.config
        with self.assertRaises(StepFailed):
            run_steps(self.routine, [Step('Book', {'刷几次': 1})], {'Book': book})
        self.assertIs(book.config, saved)
        self.assertEqual(saved, {'刷几次': 0})

    def test_stop_and_finish_end_the_routine_even_with_keep_going(self):
        for exc in (TaskDisabledException, FinishedException):
            daily = FakeChild('日常领奖')

            def raise_exc():
                raise exc()

            with self.assertRaises(exc):
                run_steps(self.routine, [Step('Book'), Step('Daily')],
                          {'Book': FakeChild('自动夜航手册', raise_exc), 'Daily': daily}, keep_going=True,
                          stops=(TaskDisabledException, FinishedException))
            self.assertEqual(daily.seen, [])

    def test_failure_stops_by_default(self):
        daily = FakeChild('日常领奖')
        with self.assertRaises(StepFailed) as ctx:
            run_steps(self.routine, [Step('Book'), Step('Daily')],
                      {'Book': FakeChild('自动夜航手册', boom), 'Daily': daily})
        self.assertEqual(daily.seen, [])
        self.assertEqual(str(ctx.exception), '第 1 步 自动夜航手册失败：没找到关卡')

    def test_keep_going_runs_the_rest_then_reports_failure(self):
        daily = FakeChild('日常领奖')
        with self.assertRaises(StepFailed) as ctx:
            run_steps(self.routine, [Step('Book'), Step('Daily')],
                      {'Book': FakeChild('自动夜航手册', boom), 'Daily': daily}, keep_going=True)
        self.assertEqual(len(daily.seen), 1)
        self.assertEqual([r.ok for r in ctx.exception.results], [False, True])

    def test_each_step_records_into_the_routine_evidence(self):
        self.routine.evidence = FakeEvidence()
        during = []
        book = FakeChild('自动夜航手册')
        book.action = lambda: during.append(book.evidence)
        daily = FakeChild('日常领奖', boom)
        with self.assertRaises(StepFailed):
            run_steps(self.routine, [Step('Book'), Step('Daily')], {'Book': book, 'Daily': daily}, keep_going=True)
        self.assertEqual(during, [self.routine.evidence])
        self.assertIsNone(book.evidence)
        self.assertEqual(self.routine.evidence.slugs, ['step1-start', 'step1-done', 'step2-start', 'step2-failed'])


class FakeEvidence:
    def __init__(self):
        self.slugs = []
        self.texts = []
        self.folder = 'logs/runs/test'

    def record(self, slug, text, frame=None):
        self.slugs.append(slug)
        self.texts.append(text)


class FakeRoutineTask(FakeRoutine):
    def __init__(self, steps, tasks, exit_after=False, config_exit=False):
        super().__init__()
        self.config = {'失败后继续': False, 'Exit After Task': config_exit}
        self.exit_after_task = exit_after
        self.executor = mock.Mock()
        self.executor.device_manager.hwnd_window.exe_full_path = None
        self.key_config = {}
        self._steps = (steps, tasks)

    def steps(self):
        return self._steps

    def presets(self):
        return {}

    close_if_exit = R.RoutineTask.close_if_exit


class TestRoutineTaskRun(unittest.TestCase):

    def run_routine(self, task, preflight=None):
        self.evidence = FakeEvidence()
        with mock.patch.object(R, 'communicate') as communicate, \
                mock.patch.object(R, 'OkScriptDevice'), \
                mock.patch.object(R, 'Evidence', return_value=self.evidence), \
                mock.patch.object(R, 'wait_for_game', side_effect=preflight) as wait:
            try:
                R.RoutineTask.run(task)
            finally:
                self.quit = communicate.quit.emit
                self.waited = wait.called

    def test_a_finished_routine_leaves_its_checkpoints(self):
        self.run_routine(FakeRoutineTask([Step('Book')], {'Book': FakeChild('自动夜航手册')}))
        self.assertEqual(self.evidence.slugs, ['ready', 'step1-start', 'step1-done', 'end'])

    def test_the_end_says_what_each_step_did(self):
        book = FakeChild('自动夜航手册', lambda: Result(note='打完 1 局（50 轮）'))
        daily = FakeChild('日常领奖', lambda: Result(note='领了协会、声名'))
        self.run_routine(FakeRoutineTask([Step('Book'), Step('Daily')], {'Book': book, 'Daily': daily}))
        self.assertEqual(self.evidence.texts[-1], '流程完成，共 2 步：第 1 步 自动夜航手册：打完 1 局（50 轮）；'
                                                  '第 2 步 日常领奖：领了协会、声名')

    def test_an_unfinished_routine_also_lists_the_steps_that_did_run(self):
        daily = FakeChild('日常领奖', lambda: Result(note='领了协会'))
        with self.assertRaises(Exception):
            self.run_routine(FakeRoutineTask([Step('Daily'), Step('Book')],
                                             {'Daily': daily, 'Book': FakeChild('自动夜航手册', boom)}))
        self.assertEqual(self.evidence.texts[-1], '流程未完成（已执行 2 步）：第 1 步 日常领奖：领了协会；'
                                                  '第 2 步 自动夜航手册失败：没找到关卡')

    def test_a_blocked_start_is_recorded(self):
        with self.assertRaises(Exception):
            self.run_routine(FakeRoutineTask([Step('Book')], {'Book': FakeChild('自动夜航手册')}),
                             Blocked(LOGIN_REQUIRED, ['邮箱']))
        self.assertEqual(self.evidence.slugs, ['blocked'])

    def failing(self, **kwargs):
        return FakeRoutineTask([Step('Book')], {'Book': FakeChild('自动夜航手册', boom)}, **kwargs)

    def test_preflight_runs_before_the_steps(self):
        book = FakeChild('自动夜航手册')
        self.run_routine(FakeRoutineTask([Step('Book')], {'Book': book}))
        self.assertTrue(self.waited)
        self.assertEqual(len(book.seen), 1)

    def test_blocked_start_skips_steps_and_closes_when_exit_is_set(self):
        book = FakeChild('自动夜航手册')
        task = FakeRoutineTask([Step('Book')], {'Book': book}, exit_after=True)
        with self.assertRaisesRegex(Exception, 'login required'):
            self.run_routine(task, Blocked(LOGIN_REQUIRED, ['邮箱', '验证码']))
        self.assertEqual(book.seen, [])
        task.executor.device_manager.stop_hwnd.assert_called_once()
        self.quit.assert_called_once()
        self.assertTrue(any('邮箱 验证码' in line for line in task.logs))

    def test_anti_cheat_leaves_the_game_open_even_with_exit(self):
        task = FakeRoutineTask([Step('Book')], {'Book': FakeChild('自动夜航手册')}, exit_after=True)
        with self.assertRaisesRegex(Exception, 'anti-cheat'):
            self.run_routine(task, Blocked(ANTI_CHEAT, ['1-1812-4331003']))
        task.executor.device_manager.stop_hwnd.assert_not_called()
        self.quit.assert_not_called()

    def test_failure_closes_game_and_app_when_exit_is_set(self):
        for kwargs in ({'exit_after': True}, {'config_exit': True}):
            task = self.failing(**kwargs)
            with self.assertRaisesRegex(Exception, '没找到关卡'):
                self.run_routine(task)
            task.executor.device_manager.stop_hwnd.assert_called_once()
            self.quit.assert_called_once()

    def test_failure_leaves_game_open_without_exit(self):
        task = self.failing()
        with self.assertRaises(Exception):
            self.run_routine(task)
        task.executor.device_manager.stop_hwnd.assert_not_called()
        self.quit.assert_not_called()

    def test_keys_that_differ_from_the_game_stop_before_any_step(self):
        book = FakeChild('自动夜航手册')
        task = FakeRoutineTask([Step('Book')], {'Book': book}, exit_after=True)
        with mock.patch.object(R.bindings, 'check', return_value=['终结技：游戏里是 2，ok-dna 设的是 4']), \
                self.assertRaisesRegex(Exception, '终结技'):
            self.run_routine(task)
        self.assertEqual(book.seen, [])
        self.assertEqual(self.evidence.slugs, ['keys'])
        task.executor.device_manager.stop_hwnd.assert_called_once()

    def test_stop_does_not_close_the_game(self):
        def stop():
            raise TaskDisabledException()

        task = FakeRoutineTask([Step('Book')], {'Book': FakeChild('自动夜航手册', stop)}, exit_after=True)
        with self.assertRaises(TaskDisabledException):
            self.run_routine(task)
        task.executor.device_manager.stop_hwnd.assert_not_called()


def call_book(task, args=None):
    task.engine = lambda *a, **k: AutoNightbookTask.engine(task, *a, **k)
    return AutoNightbookTask.call_preset(task, '自动夜航手册', args or {})


class TestStoppingAStep(unittest.TestCase):

    def test_stopping_the_daily_claims_reaches_the_routine(self):
        task = mock.MagicMock(config={})
        with mock.patch.object(sys.modules[AutoDailyClaimTask.__module__], 'Claimer') as claimer:
            claimer.return_value.run.side_effect = TaskDisabledException()
            with self.assertRaises(TaskDisabledException):
                AutoDailyClaimTask.run(task)

    def test_stopping_the_nightbook_reaches_the_routine(self):
        task = mock.MagicMock(config={})
        module = sys.modules[AutoNightbookTask.__module__]
        with mock.patch.object(module, 'RunLoop') as loop, mock.patch.object(module.DNAOneTimeTask, 'run'):
            loop.return_value.run.side_effect = TaskDisabledException()
            with self.assertRaises(TaskDisabledException):
                call_book(task)


class TestNoLetters(unittest.TestCase):

    def run_book(self, config, error):
        self.task = mock.MagicMock(config=dict({'来源': '委托密函', '密函': '任意'}, **config), evidence=None)
        module = sys.modules[AutoNightbookTask.__module__]
        with mock.patch.object(module, 'RunLoop') as loop, mock.patch.object(module.DNAOneTimeTask, 'run'):
            loop.return_value.run.side_effect = error
            return call_book(self.task)

    def test_no_letters_fails_the_step(self):
        with self.assertRaisesRegex(Exception, '密函用完了'):
            self.run_book({}, NoLetters('角色'))

    def test_no_letters_skips_the_step_when_asked(self):
        self.assertEqual(self.run_book({'没有密函就跳过': True}, NoLetters('角色')).outcome, '跳过')

    def test_nothing_offered_skips_the_step_when_asked(self):
        self.assertEqual(self.run_book({'没有密函就跳过': True}, NotOffered(None, '/无尽', {})).outcome, '跳过')

    def test_a_skip_tells_the_routine_what_it_saw(self):
        skip = {'没有密函就跳过': True}
        self.assertEqual(self.run_book(skip, NotOffered(None, '/无尽', {'武器': ['驱离']})).facts,
                         {'有无尽委托': '否', '密函还有': '是'})
        self.assertEqual(self.run_book(skip, NotOffered(None, '/无尽', {})).facts, {'有无尽委托': '否', '密函还有': '否'})
        self.assertEqual(self.run_book(skip, NoLetters('角色')).facts, {'密函还有': '否'})

    def test_a_letter_run_tells_the_routine_letters_were_there(self):
        result = self.run_book({}, None)
        self.assertEqual((result.outcome, result.facts), ('跑了', {'有无尽委托': '是', '密函还有': '是'}))

    def test_a_failure_still_tells_the_routine_what_it_saw(self):
        with self.assertRaises(Failed) as raised:
            self.run_book({}, NotOffered(None, '/无尽', {}))
        self.assertEqual(raised.exception.facts, {'有无尽委托': '否', '密函还有': '否'})


class TestDailyClaimResult(unittest.TestCase):

    def test_the_daily_claims_say_what_they_claimed(self):
        task = mock.MagicMock(config={})
        module = sys.modules[AutoDailyClaimTask.__module__]
        with mock.patch.object(module, 'Claimer') as claimer, mock.patch.object(module, 'checkpoint'):
            claimer.return_value.run.return_value = ['协会', '声名']
            self.assertEqual(AutoDailyClaimTask.run(task), Result(note='领了协会、声名'))


class TestRoutineTaskSteps(TaskTestCase):
    task_class = R.RoutineTask
    config = config

    def setUp(self):
        # 测试用的 ok 不加载 onetime_tasks，这里用真实的两个任务和流程自己顶上
        executor = self.task.executor
        tasks = [AutoDailyClaimTask(executor, None), AutoNightbookTask(executor, None), self.task]
        patcher = mock.patch.object(executor, 'onetime_tasks', tasks)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_nightbook_preset_reads_letters_only_from_the_letter_source(self):
        facts = self.task.presets()['自动夜航手册'].facts
        self.assertEqual(facts({'来源': '委托密函'}), ('有无尽委托', '密函还有'))
        self.assertEqual(facts({'来源': '夜航手册'}), ())

    def test_the_letter_check_sees_the_source_saved_on_the_task(self):
        book = next(t for t in self.task.executor.onetime_tasks if isinstance(t, AutoNightbookTask))
        saved = book.config
        self.addCleanup(setattr, book, 'config', saved)
        text = json.dumps({'version': 2, 'steps': [{'preset': '自动夜航手册'},
                                                   {'if': [['密函还有', '否']], 'then': '结束流程'}]})
        book.config = dict(saved or {}, 来源='委托密函')
        self.steps_from(text)
        book.config = dict(saved or {}, 来源='夜航手册')
        with self.assertRaisesRegex(Exception, '要先检查委托密函'):
            self.steps_from(text)

    def test_default_steps_parse_against_registered_tasks(self):
        steps, tasks = self.steps_from(R.DEFAULT_STEPS)
        self.assertEqual(steps, [Step('AutoDailyClaimTask')])
        self.assertIn('AutoNightbookTask', tasks)

    def steps_from(self, text):
        # 换成普通 dict，免得测试改写真实的 configs/RoutineTask.json
        saved = self.task.config
        self.task.config = {'步骤': text}
        try:
            return self.task.steps()
        finally:
            self.task.config = saved

    def test_nightbook_override_parses_against_its_real_settings(self):
        steps, _ = self.steps_from(json.dumps(
            {'version': 1, 'steps': [{'task': 'AutoNightbookTask', 'overrides': {'刷几次': 1}}]}))
        self.assertEqual(steps, [PresetStep('自动夜航手册', {'刷几次': 1})])

    def test_a_step_can_name_a_preset(self):
        steps, _ = self.steps_from(json.dumps(
            {'version': 2, 'steps': [{'preset': '自动夜航手册', 'overrides': {'刷几次': 1}}]}))
        self.assertEqual(steps, [PresetStep('自动夜航手册', {'刷几次': 1})])

    def test_settings_a_preset_pins_are_ones_its_task_accepts(self):
        specs = {type(t).__name__: spec_of(t) for t in self.task.executor.onetime_tasks}
        presets = self.task.presets()
        for name, preset in presets.items():
            with self.subTest(preset=name):
                parse_steps({'version': 2, 'steps': [{'preset': name, 'overrides': preset.settings}]}, specs, presets)

    def test_the_nightbook_task_shows_the_parameters_its_preset_declares(self):
        task = next(t for t in self.task.executor.onetime_tasks if isinstance(t, AutoNightbookTask))
        sig = nightbook.SIGNATURE
        self.assertEqual({k: task.default_config[k] for k in sig.params}, sig.defaults())
        self.assertEqual({k: task.config_description[k] for k in sig.descriptions()}, sig.descriptions())
        self.assertEqual({k: task.config_type[k] for k in sig.types()}, sig.types())

    def test_only_the_routine_can_be_scheduled(self):
        scheduled = [type(t).__name__ for t in self.task.executor.onetime_tasks if t.support_schedule_task]
        self.assertEqual(scheduled, ['RoutineTask'])

    def test_bad_json_is_reported(self):
        with self.assertRaisesRegex(Exception, '不是有效的 JSON'):
            self.steps_from('{')


if __name__ == '__main__':
    unittest.main()
