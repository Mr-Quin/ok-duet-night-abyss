# 扼守的波次超时：波次数字变了或者进了下一轮都重新计时
import unittest

from src.run.defence import Defence
from tests.support.kit import FakeKit, Waves


def defence(kit):
    # 不走 __init__：它会读地图和路线文件，这里只测计时
    d = Defence.__new__(Defence)
    d.kit, d.mission, d.skills, d.clock = kit, kit.mission, kit.skills, kit.clock
    d.waves = Waves([0])
    d.wave, d.wave_since = 0, kit.clock()
    d.noted_since = None
    return d


class TestDefenceTimer(unittest.TestCase):

    def setUp(self):
        self.now = 0
        self.kit = FakeKit(settings={'超时时间': 90}, clock=lambda: self.now)
        self.d = defence(self.kit)

    def test_rounds_with_the_same_wave_number_do_not_time_out(self):
        # 保护目标的扼守每轮都是 0/1
        for _ in range(7):
            self.now += 60
            self.d.next_round()
            self.assertTrue(self.d.tick())
        self.assertFalse(self.kit.mission.gave_up)

    def test_a_wave_stuck_in_one_round_still_times_out(self):
        self.now += 89
        self.assertTrue(self.d.tick())
        self.now += 1
        self.assertFalse(self.d.tick())
        self.assertIn('波次超时，放弃这一局', self.kit.logs)
        self.assertTrue(self.kit.mission.gave_up)

    def test_a_wave_past_half_the_timeout_is_recorded_once(self):
        self.now += 44
        self.d.tick()
        self.assertEqual(self.kit.checkpoints, [])
        self.now += 1
        self.d.tick()
        self.now += 10
        self.d.tick()
        self.assertEqual(self.kit.checkpoints, [('wave-slow', '波次 0 已经 45 秒没变')])

    def test_each_round_gets_its_own_record_of_a_slow_wave(self):
        self.now += 45
        self.d.tick()
        self.d.next_round()
        self.now += 50
        self.d.tick()
        self.assertEqual(len(self.kit.checkpoints), 2)

    def test_skills_are_cast_only_in_a_fight(self):
        self.d.tick()
        self.assertEqual(self.kit.skills.ticks, 1)
        self.d.waves = Waves([-1])
        self.d.tick()
        self.assertEqual(self.kit.skills.ticks, 1)


if __name__ == '__main__':
    unittest.main()
