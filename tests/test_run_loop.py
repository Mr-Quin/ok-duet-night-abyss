# 按阶段跑局：数局数、轮次弹窗怎么处理、按关卡类型选打法、卡住时重新导航、一直出错时停下
import unittest
from unittest import mock

from src.nav import NoLetters
from src.run import loop as L
from src.run import observe as O


class FakeTask:
    """同时代替任务和开局、弹窗那些按钮（MissionControl）。"""

    def __init__(self):
        self.now = 0.0
        self.calls = []
        self.logs = []
        self.is_lost = False
        self.infos = []

    def sleep(self, seconds):
        self.now += seconds

    def log_info(self, msg):
        self.logs.append(msg)

    def info_set(self, key, value):
        self.infos.append((key, value))

    def lost(self):
        return self.is_lost

    def send_key(self, key):
        self.calls.append(('key', key))

    def close_menu(self):
        self.calls.append(('key', 'esc'))

    def wait_until(self, condition, time_out=0, raise_if_not_found=False, post_action=None):
        return condition()

    def start(self):
        self.calls.append('start')

    def retreat(self):
        self.calls.append('retreat')

    def letter(self, between_rounds=False):
        self.calls.append('letter')

    def letter_reward(self):
        self.calls.append('letter_reward')

    def drop_rate(self, between_rounds=False, round_now=0):
        self.calls.append(('manual', between_rounds))


class Evidence:
    def __init__(self):
        self.slugs = []

    def record(self, slug, text, frame=None):
        self.slugs.append(slug)


class FakeNav:
    def __init__(self, mode, in_run=True, popups=0):
        self.mode = mode
        self.in_run = in_run
        self.popups = popups
        self.calls = []

    def go(self, target):
        self.calls.append(('go', target))

    def where(self):
        return type('State', (), {'screen': 'start', 'info': {'mode': self.mode},
                                  'in_run': self.in_run})()

    def set_element(self, name):
        self.calls.append(('element', name))

    def set_auto_rounds(self, n):
        self.calls.append(('auto', n))

    def dismiss_popup(self):
        shown, self.popups = self.popups > 0, max(0, self.popups - 1)
        self.calls.append(('dismiss', shown))
        return shown


def behaviour(kind_name, begins=None, ticks=None, each=False):
    class Fake:
        names = (kind_name,)
        result_each_round = each
        log = []
        results = list(begins or [])
        tick_results = list(ticks or [])

        def __init__(self, kit):
            pass

        def begin(self):
            Fake.log.append('begin')
            return Fake.results.pop(0) if Fake.results else True

        def tick(self):
            Fake.log.append('tick')
            return Fake.tick_results.pop(0) if Fake.tick_results else True

        def next_round(self):
            Fake.log.append('round')
    return Fake


def run(script, job, mode='扼守/无尽', begins=None, hold=1, nav=None, behaviours=None, frames=None, ticks=None,
        between_runs=None, lost=False, task=None, **extra):
    """script 里每个阶段连着看到 hold 拍，frames 给出时按原样一拍一拍看；用完后停在最后一个。"""
    task, nav = task or FakeTask(), nav or FakeNav(mode)
    task.is_lost = lost
    frames = list(frames or [s for s in script for _ in range(hold * O.Observer.SETTLE)])
    look = lambda t: frames.pop(0) if len(frames) > 1 else frames[0]
    defence, expulsion = behaviour('扼守', begins, ticks), behaviour('驱离', begins)
    loop = L.RunLoop(task, nav, job, observer=O.Observer(task, look), clock=lambda: task.now,
                     behaviours=behaviours or (defence, expulsion), between_runs=between_runs, mission=task, skills=task, keys={}, **extra)
    loop.run()
    return task, nav, loop, defence, expulsion


