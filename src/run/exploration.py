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
# 装置常在柱子、墙后面，直着走过不去
SIDESTEPS = 4
WALK_SECONDS = 60

DODGE = 'dodge'
# 探险只有这几张图，开局时标记落在画面上的位置（比例框）各不相同。认出来就复位（如果要）后按这串键
# 走到装置前，比跟着标记走可靠得多；按键和时长取自 src/tasks/fullauto/AutoExploration_Fast.py。
# ('down', 键) / ('up', 键) / ('tap', 键, 按住秒数, 之后等几秒) / ('wait', 秒)；DODGE 换成闪避键
MAPS = {
    '平地': ((0.44, 0.28, 0.49, 0.34), True, [
        ('down', 'a'), ('wait', 0.1), ('tap', DODGE, 1.1, 0), ('up', 'a'), ('wait', 0.6)]),
    '高台': ((0.29, 0.54, 0.34, 0.62), False, [
        ('down', 'w'), ('wait', 0.1), ('down', DODGE), ('wait', 1.2), ('tap', DODGE, 0.2, 0.3),
        ('down', DODGE), ('wait', 0.1), ('down', 'a'), ('wait', 0.1), ('tap', 'space', 0.1, 0.1),
        ('tap', DODGE, 0.2, 0.3), ('tap', 'space', 0.1, 0.7), ('up', DODGE), ('up', 'w'), ('wait', 0.1),
        ('up', 'a'), ('wait', 0.6)]),
    '电梯': ((0.50, 0.69, 0.56, 0.77), True, [
        ('down', 'a'), ('wait', 0.1), ('down', DODGE), ('wait', 0.8), ('tap', DODGE, 0.2, 0.8),
        ('tap', DODGE, 0.2, 1.6), ('down', 's'), ('up', 'a'), ('wait', 0.3), ('tap', 'space', 0.1, 0.4),
        ('tap', 'space', 0.1, 0.4), ('tap', 'space', 0.1, 0.7), ('up', DODGE), ('up', 's'), ('wait', 0.6)]),
}
# 这些按键是按着左 Alt 调出来的，照样按着
FREE_CURSOR = 'lalt'


def which_map(x, y):
    """开局时标记在 (x, y)（占画面宽高的比例）是哪张图，认不出时 None。"""
    for name, ((x0, y0, x1, y1), _, _) in MAPS.items():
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
        if name is None:
            walker.run(seen, timeout=WALK_SECONDS, arrive=ARRIVE_METRES, sidesteps=SIDESTEPS)
        elif not self.follow(name):
            kit.log("复位角色失败，放弃这一局")
            kit.mission.give_up()
            return False
        if not self.operate(walker):
            kit.log("没能操作装置，放弃这一局")
            kit.dev.snapshot("explore_operate_failed")
            kit.mission.give_up()
            return False
        self.restart_timer()
        return True

    def follow(self, name):
        _, reset, script = MAPS[name]
        kit, dev = self.kit, self.kit.dev
        kit.log(f"探险地图「{name}」，按固定路线走到装置")
        if reset and not kit.mission.reset_position():
            return False
        dodge = kit.keys['dodge']
        held = set()
        dev.key_down(FREE_CURSOR)
        try:
            for step in script:
                op, args = step[0], [dodge if a == DODGE else a for a in step[1:]]
                if op == 'down':
                    dev.key_down(args[0])
                    held.add(args[0])
                elif op == 'up':
                    dev.key_up(args[0])
                    held.discard(args[0])
                elif op == 'tap':
                    dev.key(args[0], hold=args[1])
                    held.discard(args[0])
                    dev.sleep(args[2])
                else:
                    dev.sleep(args[0])
        finally:
            for key in held:
                dev.key_up(key)
            dev.key_up(FREE_CURSOR)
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
            far = seen and seen[1] is not None and seen[1] > FAR_METRES
            dev.key('w', hold=0.8 if far else 0.25)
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
