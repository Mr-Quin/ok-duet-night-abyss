"""一局里各种打法共用的东西：设备、开局和菜单的按钮、技能、按键、任务设置。"""
import time
from dataclasses import dataclass, field

from src.run.waves import Waves


@dataclass
class Kit:
    dev: object
    mission: object
    skills: object
    # {'combat', 'ultimate', 'geniemon', 'dodge', 'interact'} 对应的按键
    keys: dict
    # 任务自己的设置：超时时间、战斗侦测、挂机模式、开局向前走
    settings: dict = field(default_factory=dict)
    clock: object = time.time
    log: object = print
    # (slug, text) 记一个检查点：一行记录加一张当时的画面
    checkpoint: object = lambda slug, text: None

    def waves(self):
        return Waves(self.dev, self.clock, log=self.log)

    def text_in(self, region, img=None):
        """画面上 region 里识别出的文字，坐标是占整个画面的比例。"""
        img = self.dev.frame() if img is None else img
        H, W = img.shape[:2]
        x0, y0, x1, y1 = region
        crop = img[int(y0 * H):int(y1 * H), int(x0 * W):int(x1 * W)]
        return [dict(i, x=x0 + i['x'] * (x1 - x0), y=y0 + i['y'] * (y1 - y0)) for i in self.dev.ocr(crop)]

    def until(self, cond, timeout, act=None):
        """cond 成立返回 True；每次不成立先做 act 再等一会，到时间返回 False。"""
        end = self.clock() + timeout
        while True:
            if cond():
                return True
            if self.clock() >= end:
                return False
            if act:
                act()
            self.dev.sleep(0.2)