class TestGivenSinks(unittest.TestCase):

    def loop(self, task=None, **extra):
        task = task or FakeTask()
        return L.RunLoop(task, FakeNav('扼守/无尽'), L.Job('target'), observer=O.Observer(task, lambda t: O.START),
                         mission=task, skills=task, keys={}, **extra)

    def test_the_kit_reads_the_given_settings_over_the_tasks(self):
        task = FakeTask()
        task.config = {'超时时间': 90}
        self.assertEqual(self.loop(task).kit.settings, {'超时时间': 90})
        self.assertEqual(self.loop(task, settings={'超时时间': 5}).kit.settings, {'超时时间': 5})
        self.assertEqual(self.loop(FakeTask()).kit.settings, {})

    def test_checkpoints_go_to_the_given_sink_not_the_task(self):
        sunk, task = [], FakeTask()
        with mock.patch.object(L, 'checkpoint') as record:
            _, _, loop, _, _ = run([O.START, O.IN_RUN, O.ROUND_DIALOG, O.RESULT], L.Job('target', rounds=1, runs=1),
                                   task=task, checkpoint=lambda slug, text: sunk.append(slug))
            loop.kit.checkpoint('note', '说明')
        record.assert_not_called()
        self.assertEqual(sunk, ['run1-start', 'run1-round1', 'run1-leave', 'run1-done', 'run2-note'])

    def test_checkpoints_go_to_the_task_without_a_sink(self):
        with mock.patch.object(L, 'checkpoint') as record:
            task, _, loop, _, _ = run([O.START, O.IN_RUN, O.ROUND_DIALOG, O.RESULT], L.Job('target', rounds=1, runs=1))
        self.assertIn(mock.call(task, 'run1-done', mock.ANY), record.call_args_list)

    def test_progress_goes_to_the_given_info_not_the_task(self):
        info = {}
        task, _, loop, _, _ = run([O.START, O.IN_RUN, O.ROUND_DIALOG, O.RESULT], L.Job('target', rounds=1, runs=1),
                                  info=info)
        self.assertEqual((info, task.infos), ({'当前轮次': 1}, []))

    def test_progress_goes_to_the_task_without_an_info(self):
        task, _, _, _, _ = run([O.START, O.IN_RUN, O.ROUND_DIALOG, O.RESULT], L.Job('target', rounds=1, runs=1))
        self.assertEqual(task.infos, [('当前轮次', 1)])


