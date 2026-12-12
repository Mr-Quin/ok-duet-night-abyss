# 扼守的波次超时：波次数字变了或者进了下一轮都重新计时
import unittest

from src.run.defence import Defence


class FakeWaves:
    def __init__(self):
        self.current = 0

    def read(self):
        return self.current


class FakeSkills:
    def ready(self, in_combat, detect_combat):
        return False


class FakeMission:
    def __init__(self):
        self.gave_up = False

    def give_up(self):
        self.gave_up = True


class FakeTask:
    def __init__(self):
        self.config = {'超时时间': 90}
        self.logs = []

    def combat_detection_enabled(self):
        return True


    def log_info(self, message):
        self.logs.append(message)


def defence(task, clock):
    # 不走 __init__：它会读地图和路线文件，这里只测计时
    d = Defence.__new__(Defence)
    d.task, d.clock = task, clock
    d.mission, d.waves, d.skills = FakeMission(), FakeWaves(), FakeSkills()
    d.wave, d.wave_since = d.waves.current, clock()
    return d


class TestDefenceTimer(unittest.TestCase):

    def setUp(self):
        self.now = 0
        self.task = FakeTask()
        self.d = defence(self.task, lambda: self.now)

    def test_rounds_with_the_same_wave_number_do_not_time_out(self):
        # 保护目标的扼守每轮都是 0/1
        for _ in range(7):
            self.now += 60
            self.d.next_round()
            self.assertTrue(self.d.tick())
        self.assertFalse(self.d.mission.gave_up)

    def test_a_wave_stuck_in_one_round_still_times_out(self):
        self.now += 89
        self.assertTrue(self.d.tick())
        self.now += 1
        self.assertFalse(self.d.tick())
        self.assertIn('波次超时，放弃这一局', self.task.logs)


if __name__ == '__main__':
    unittest.main()
