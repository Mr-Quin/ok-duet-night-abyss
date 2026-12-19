# 探险开局：走到装置前按交互键打开机关，再按 F 快速破解
import unittest

from src.run import exploration as X
from tests.support.kit import FakeKit


class FakeWalker:
    """seen 是每次 find() 看到的标记，用完后重复最后一个。"""

    def __init__(self, seen=(None,)):
        self.seen = list(seen)
        self.turns = []

    def find(self, frame):
        return self.seen.pop(0) if len(self.seen) > 1 else self.seen[0]

    def face(self, x):
        self.turns.append(x)


class TestBegin(unittest.TestCase):

    def test_a_run_whose_device_is_already_open_goes_straight_to_fighting(self):
        kit = FakeKit({X.PROGRESS_BOX: ['血清 35%']})
        self.assertTrue(X.Exploration(kit).begin())
        self.assertEqual(kit.dev.keys, [])

    def test_no_marker_gives_the_run_up(self):
        kit = FakeKit()
        explore = X.Exploration(kit)
        explore.walker = lambda: type('W', (), {'wait_for_marker': lambda self, timeout: None})()
        self.assertFalse(explore.begin())
        self.assertTrue(kit.mission.gave_up)


class SpawnWalker(FakeWalker):
    def __init__(self, x, y):
        super().__init__([(x, 40)])
        self.last_y = y
        self.walked = False

    def wait_for_marker(self, timeout):
        return self.find(None)

    def run(self, *args, **kwargs):
        self.walked = True


class TestKnownMaps(unittest.TestCase):

    def begin(self, x, y, resets=True):
        kit = FakeKit({X.PROMPT_BOX: [X.PROMPT], X.QUICK_SOLVE_BOX: [X.QUICK_SOLVE, ''], X.SOLVED_BOX: ['']})
        kit.mission.resets = resets
        explore = X.Exploration(kit)
        walker = SpawnWalker(x, y)
        explore.walker = lambda: walker
        return kit, walker, explore.begin()

    def test_the_ground_map_resets_then_plays_its_keys(self):
        kit, walker, ok = self.begin(-0.07, 0.306)
        self.assertTrue(ok)
        self.assertFalse(walker.walked)
        self.assertEqual(kit.mission.reset_count, 1)
        self.assertEqual(kit.dev.keys[0], kit.keys['dodge'])

    def test_every_held_key_is_let_go(self):
        kit, walker, ok = self.begin(0.05, 0.73)
        self.assertTrue(ok)
        self.assertEqual(kit.dev.held[0], ('down', X.FREE_CURSOR))
        downs = [k for op, k in kit.dev.held if op == 'down']
        ups = [k for op, k in kit.dev.held if op == 'up']
        self.assertEqual(sorted(set(downs)), sorted(set(ups)))

    def test_the_platform_map_is_given_up_for_another_layout(self):
        kit, walker, ok = self.begin(-0.378, 0.579)
        self.assertFalse(ok)
        self.assertTrue(kit.mission.gave_up)
        self.assertFalse(walker.walked)

    def test_an_unknown_spawn_falls_back_to_following_the_marker(self):
        kit, walker, ok = self.begin(0.3, 0.45)
        self.assertTrue(walker.walked)

    def test_a_failed_reset_gives_the_run_up(self):
        kit, walker, ok = self.begin(-0.07, 0.306, resets=False)
        self.assertFalse(ok)
        self.assertTrue(kit.mission.gave_up)


class TestOperate(unittest.TestCase):

    def test_interacts_then_quick_solves(self):
        kit = FakeKit({X.PROMPT_BOX: ['', X.PROMPT], X.QUICK_SOLVE_BOX: ['', X.QUICK_SOLVE, X.QUICK_SOLVE, ''],
                       X.SOLVED_BOX: ['']})
        self.assertTrue(X.Exploration(kit).operate(FakeWalker()))
        # 提示没出来时往前挪一步，交互键打开机关，F 快速破解
        self.assertEqual(kit.dev.keys, ['w', 'g', 'f'])

    def test_gives_up_when_the_prompt_never_shows(self):
        kit = FakeKit({X.PROMPT_BOX: ['']})
        self.assertFalse(X.Exploration(kit).operate(FakeWalker()))
        self.assertEqual(kit.dev.keys, ['w'] * X.NUDGES)

    def test_the_markers_own_label_is_not_the_prompt(self):
        kit = FakeKit({X.PROMPT_BOX: ['操作装置']})
        self.assertFalse(X.Exploration(kit).operate(FakeWalker()))
        self.assertEqual(kit.dev.keys, ['w'] * X.NUDGES)

    def test_turns_to_a_device_beside_the_character_before_stepping(self):
        kit = FakeKit({X.PROMPT_BOX: ['', '', X.PROMPT], X.QUICK_SOLVE_BOX: ['', X.QUICK_SOLVE, ''],
                       X.SOLVED_BOX: ['']})
        walker = FakeWalker([(0.4, 2), (0.1, 2), (0.01, 1)])
        self.assertTrue(X.Exploration(kit).operate(walker))
        # 偏得多时只转不走，转得差不多了边转边走
        self.assertEqual(walker.turns, [0.4, 0.1])
        self.assertEqual(kit.dev.keys[:2], ['w', 'g'])


if __name__ == '__main__':
    unittest.main()
