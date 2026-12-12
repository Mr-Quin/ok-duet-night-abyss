"""左侧任务栏上的波次「x/y」。"""
import re

import cv2

from src.run.observe import in_team

WAVE_BOX = (0.107, 0.343, 0.174, 0.386)
# 一拍读一次太慢了，打的时候技能要按得准时
READ_EVERY = 0.5
NO_WAVE = -1


def read_wave(texts):
    """texts 是识别出的一串文字，取第一个「x/y」的 x。"""
    for text in texts or ():
        if m := re.search(r"(\d)/\d", text):
            return int(m.group(1))
    return None


def white_text(img):
    # 波次是纯白字，底下的场景什么颜色都有；只留下接近纯白的像素，反成白底黑字
    mask = cv2.inRange(img, (0, 0, 0), (243, 243, 243))
    return cv2.cvtColor(mask, cv2.COLOR_GRAY2BGR)


class Waves:
    """current 是最近读到的波次，没开打或读不出来时是 NO_WAVE。读不出的那一拍保留上一次的值。"""

    def __init__(self, dev, clock, log=None):
        self.dev = dev
        self.clock = clock
        self.log = log or (lambda msg: None)
        self.reset()

    def reset(self):
        self.current = NO_WAVE
        self.read_at = float('-inf')

    def read(self):
        now = self.clock()
        if now - self.read_at < READ_EVERY:
            return self.current
        self.read_at = now
        img = self.dev.frame()
        if not in_team(self.dev, img):
            return self.current
        H, W = img.shape[:2]
        x0, y0, x1, y1 = WAVE_BOX
        crop = white_text(img[int(y0 * H):int(y1 * H), int(x0 * W):int(x1 * W)])
        wave = read_wave(i['t'] for i in self.dev.ocr(crop))
        if wave is not None and wave != self.current:
            self.current = wave
            self.log(f"当前波次 {wave}")
        return self.current

    def started(self, timeout):
        """等到读出波次；到点了还是 NO_WAVE 就返回 False。"""
        self.current = NO_WAVE
        end = self.clock() + timeout
        while self.read() == NO_WAVE:
            if self.clock() >= end:
                return False
            self.dev.sleep(0.2)
        return True
