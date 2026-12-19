# 扼守走位：按标记转镜头走、被挡住时跳和放弃、路线的匹配与重放
import os
import shutil
import tempfile
import unittest

import cv2
import numpy as np

from src.device import Device
from src.walk import marker_walk as MW
from src.walk import routes as R


class FakeDevice(Device):
    def __init__(self):
        self.actions = []

    def frame(self):
        return None

    def sleep(self, seconds):
        pass

    def key_down(self, name):
        self.actions.append(('down', name))

    def key_up(self, name):
        self.actions.append(('up', name))

    def key(self, name, hold=None):
        self.actions.append(('key', name))

    def turn(self, dx, dy):
        self.actions.append(('turn', dx, dy))


class ScriptedWalk(MW.MarkerWalk):
    """find() 依次给出脚本里的 (标记偏移, 米数)，用完后重复最后一个。"""

    def __init__(self, dev, seen):
        self.dev, self.dodge, self.seen, self.last_y, self.steps = dev, 'lshift', list(seen), 0.3, []
        # 每读一次钟走半秒，走路的循环每一拍都会读
        self.now = 0.0
        self.clock = self.tick

    def tick(self):
        self.now += 0.5
        return self.now

    def find(self, frame):
        return self.seen.pop(0) if len(self.seen) > 1 else self.seen[0]


class OcrlessDevice(FakeDevice):
    def ocr(self, img, threshold=0.5):
        return []


