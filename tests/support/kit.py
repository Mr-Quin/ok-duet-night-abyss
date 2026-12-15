"""给打法测试用的 Kit：按区域给出 OCR 读到的文字，记下按过的键。"""
import numpy as np

from src.device.base import Device
from src.run.kit import Kit


class Dev(Device):
    def __init__(self):
        self.now = 0.0
        self.keys = []
        self.held = []

    def frame(self):
        return np.zeros((90, 160, 3), np.uint8)

    def find(self, img, label, region=None, threshold=None):
        return False

    def ocr(self, img, threshold=None):
        return []

    def key(self, name, hold=None):
        self.keys.append(name)

    def key_down(self, name):
        self.held.append(('down', name))

    def key_up(self, name):
        self.held.append(('up', name))

    def snapshot(self, name, frame=None):
        pass

    def sleep(self, seconds):
        self.now += seconds


class Mission:
    def __init__(self, resets=True):
        self.resets = resets
        self.gave_up = False
        self.reset_count = 0

    def give_up(self):
        self.gave_up = True

    def reset_position(self):
        self.reset_count += 1
        return self.resets


class Skills:
    def __init__(self):
        self.ticks = 0

    def reset(self):
        pass

    def tick(self):
        self.ticks += 1

    def ready(self, in_combat, detect):
        return in_combat


class Waves:
    """readings 是每次读到的波次，用完后重复最后一个。"""

    def __init__(self, readings=(-1,)):
        self.readings = list(readings)
        self.current = self.readings[0]

    def reset(self):
        pass

    def read(self):
        self.current = self.readings.pop(0) if len(self.readings) > 1 else self.readings[0]
        return self.current

    def started(self, timeout):
        return self.read() != -1


class FakeKit(Kit):
    """shown 按区域给出每次读到的文字，用完后重复最后一个；clock 不给时用设备的时间。"""

    def __init__(self, shown=None, settings=None, mission=None, clock=None, waves=(-1,), **keys):
        dev = Dev()
        self.logs = []
        super().__init__(dev, mission or Mission(), Skills(), dict({'dodge': 'shift', 'interact': 'g'}, **keys),
                         settings or {}, clock or (lambda: dev.now), self.logs.append)
        self.shown = {k: list(v) for k, v in (shown or {}).items()}
        self.wave_readings = waves
        self.checkpoints = []
        self.checkpoint = lambda slug, text: self.checkpoints.append((slug, text))

    def waves(self):
        return Waves(self.wave_readings)

    def text_in(self, region, img=None):
        seq = self.shown.get(region, [''])
        text = seq.pop(0) if len(seq) > 1 else seq[0]
        return [{'t': text, 'x': 0.5, 'y': 0.5}] if text else []
