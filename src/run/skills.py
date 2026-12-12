"""打的时候按「全局技能设定」的四个技能槽放技能，每个槽按自己的释放频率来。"""
import random
import re

from src.run.observe import in_team

SLOTS = 4
NOT_USED = "不使用"
COMBAT = "战技"
CTRL_COMBAT = "Ctrl+战技（赛琪专属）"
ULTIMATE = "终结技"
GENIEMON = "魔灵支援"
ATTACK = "普攻"
HEAVY = "重击"
SUYI = "自动苏乙终结技"
KEEP_ON = "保持开关类终结技开启"
TAP = 0.01
# 终结技图标右上角的消耗数字。框不能再往右，右边魔灵支援的冷却秒数会被读成消耗
ULTIMATE_COST_BOX = (0.905, 0.855, 0.945, 0.905)
JITTER = (0.8, 1.2)


class Skills:
    """keys 是 {'combat', 'ultimate', 'geniemon'} 对应的按键。"""

    def __init__(self, dev, settings, keys, clock, jitter=random.uniform):
        self.dev = dev
        self.settings = settings
        self.keys = keys
        self.clock = clock
        self.jitter = jitter
        self.reset()

    def reset(self):
        """下一拍每个槽都放一次。"""
        self.due = [float('-inf')] * SLOTS

    def ready(self, in_combat, detect_combat):
        """现在能不能放。开着「战斗侦测」时只认战斗判据；关着时在局内就放。"""
        if in_combat:
            return True
        return not detect_combat and in_team(self.dev, self.dev.frame())

    def tick(self):
        for n in range(SLOTS):
            skill = self.settings.get(f"技能{n + 1}", NOT_USED)
            if skill == NOT_USED or self.clock() < self.due[n]:
                continue
            interval = float(self.settings.get(f"技能{n + 1}_释放频率", 5.0))
            self.due[n] = self.clock() + interval * self.jitter(*JITTER)
            self.cast(skill)
            self.dev.sleep(float(self.settings.get(f"技能{n + 1}_释放后等待", 0.0)))

    def cast(self, skill):
        dev, keys = self.dev, self.keys
        if skill == COMBAT:
            dev.key(keys['combat'], hold=TAP)
        elif skill == CTRL_COMBAT:
            # Ctrl 要先按住一会儿，游戏才不会当成单按战技；卡顿或者 30 帧时 0.4 秒也够
            dev.key_down('CONTROL')
            try:
                dev.sleep(0.4)
                dev.key(keys['combat'], hold=TAP)
                dev.sleep(0.05)
            finally:
                dev.key_up('CONTROL')
        elif skill == ULTIMATE:
            dev.key(keys['ultimate'], hold=TAP)
        elif skill == GENIEMON:
            dev.key(keys['geniemon'], hold=TAP)
        elif skill == ATTACK:
            dev.attack()
        elif skill == HEAVY:
            dev.attack(hold=float(self.settings.get("重击长按时间", 1.5)))
        elif skill == SUYI:
            img = dev.frame()
            if dev.find(img, 'suyi_q_off') and not dev.find(img, 'suyi_q_on'):
                dev.key(keys['ultimate'], hold=TAP)
            else:
                dev.attack()
        elif skill == KEEP_ON:
            # 读不出消耗时不按，按了会把开着的关掉
            if self.ultimate_cost():
                dev.key(keys['ultimate'], hold=TAP)

    def ultimate_cost(self):
        """终结技的消耗，读不出来为 None。开关类终结技开着时显示 0。"""
        img = self.dev.frame()
        H, W = img.shape[:2]
        x0, y0, x1, y1 = ULTIMATE_COST_BOX
        crop = img[int(y0 * H):int(y1 * H), int(x0 * W):int(x1 * W)]
        numbers = [i['t'] for i in self.dev.ocr(crop) if re.fullmatch(r'\d+', i['t'])]
        return int(numbers[0]) if numbers else None
