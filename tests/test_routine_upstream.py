# 旧的委托类任务放进流程：先导航到入口、关掉自动轮次，刷够设定的次数就结束这一步
import unittest
from unittest import mock

from ok.test.TaskTestCase import TaskTestCase

from src.config import config
from src.nav import Mission, NavError, Nightbook
from src.routine import entry
from src.routine.game import Game
from src.routine.runner import FAILED, RAN, StepDone, StepFailed, run_budget, run_steps
from src.routine.steps import Step
from src.tasks.AutoDefence import AutoDefence
from src.tasks.AutoExcavation import AutoExcavation
from src.tasks.AutoExploration import AutoExploration
from src.tasks.AutoExpulsion import AutoExpulsion
from src.tasks.AutoHedge import AutoHedge
from src.tasks.fullauto.Auto65ArtifactTask_Fast import Auto65ArtifactTask_Fast
from src.tasks.fullauto.Auto70jjbTask import Auto70jjbTask
from src.tasks.fullauto.AutoEscortTask import AutoEscortTask
from src.tasks.fullauto.AutoEscortTask_Fast import AutoEscortTask_Fast
from src.tasks.fullauto.AutoExploration_Fast import AutoExploration_Fast
from src.tasks.fullauto.AutoFishTask import AutoFishTask

UPSTREAM = {
    AutoDefence: '扼守/无尽',
    AutoExploration: '探险/无尽',
    AutoExpulsion: '驱离',
    AutoExcavation: '勘察/无尽',
    AutoHedge: '避险',
    Auto65ArtifactTask_Fast: '扼守/无尽',
    Auto70jjbTask: '扼守/无尽',
    AutoExploration_Fast: '探险/无尽',
    AutoEscortTask: '护送',
    AutoEscortTask_Fast: '护送',
}


def settings(source, level, row=1, runs=1):
    return {entry.SOURCE: source, entry.LEVEL: f'Lv.{level}', entry.ROW: row, entry.RUNS: runs}


class TestEntryTarget(unittest.TestCase):

    def test_commission_card_at_a_level(self):
        self.assertEqual(entry.target(settings('委托', 70), '扼守/无尽'), Mission('扼守/无尽', lv=70))

    def test_nightbook_row_checks_the_mode_without_the_endless_suffix(self):
        self.assertEqual(entry.target(settings('夜航手册', 65, row=2), '扼守/无尽'),
                         Nightbook(65, row=1, mode='扼守'))


class TestRunBudget(unittest.TestCase):

    def test_ends_the_step_when_the_next_run_would_start(self):
        with run_budget(2) as budget:
            budget.before_start()
            budget.before_start()
            self.assertFalse(budget.fired)
            with self.assertRaises(StepDone):
                budget.before_start()
        self.assertTrue(budget.fired)

    def test_nothing_happens_outside_a_routine(self):
        from src.routine.runner import before_start
        before_start()
        before_start()


class FakeGame:
    def __init__(self):
        self.entered = []

    def enter(self, target):
        self.entered.append(target)


class UpstreamChild:
    entry_mode = '扼守/无尽'

    def __init__(self, starts):
        self.name = '自动扼守'
        self.config = settings('委托', 60, runs=1)
        self.info = {}
        self.starts = starts
        self.seen = []

    def run(self):
        from src.routine.runner import before_start
        self.seen.append(dict(self.config))
        # 旧任务拿 TaskDisabledException 当正常停止，吞掉后照常返回
        try:
            for _ in range(self.starts):
                before_start()
        except StepDone:
            pass


class FakeRoutine:
    def __init__(self):
        self.info = {}
        self.logs = []

    def log_info(self, message, notify=False, screenshot=False):
        self.logs.append(message)


class TestUpstreamStep(unittest.TestCase):

    def test_navigates_to_the_entry_then_runs_until_the_budget_is_spent(self):
        game, child = FakeGame(), UpstreamChild(starts=5)
        results = run_steps(FakeRoutine(), [Step('AutoDefence', {entry.RUNS: 2})], {'AutoDefence': child}, game=game)
        self.assertEqual(game.entered, [Mission('扼守/无尽', lv=60)])
        self.assertEqual(results[0].outcome, RAN)
        self.assertEqual(child.seen[0][entry.RUNS], 2)

    def test_a_task_that_stops_before_its_runs_are_done_fails_the_step(self):
        child = UpstreamChild(starts=1)
        with self.assertRaises(StepFailed) as caught:
            run_steps(FakeRoutine(), [Step('AutoDefence', {entry.RUNS: 3})], {'AutoDefence': child}, game=FakeGame())
        self.assertEqual(caught.exception.results[0].outcome, FAILED)
        self.assertIn('3', str(caught.exception))

    def test_budget_is_gone_after_the_step(self):
        from src.routine.runner import before_start
        run_steps(FakeRoutine(), [Step('AutoDefence')], {'AutoDefence': UpstreamChild(starts=2)}, game=FakeGame())
        before_start()


class FakeDevice:
    def __init__(self, calls):
        self.calls = calls

    def activate(self):
        self.calls.append(('activate',))


class FakeNav:
    def __init__(self, auto_error=False):
        self.calls = []
        self.auto_error = auto_error
        self.b = FakeDevice(self.calls)

    def go(self, target):
        self.calls.append(('go', target))

    def set_auto_rounds(self, n):
        self.calls.append(('auto', n))
        if self.auto_error:
            raise NavError('没有自动轮次设置')


class TestGameEnter(unittest.TestCase):

    def test_brings_the_game_forward_then_goes_to_the_start_screen_and_turns_auto_rounds_off(self):
        nav = FakeNav()
        Game(lambda: nav).enter(Mission('驱离', lv=60))
        self.assertEqual(nav.calls, [('activate',), ('go', Mission('驱离', lv=60)), ('auto', 0)])

    def test_a_start_screen_without_auto_rounds_is_fine(self):
        nav = FakeNav(auto_error=True)
        Game(lambda: nav).enter(Mission('护送', lv=80))
        self.assertEqual(nav.calls[1], ('go', Mission('护送', lv=80)))


class TestOkScriptActivate(unittest.TestCase):

    def test_asks_the_framework_to_bring_the_game_forward(self):
        from src.device.okscript import OkScriptDevice
        task = mock.Mock()
        OkScriptDevice(task).activate()
        task.executor.interaction.activate.assert_called_once()


class TestUpstreamTasksOptIn(TaskTestCase):
    task_class = AutoDefence
    config = config

    def make(self, cls):
        return cls(self.task.executor, None)

    def test_commission_tasks_declare_their_entry(self):
        for cls, mode in UPSTREAM.items():
            with self.subTest(cls.__name__):
                task = self.make(cls)
                self.assertTrue(task.in_routine)
                self.assertEqual(task.entry_mode, mode)
                for key in (entry.SOURCE, entry.LEVEL, entry.ROW, entry.RUNS):
                    self.assertIn(key, task.default_config)
                self.assertIn(task.default_config[entry.SOURCE], entry.SOURCES)

    def test_fishing_stays_out(self):
        self.assertFalse(getattr(self.make(AutoFishTask), 'in_routine', False))

    def test_start_mission_asks_the_budget_before_clicking(self):
        task = self.task
        with mock.patch.object(task, 'find_start_interface', return_value=True), \
                mock.patch.object(task, 'click_ui_coord') as click, \
                mock.patch.object(task, 'screen_box', return_value=None):
            with run_budget(1) as budget:
                budget.before_start()
                with self.assertRaises(StepDone):
                    task.start_mission()
        click.assert_not_called()


if __name__ == '__main__':
    unittest.main()
