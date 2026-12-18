# 用模拟的游戏跑真的 RunLoop：一局几轮、自动轮次、撤离、结算，以及实跑里遇到过的毛病
import unittest

from src.nav import Mission
from src.preset import catalog
from src.preset import nightbook as B
from src.run import loop as L
from src.run import observe as O
from tests.sim_game import Fighter, SimGame


def play(job, **faults):
    game = SimGame(**faults)
    loop = L.RunLoop(game, game, job, observer=O.Observer(game, game.look), clock=lambda: game.now,
                     behaviours=(Fighter,), mission=game, skills=game, keys={})
    loop.run()
    return game, loop


class TestRunSim(unittest.TestCase):

    def test_three_rounds_play_on_auto_and_end_by_themselves(self):
        game, loop = play(L.Job('target', rounds=3, runs=1))
        self.assertEqual((loop.runs_done, game.rounds_played), (1, 3))
        self.assertIn(('auto', 3), game.calls)
        self.assertNotIn('retreat', game.calls)
        self.assertEqual([s for s in game.evidence.slugs if s.startswith('run1-round')],
                         ['run1-round1', 'run1-round2', 'run1-round3'])
        self.assertLess(game.now, 150)

    def test_one_round_retreats_at_the_first_dialog(self):
        game, loop = play(L.Job('target', rounds=1, runs=1))
        self.assertEqual((loop.runs_done, game.rounds_played), (1, 1))
        self.assertEqual(game.calls.count('retreat'), 1)

    def test_runs_follow_each_other_from_the_result_screen(self):
        game, loop = play(L.Job('target', rounds=1, runs=3))
        self.assertEqual(loop.runs_done, 3)
        self.assertEqual(game.calls.count('start'), 3)
        self.assertEqual(game.phase, 'world')

    def test_a_dropped_retreat_click_is_tried_again(self):
        game, loop = play(L.Job('target', rounds=1, runs=1), ignore_quits=1)
        self.assertEqual(loop.runs_done, 1)
        self.assertEqual(game.calls.count('retreat'), 2)

    def test_auto_rounds_that_did_not_take_end_the_run_after_one_round(self):
        game, loop = play(L.Job('target', rounds=3, runs=1), auto_ignored=True)
        self.assertEqual((loop.runs_done, game.rounds_played), (1, 1))
        self.assertIn('run1-leave', game.evidence.slugs)

    def test_a_result_screen_that_cannot_be_read_still_ends_the_job(self):
        game, loop = play(L.Job('target', rounds=1, runs=1), result_unreadable=True)
        self.assertEqual(loop.runs_done, 1)
        self.assertEqual(game.calls.count('start'), 1)

    def test_the_nightbook_preset_plays_the_runs_then_claims(self):
        game, claims = SimGame(), []

        def loop(job, between_runs):
            return L.RunLoop(game, game, job, observer=O.Observer(game, game.look), clock=lambda: game.now,
                             behaviours=(Fighter,), between_runs=between_runs, mission=game, skills=game, keys={})
        job = B.job_from({'来源': '委托 扼守', '等级': 'Lv.60', '每局轮次': 1, '刷几次': 2})
        run = B.Run(job, game, loop, lambda: claims.append(game.now), lambda facts: None, lambda slug, text: None,
                    clock=lambda: game.now, sleep=game.sleep)
        self.assertEqual(catalog.presets()['自动夜航手册'].run(run, {'打完领奖': True}), '完成')
        self.assertEqual(job.target, Mission(B.MODE, lv=60))
        self.assertEqual([s for s in game.evidence.slugs if s.endswith('-done')], ['run1-done', 'run2-done'])
        self.assertEqual(game.phase, 'world')
        self.assertEqual(len(claims), 2)


if __name__ == '__main__':
    unittest.main()