class TestRunLoop(unittest.TestCase):

    def test_counts_runs_and_goes_home_after_the_last(self):
        task, nav, loop, defence, _ = run(
            [O.START, O.IN_RUN, O.ROUND_DIALOG, O.RESULT, O.MANUAL, O.IN_RUN, O.ROUND_DIALOG, O.RESULT],
            L.Job('target', rounds=1, runs=2))
        self.assertEqual(loop.runs_done, 2)
        self.assertEqual(task.calls.count('retreat'), 2)
        self.assertEqual(task.calls.count('start'), 2)
        self.assertEqual(nav.calls[1], ('auto', 0))
        self.assertEqual(nav.calls[-1][0], 'go')
        self.assertEqual(defence.log.count('begin'), 2)

    def test_the_enemy_element_is_chosen_before_the_rounds(self):
        _, nav, _, _, _ = run([O.IN_RUN, O.ROUND_DIALOG, O.RESULT], L.Job('target', rounds=1, runs=1, element='雷'))
        self.assertEqual(nav.calls[1:3], [('element', '雷'), ('auto', 0)])

    def test_no_element_leaves_the_picker_alone(self):
        _, nav, _, _, _ = run([O.IN_RUN, O.ROUND_DIALOG, O.RESULT], L.Job('target', rounds=1, runs=1))
        self.assertNotIn('element', [c[0] for c in nav.calls])

    def test_hands_off_waits_for_the_game_then_retreats_from_a_stuck_dialog(self):
        task, nav, loop, _, _ = run([O.IN_RUN, O.ROUND_DIALOG, O.RESULT], L.Job('target', rounds=3, runs=1), hold=120)
        self.assertIn(('auto', 2), nav.calls)
        self.assertEqual(task.calls.count('retreat'), 1)

    def test_hands_off_leaves_a_dialog_that_goes_away_to_the_game(self):
        task, _, loop, _, _ = run([O.IN_RUN, O.ROUND_DIALOG, O.IN_RUN, O.RESULT], L.Job('target', rounds=3, runs=1),
                                  hold=20)
        self.assertNotIn('retreat', task.calls)
        self.assertEqual(loop.runs_done, 1)

    def test_every_counted_round_is_passed_on_to_the_mission(self):
        script = [O.IN_RUN, O.ROUND_DIALOG, O.IN_RUN, O.ROUND_DIALOG, O.IN_RUN, O.RESULT]
        _, _, loop, defence, _ = run(script, L.Job('target', rounds=3, runs=1), hold=20)
        each = behaviour('驱离', each=True)
        _, _, settles, _, _ = run([O.IN_RUN, O.RESULT, O.IN_RUN, O.RESULT], L.Job('target', rounds=3, runs=1),
                                  mode='驱离', behaviours=(each,))
        self.assertEqual((loop.rounds_seen, defence.log.count('round')), (2, 2))
        self.assertEqual((settles.rounds_seen, each.log.count('round')), (2, 2))

    def test_a_round_dialog_read_as_something_else_is_still_counted_by_the_bonus_pick_after_it(self):
        script = [O.IN_RUN, O.ROUND_DIALOG, O.MANUAL, O.IN_RUN, O.OTHER, O.MANUAL, O.IN_RUN, O.ROUND_DIALOG,
                  O.MANUAL, O.IN_RUN, O.RESULT]
        _, _, loop, defence, _ = run(script, L.Job('target', rounds=4, runs=1), hold=2)
        self.assertEqual((loop.rounds_seen, defence.log.count('round')), (3, 3))

    def test_picks_the_behaviour_from_the_mission_type(self):
        task, nav, loop, defence, expulsion = run([O.IN_RUN, O.RESULT], L.Job('target', rounds=3, runs=1),
                                                  mode='驱离')
        self.assertEqual(expulsion.log, ['begin'])
        self.assertEqual(defence.log, [])

    def test_an_unsupported_mission_type_stops_before_doing_anything(self):
        with self.assertRaises(L.UnsupportedMission):
            run([O.IN_RUN], L.Job('target', runs=1), mode='拆解/无尽')

    def test_a_run_that_was_given_up_does_not_count(self):
        task, _, loop, defence, _ = run([O.IN_RUN, O.START, O.IN_RUN, O.ROUND_DIALOG, O.RESULT],
                                        L.Job('target', rounds=1, runs=1), begins=[False, True])
        self.assertEqual(defence.log.count('begin'), 2)
        self.assertEqual(loop.runs_done, 1)
        self.assertEqual(loop.runs, [('放弃', 0), ('打完', 1)])

    def test_the_tally_reads_as_one_line(self):
        self.assertEqual(L.outcome_text([]), '没有开打')
        self.assertEqual(L.outcome_text([('打完', 48)]), '打完 1 局（48 轮）')
        self.assertEqual(L.outcome_text([('放弃', 1), ('打完', 48), ('打完', 50), ('失败', 26)]),
                         '打完 2 局（共 98 轮），放弃 1 局，1 局失败（打完 26 轮）')

    def test_a_missed_result_screen_does_not_skip_the_next_runs_start(self):
        _, _, loop, defence, _ = run([O.IN_RUN, O.START, O.IN_RUN, O.ROUND_DIALOG, O.RESULT],
                                     L.Job('target', rounds=1, runs=1))
        self.assertEqual(defence.log.count('begin'), 2)

    def test_the_game_picks_the_letter_between_rounds_when_it_runs_the_rounds(self):
        task, _, _, _, _ = run([O.IN_RUN, O.LETTER, O.IN_RUN, O.RESULT], L.Job('target', rounds=3, runs=1))
        self.assertNotIn('letter', task.calls)
        task, _, _, _, _ = run([O.IN_RUN, O.LETTER, O.RESULT], L.Job('target', rounds=3, runs=1), hold=120)
        self.assertIn('letter', task.calls)

    def test_stops_after_giving_up_too_many_runs_in_a_row(self):
        with self.assertRaisesRegex(L.GaveUpTooOften, '^连续放弃 \\d+ 局，先停止$'):
            run([O.IN_RUN, O.START] * 3 + [O.IN_RUN, O.RESULT], L.Job('target', rounds=1, runs=1),
                begins=[False] * L.MAX_GIVE_UPS)

    def test_a_mission_can_allow_more_give_ups_in_a_row(self):
        patient = behaviour('扼守', begins=[False] * L.MAX_GIVE_UPS)
        patient.max_give_ups = L.MAX_GIVE_UPS + 2
        script = [O.IN_RUN, O.START] * L.MAX_GIVE_UPS + [O.IN_RUN, O.ROUND_DIALOG, O.RESULT]
        _, _, loop, _, _ = run(script, L.Job('target', rounds=1, runs=1), behaviours=(patient,))
        self.assertEqual(loop.runs_done, 1)

    def test_giving_up_after_finished_rounds_does_not_count_toward_stopping(self):
        script = [O.IN_RUN, O.ROUND_DIALOG, O.IN_RUN, O.START] * L.MAX_GIVE_UPS + [O.IN_RUN, O.ROUND_DIALOG, O.RESULT]
        _, _, loop, _, _ = run(script, L.Job('target', rounds=2, runs=1), ticks=[False] * L.MAX_GIVE_UPS)
        self.assertEqual(loop.runs_done, 1)

    def test_runs_that_always_give_up_after_some_rounds_stop_eventually(self):
        give_ups = L.MAX_GIVE_UPS_WITHOUT_RESULT
        script = [O.IN_RUN, O.ROUND_DIALOG, O.IN_RUN, O.START] * give_ups + [O.IN_RUN, O.ROUND_DIALOG, O.RESULT]
        with self.assertRaisesRegex(L.GaveUpTooOften, '上次结算后已放弃 \\d+ 局，先停止$'):
            run(script, L.Job('target', rounds=2, runs=1), ticks=[False] * give_ups)

    def test_a_result_resets_the_count_of_give_ups_without_a_result(self):
        give_ups = L.MAX_GIVE_UPS_WITHOUT_RESULT - 1
        one_run = [O.IN_RUN, O.ROUND_DIALOG, O.IN_RUN, O.START] * give_ups + [O.IN_RUN, O.ROUND_DIALOG, O.RESULT]
        _, _, loop, _, _ = run(one_run * 2, L.Job('target', rounds=2, runs=2), ticks=[False] * give_ups * 2)
        self.assertEqual(loop.runs_done, 2)

    def test_between_runs_runs_after_a_finished_run_then_the_mission_is_entered_again(self):
        calls = []
        script = [O.IN_RUN, O.ROUND_DIALOG, O.RESULT, O.START, O.IN_RUN, O.ROUND_DIALOG, O.RESULT]
        _, nav, loop, _, _ = run(script, L.Job('target', rounds=1, runs=2), between_runs=lambda: calls.append(1))
        self.assertEqual((loop.runs_done, calls), (2, [1]))
        self.assertEqual(sum(1 for c in nav.calls if c[0] == 'go'), 1 + 1 + 1)

    def test_a_finished_run_resets_the_give_up_count(self):
        script = [O.IN_RUN, O.START, O.IN_RUN, O.ROUND_DIALOG, O.RESULT] * 2 + [O.IN_RUN, O.ROUND_DIALOG, O.RESULT]
        _, nav, loop, _, _ = run(script, L.Job('target', rounds=1, runs=3), begins=[False, True] * 2)
        self.assertEqual(loop.runs_done, 3)
        self.assertEqual(sum(1 for c in nav.calls if c[0] == 'go'), 1 + 2 + 1)

    def test_missions_that_settle_every_round_wait_on_each_result_for_the_game_to_go_on(self):
        each = behaviour('驱离', each=True)
        task, _, loop, _, _ = run([O.IN_RUN, O.RESULT, O.IN_RUN, O.RESULT], L.Job('target', rounds=3, runs=1),
                                  mode='驱离', behaviours=(each,))
        self.assertEqual((loop.runs_done, loop.rounds_seen), (1, 2))
        self.assertEqual(each.log.count('begin'), 1)
        self.assertNotIn('start', task.calls)

    def test_a_one_round_run_that_settles_on_the_result_counts_its_round(self):
        each = behaviour('驱离', each=True)
        task, _, loop, _, _ = run([O.IN_RUN, O.RESULT], L.Job('target', rounds=1, runs=1), mode='驱离',
                                  behaviours=(each,))
        self.assertEqual((loop.runs_done, loop.rounds_seen), (1, 1))
        self.assertIn('第 1 局结算，完成 1/1 次，共打完 1 轮', task.logs)

    def test_the_popup_before_the_next_auto_round_is_left_for_the_game_to_start(self):
        each = behaviour('驱离', each=True)
        task, _, loop, _, _ = run([O.IN_RUN, O.RESULT, O.MANUAL, O.IN_RUN, O.RESULT], L.Job('target', rounds=3, runs=1),
                                  mode='驱离', behaviours=(each,))
        self.assertEqual([c for c in task.calls if isinstance(c, tuple) and c[0] == 'manual'], [])
        self.assertEqual(loop.rounds_seen, 2)

    def test_a_lost_run_stops_the_job_instead_of_counting_as_done(self):
        with self.assertRaisesRegex(L.RunLost, '失败'):
            run([O.IN_RUN, O.ROUND_DIALOG, O.RESULT], L.Job('target', rounds=1, runs=2), lost=True)

    def test_any_error_that_stops_the_job_is_raised_without_retrying(self):
        class Stop(L.JobStopped):
            pass

        class Stops(behaviour('扼守')):
            def begin(self):
                Stops.log.append('begin')
                raise Stop('停')

        with self.assertRaises(Stop):
            run([O.IN_RUN, O.RESULT], L.Job('target', rounds=1, runs=1), behaviours=(Stops,))
        self.assertEqual(Stops.log, ['begin'])

    def test_a_stop_from_the_caller_is_raised_without_retrying(self):
        class Stopped(Exception):
            pass

        class Stops(behaviour('扼守')):
            def begin(self):
                Stops.log.append('begin')
                raise Stopped()

        task, nav = FakeTask(), FakeNav('扼守')
        frames = [O.IN_RUN] * 4 + [O.RESULT]
        loop = L.RunLoop(task, nav, L.Job('target', rounds=1, runs=1),
                         observer=O.Observer(task, lambda t: frames.pop(0) if len(frames) > 1 else frames[0]),
                         clock=lambda: task.now, behaviours=(Stops,), mission=task, skills=task, keys={},
                         stops=(Stopped,))
        with self.assertRaises(Stopped):
            loop.run()
        self.assertEqual(Stops.log, ['begin'])

    def test_a_single_frame_of_the_result_screen_mid_run_is_ignored(self):
        frames = [O.IN_RUN] * 4 + [O.RESULT] + [O.IN_RUN] * 4 + [O.ROUND_DIALOG] * 2 + [O.RESULT] * 2
        task, _, loop, _, _ = run(None, L.Job('target', rounds=1, runs=1), mode='扼守', frames=frames)
        self.assertEqual(loop.runs_done, 1)
        self.assertEqual(task.calls.count('retreat'), 1)

    def test_the_manual_popup_layout_depends_on_whether_the_run_has_started(self):
        task, _, _, _, _ = run([O.START, O.MANUAL, O.IN_RUN, O.ROUND_DIALOG, O.MANUAL, O.IN_RUN, O.ROUND_DIALOG,
                                O.RESULT], L.Job('target', rounds=2, runs=1))
        manual = [c for c in task.calls if isinstance(c, tuple) and c[0] == 'manual']
        self.assertEqual(manual[0], ('manual', False))
        self.assertEqual(manual[-1], ('manual', True))

    def test_a_navigation_error_on_the_way_in_is_retried_from_the_open_world(self):
        nav = FakeNav('扼守')
        failures = [L.NavError('一直重复')]
        real_go = nav.go

        def go(target):
            real_go(target)
            if target == 'target' and failures:
                raise failures.pop()
        nav.go = go
        _, _, loop, _, _ = run([O.IN_RUN, O.ROUND_DIALOG, O.RESULT], L.Job('target', rounds=1, runs=1), nav=nav)
        self.assertEqual(loop.runs_done, 1)
        self.assertEqual([c[1] for c in nav.calls if c[0] == 'go'][:3], ['target', L.World(), 'target'])

    def test_expulsion_missions_hand_their_rounds_to_the_game_like_defence(self):
        for mode in ('驱离', '驱逐', '避险'):
            task, nav = FakeTask(), FakeNav(mode)
            loop = L.RunLoop(task, nav, L.Job('target', rounds=50, runs=1),
                             observer=O.Observer(task, lambda t: O.START), mission=task, skills=task, keys={})
            loop.enter()
            self.assertEqual(nav.calls[-1], ('auto', 49), mode)

    def test_running_out_of_letters_is_not_retried(self):
        nav = FakeNav('扼守')

        def go(target):
            nav.calls.append(('go', target))
            raise NoLetters('角色')
        nav.go = go
        with self.assertRaises(NoLetters):
            run([O.START], L.Job('target', runs=1), nav=nav)
        self.assertEqual(nav.calls, [('go', 'target')])

    def test_a_different_mission_on_re_entry_gets_its_own_behaviour(self):
        parent = behaviour('驱离')

        class Child(parent):
            names = ('探险',)
        task, nav = FakeTask(), FakeNav('探险')
        loop = L.RunLoop(task, nav, L.Job('target', runs=1), observer=O.Observer(task, lambda t: O.START),
                         behaviours=(Child, parent), mission=task, skills=task, keys={})
        loop.enter()
        nav.mode = '驱离'
        loop.enter()
        self.assertIs(type(loop.behaviour), parent)

    def test_the_open_world_hud_is_not_taken_for_a_new_run(self):
        nav = FakeNav('驱离', in_run=False)
        real_go = nav.go

        def go(target):
            real_go(target)
            # 第一次进关卡后看到的是大世界，第二次才真的进了局内
            nav.in_run = len([c for c in nav.calls if c == ('go', 'target')]) >= 2
        nav.go = go
        expulsion = behaviour('驱离')
        _, _, loop, _, _ = run([O.IN_RUN, O.START, O.IN_RUN, O.RESULT], L.Job('target', runs=1), nav=nav,
                               behaviours=(expulsion,))
        self.assertEqual(expulsion.log, ['begin'])
        self.assertEqual(loop.runs_done, 1)

    def test_an_unrecognised_screen_for_too_long_navigates_back(self):
        task, nav, loop, _, _ = run([O.OTHER, O.IN_RUN, O.RESULT], L.Job('target', runs=1), hold=120)
        self.assertEqual([c for c in nav.calls if c == ('go', 'target')], [('go', 'target')] * 2)

    def test_the_unrecognised_screen_is_kept_before_navigating_back(self):
        task = FakeTask()
        task.evidence, task.frame = Evidence(), None
        run([O.OTHER, O.IN_RUN, O.RESULT], L.Job('target', runs=1), hold=120, task=task)
        self.assertIn('run1-stalled', task.evidence.slugs)

    def test_a_notice_over_the_run_is_closed_without_leaving_the_run(self):
        frames = [O.IN_RUN] * 4 + [O.OTHER] * 50 + [O.IN_RUN] * 4 + [O.RESULT] * 4
        _, nav, loop, _, _ = run(None, L.Job('target', runs=1), nav=FakeNav('扼守/无尽', popups=1), frames=frames)
        self.assertIn(('dismiss', True), nav.calls)
        self.assertEqual(nav.calls.count(('go', 'target')), 1)
        self.assertEqual(loop.runs_done, 1)

    def test_a_popup_that_never_closes_stops_the_job_even_though_the_level_is_reached_each_time(self):
        task = StuckManualTask([True] * 100)
        with self.assertRaisesRegex(L.JobStopped, '连续出错'):
            run([O.START, O.MANUAL] * 20 + [O.IN_RUN, O.RESULT], L.Job('target', runs=1), task=task)
        self.assertEqual(len(task.tries), L.MAX_FAILURES)

    def test_each_error_is_recorded_with_the_frame(self):
        task = StuckManualTask([True] * 100)
        with self.assertRaises(L.JobStopped):
            run([O.START, O.MANUAL] * 20, L.Job('target', runs=1), task=task)
        self.assertEqual(task.evidence.slugs, ['run1-manual-error'] * L.MAX_FAILURES)

    def test_getting_into_the_run_starts_the_error_count_again(self):
        one_run = [O.START, O.MANUAL] * (L.MAX_FAILURES - 1) + [O.START, O.MANUAL, O.IN_RUN, O.ROUND_DIALOG, O.RESULT]
        fails = ([True] * (L.MAX_FAILURES - 1) + [False]) * 2
        _, _, loop, _, _ = run(one_run * 2, L.Job('target', runs=2), task=StuckManualTask(fails))
        self.assertEqual(loop.runs_done, 2)


class Evidence:
    def __init__(self):
        self.slugs = []

    def record(self, slug, text, frame):
        self.slugs.append(slug)


class StuckManualTask(FakeTask):
    """fails 里按顺序给出每次点手册弹窗是不是一直关不掉。"""

    def __init__(self, fails):
        super().__init__()
        self.fails = list(fails)
        self.tries = []
        self.evidence = Evidence()

    def drop_rate(self, between_rounds=False, round_now=0):
        self.tries.append(1)
        if self.fails and self.fails.pop(0):
            raise Exception()


if __name__ == '__main__':
    unittest.main()