class TestFindMarker(unittest.TestCase):
    """真的跑模板匹配：把标记贴到一张黑图上。"""

    def frame_with_marker(self, x, y):
        frame = np.zeros((1440, 2560, 3), np.uint8)
        t = cv2.imread(MW.TEMPLATE)
        h, w = t.shape[:2]
        cx, cy = int(x * 2560), int(y * 1440)
        frame[cy - h // 2:cy - h // 2 + h, cx - w // 2:cx - w // 2 + w] = t
        return frame

    def test_a_marker_at_the_far_left_is_still_seen(self):
        seen = MW.MarkerWalk(OcrlessDevice(), 'lshift').find(self.frame_with_marker(0.1, 0.53))
        self.assertIsNotNone(seen)
        self.assertAlmostEqual(seen[0], -0.8, delta=0.02)

    def test_the_diamond_in_the_task_list_is_not_a_marker(self):
        self.assertIsNone(MW.MarkerWalk(OcrlessDevice(), 'lshift').find(self.frame_with_marker(0.03, 0.31)))


class TestMarkerWalk(unittest.TestCase):

    def test_turns_toward_the_marker_and_stops_on_arrival(self):
        task = FakeDevice()
        self.assertTrue(ScriptedWalk(task, [(0.3, 40), (0.0, 20), (0.0, 5)]).run((0.3, 40)))
        turns = [a for a in task.actions if a[0] == 'turn']
        self.assertTrue(turns and turns[0][1] > 0)
        self.assertEqual(task.actions[-2:], [('up', 'lshift'), ('up', 'w')])
        self.assertEqual(task.actions[:2], [('down', 'w'), ('down', 'lshift')])

    def test_jumps_when_stuck_then_gives_up(self):
        task = FakeDevice()
        self.assertFalse(ScriptedWalk(task, [(0.0, 23)]).run((0.0, 23)))
        self.assertEqual(task.actions.count(('key', 'space')), MW.MAX_JUMPS)
        self.assertEqual(task.actions[-2:], [('up', 'lshift'), ('up', 'w')])

    def test_sidesteps_left_then_right_when_jumping_does_not_help(self):
        task = FakeDevice()
        self.assertFalse(ScriptedWalk(task, [(0.0, 11)]).run((0.0, 11), timeout=120, sidesteps=3))
        sides = [a[1] for a in task.actions if a[0] == 'key' and a[1] in 'ad']
        self.assertEqual(sides, ['a', 'd', 'a'])
        self.assertEqual(task.actions.count(('key', 'space')), MW.MAX_JUMPS * 4)

    def test_getting_around_the_obstacle_reaches_the_target(self):
        task = FakeDevice()
        walker = ScriptedWalk(task, [(0.0, 11)] * 12 + [(0.0, 14), (0.0, 8), (0.0, 2)])
        self.assertTrue(walker.run((0.0, 11), timeout=120, arrive=2, sidesteps=4))
        self.assertIn(('key', 'a'), task.actions)

    def test_a_distance_that_drops_impossibly_fast_is_not_an_arrival(self):
        task = FakeDevice()
        walker = ScriptedWalk(task, [(0.0, 3), (0.0, 30), (0.0, 26), (0.0, 5)])
        self.assertTrue(walker.run((0.0, 35)))
        # 35 米后 0.5 秒读到 3 米是读错了，要一直走到真正读到 5 米
        self.assertEqual(walker.seen, [(0.0, 5)])

    def test_stops_when_the_target_gets_much_farther_than_it_was(self):
        task = FakeDevice()
        walker = ScriptedWalk(task, [(0.0, 30), (0.0, 22), (0.0, 40), (0.0, 41), (0.0, 5)])
        self.assertFalse(walker.run((0.0, 35)))
        self.assertEqual(walker.seen, [(0.0, 5)])

    def test_one_far_reading_is_not_a_fall(self):
        walker = ScriptedWalk(FakeDevice(), [(0.0, 30), (0.0, 22), (0.0, 72), (0.0, 20), (0.0, 5)])
        self.assertTrue(walker.run((0.0, 35)))

    def test_turns_back_toward_a_marker_that_slid_out_of_view(self):
        task = FakeDevice()
        self.assertTrue(ScriptedWalk(task, [(-0.6, 8), None, (-0.1, 6), (0.0, 2)]).run((-0.6, 9), arrive=2))
        turns = [a[1] for a in task.actions if a[0] == 'turn']
        # 看着标记往左转，标记丢了再朝左转一次
        self.assertEqual(sum(1 for dx in turns if dx < 0), 3)

    def test_a_marker_that_vanishes_up_close_means_the_wave_started(self):
        self.assertTrue(ScriptedWalk(FakeDevice(), [(0.0, 5), None]).run((0.0, 9), arrive=2))
        self.assertFalse(ScriptedWalk(FakeDevice(), [(0.0, 20), None]).run((0.0, 25)))

    def test_turning_before_any_walk_starts_the_timeline(self):
        walker = MW.MarkerWalk(FakeDevice(), 'lshift', clock=lambda: 5.0)
        walker.face(0.2)
        self.assertEqual(walker.steps, [{'turn': [67, 0], 't': 0.0}])

    def test_the_walk_is_recorded_as_a_replayable_timeline(self):
        walker = ScriptedWalk(FakeDevice(), [(0.3, 40), (0.0, 5)])
        walker.run((0.3, 40))
        self.assertEqual(walker.steps[0]['down'], 'w')
        self.assertTrue(any('turn' in s for s in walker.steps))
        self.assertEqual({s.get('up') for s in walker.steps if 'up' in s}, {'w', 'lshift'})
        first = walker.steps[-1]['t']
        walker.seen = [(0.0, 2)]
        walker.run((0.0, 4), arrive=2)
        self.assertGreater(walker.steps[-1]['t'], first)
        self.assertEqual([s['t'] for s in walker.steps], sorted(s['t'] for s in walker.steps))


class TestRoutes(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        rng = np.random.default_rng(1)
        self.room = rng.integers(0, 255, (1440, 2560, 3), dtype=np.uint8)
        self.other_room = rng.integers(0, 255, (1440, 2560, 3), dtype=np.uint8)

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def test_a_saved_route_is_found_again_only_for_the_same_spawn(self):
        lib = R.RouteLibrary(shipped_dir=None, learned_dir=self.folder)
        lib.save(self.room, (0.34, 0.25), [{'t': 0, 'down': 'w'}], name='room')
        lib = R.RouteLibrary(shipped_dir=None, learned_dir=self.folder)
        self.assertIsNotNone(lib.find(self.room, (0.33, 0.26)))
        # 同一个房间但目标在别处（比如镜像的图），或者别的房间
        self.assertIsNone(lib.find(self.room, (-0.1, 0.4)))
        self.assertIsNone(lib.find(self.other_room, (0.34, 0.25)))

    def test_on_the_same_map_the_view_does_not_have_to_match(self):
        lib = R.RouteLibrary(shipped_dir=None, learned_dir=self.folder)
        lib.save(self.room, (0.34, 0.25), [], 'defence_13', name='room')
        # 光线不同时同一张图的出生画面也会差很多
        self.assertIsNotNone(lib.find(self.other_room, (0.34, 0.25), 'defence_13'))
        self.assertIsNone(lib.find(self.other_room, (0.34, 0.25), 'defence_05'))
        self.assertIsNone(lib.find(self.other_room, (-0.1, 0.4), 'defence_13'))

    def test_a_route_that_worked_on_another_map_remembers_it(self):
        lib = R.RouteLibrary(shipped_dir=None, learned_dir=self.folder)
        lib.save(self.room, (0.34, 0.25), [], 'defence_14', name='room')
        lib.remember_map(lib.routes[-1], 'defence_01')
        lib = R.RouteLibrary(shipped_dir=None, learned_dir=self.folder)
        self.assertEqual(lib.routes[0].maps, {'defence_01', 'defence_14'})
        self.assertIsNotNone(lib.find(self.other_room, (0.34, 0.25), 'defence_01'))

    def test_a_walk_only_route_still_matches_after_reloading(self):
        lib = R.RouteLibrary(shipped_dir=None, learned_dir=self.folder)
        lib.save(self.room, (0.34, 0.25), [], 'defence_15', name='room')
        lib.replay_failed(lib.routes[-1])
        route = R.RouteLibrary(shipped_dir=None, learned_dir=self.folder).find(self.room, (0.34, 0.25))
        self.assertTrue(route.walk_only)

    def test_a_route_still_matches_at_another_resolution(self):
        lib = R.RouteLibrary(shipped_dir=None, learned_dir=self.folder)
        lib.save(self.room, (0.34, 0.25), [], name='room')
        self.assertIsNotNone(lib.find(cv2.resize(self.room, (1600, 900)), (0.34, 0.25)))

    def test_play_follows_the_timeline_and_releases_held_keys(self):
        lib = R.RouteLibrary(shipped_dir=None, learned_dir=self.folder)
        lib.save(self.room, (0, 0), [{'t': 0, 'down': 'w'}, {'t': 0.1, 'turn': [10, -2]},
                                     {'t': 0.2, 'down': 'shift_l'}, {'t': 0.3, 'down': 'f'}, {'t': 0.4, 'up': 'f'}], name='room')
        task = FakeDevice()
        R.play(task, lib.routes[-1], 'lshift')
        self.assertEqual(task.actions, [('down', 'w'), ('turn', 10, -2), ('down', 'lshift'), ('down', 'f'), ('up', 'f'),
                                        ('up', 'lshift'), ('up', 'w')])

    def test_play_never_holds_dodge_without_a_direction(self):
        lib = R.RouteLibrary(shipped_dir=None, learned_dir=self.folder)
        lib.save(self.room, (0, 0), [{'t': 0, 'down': 'shift_l'}, {'t': 0, 'down': 'w'}, {'t': 0.1, 'down': 'shift_l'},
                                     {'t': 0.2, 'up': 'w'}, {'t': 0.3, 'up': 'shift_l'}], name='room')
        task = FakeDevice()
        R.play(task, lib.routes[-1], 'lshift')
        self.assertEqual(task.actions, [('down', 'w'), ('down', 'lshift'), ('up', 'lshift'), ('up', 'w')])

    def test_the_shipped_grapple_route_loads(self):
        lib = R.RouteLibrary(learned_dir=None)
        grapple = next(r for r in lib.routes if r.name == 'grapple_room')
        self.assertIn('defence_08', grapple.maps)


if __name__ == '__main__':
    unittest.main()
