"""探险：走到「操作装置」，按交互键打开机关，再按 F 快速破解，之后和避险一样打怪攒满血清。

装置只在开局时操作一次；之后每一轮之间只有轮次弹窗和选密函，开着自动轮次时游戏自己处理。
"""
from src.run.expulsion import PROGRESS_BOX, Expulsion
from src.walk.marker_walk import STEER, MarkerWalk

# 走到装置前时右边出现的「F ▸ 操作」提示。标记旁的「操作装置」也会落进这个框，不能算
PROMPT_BOX = (0.55, 0.45, 0.85, 0.55)
PROMPT = '操作'
NOT_PROMPT = '装置'
# 机关界面右下角的「快速破解」按钮，按 F；破解后中间显示「破解成功」
QUICK_SOLVE_BOX = (0.75, 0.82, 0.95, 0.91)
QUICK_SOLVE = '快速破解'
SOLVED_BOX = (0.6, 0.45, 0.85, 0.55)
SOLVED = '破解成功'
# 打开装置后任务栏才有「血清 0%」
SERUM = '血清'
# 标记显示 2 米时提示还没出来，要再往前挪一点
ARRIVE_METRES = 2
NUDGES = 12
# 探险只有三张图，开局时标记落在画面上的位置（比例框）各不相同。高台的装置在楼上，跟着标记走不上去，
# 认出来就直接放弃换一局
MAPS = {'平地': (0.44, 0.28, 0.49, 0.34), '高台': (0.29, 0.54, 0.34, 0.62), '电梯': (0.50, 0.69, 0.56, 0.77)}
UNREACHABLE = ('高台',)


def which_map(x, y):
    """开局时标记在 (x, y)（占画面宽高的比例）是哪张图，认不出时 None。"""
    for name, (x0, y0, x1, y1) in MAPS.items():
        if x0 <= x <= x1 and y0 <= y <= y1:
            return name
    return None


# 标记偏得比这还多时只转不走，边走边转会从装置旁边走过去
TURN_ONLY = 0.3
# 走路读错距离时会提前停下，标记还显示这么远就迈大步
FAR_METRES = 4


class Exploration(Expulsion):
    names = ('探险',)
    result_each_round = False
    # 每局的地图都是新拼的，这局走不到装置，下一局多半换了个能走到的布局
    max_give_ups = 8

    def begin(self):
        kit = self.kit
        kit.skills.reset()
        kit.dev.sleep(2)
        if self.shows(PROGRESS_BOX, SERUM):
            # 装置已经操作过（比如接手一局打到一半的），直接打怪攒血清
            kit.log("装置已打开，继续攒血清")
            self.restart_timer()
            return True
        walker = self.walker()
        seen = walker.wait_for_marker(timeout=10)
        if seen is None:
            kit.log("没找到装置标记，放弃这一局")
            kit.mission.give_up()
            return False
        name = which_map(0.5 + seen[0] / 2, walker.last_y)
        if name in UNREACHABLE:
            kit.log(f"探险地图「{name}」走不到装置，换一局")
            kit.mission.give_up()
            return False
        walker.run(seen, arrive=ARRIVE_METRES)
        if not self.operate(walker):
            kit.log("没能操作装置，放弃这一局")
            kit.dev.snapshot("explore_operate_failed")
            kit.mission.give_up()
            return False
        self.restart_timer()
        return True

    def walker(self):
        return MarkerWalk(self.kit.dev, self.kit.keys['dodge'], self.clock)

    def operate(self, walker):
        kit, dev = self.kit, self.kit.dev
        for _ in range(NUDGES):
            if self.shows(PROMPT_BOX, PROMPT, unless=NOT_PROMPT):
                break
            # 走到时装置常在身侧，直接往前挪会顶着旁边的东西；先把标记转到正前方
            seen = walker.find(dev.frame())
            if seen and abs(seen[0]) > STEER:
                walker.face(seen[0])
                dev.sleep(0.2)
                if abs(seen[0]) > TURN_ONLY:
                    continue
            if seen and seen[1] is not None and seen[1] > FAR_METRES:
                # 还远时多半是被台阶、矮墙挡住了，边跳边走
                dev.key_down('w')
                dev.key('space', hold=0.1)
                dev.sleep(0.7)
                dev.key_up('w')
            else:
                dev.key('w', hold=0.25)
            dev.sleep(0.3)
        else:
            return False
        kit.log("操作装置")
        if not kit.until(lambda: self.shows(QUICK_SOLVE_BOX, QUICK_SOLVE), 6,
                         act=lambda: self.press(kit.keys['interact'])):
            return False
        kit.log("快速破解")
        return kit.until(lambda: self.shows(SOLVED_BOX, SOLVED) or not self.shows(QUICK_SOLVE_BOX, QUICK_SOLVE), 6,
                         act=lambda: self.press('f'))

    def press(self, key):
        self.kit.dev.key(key)
        # 按完要等界面反应
        self.kit.dev.sleep(1)
