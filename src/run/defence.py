"""扼守：先走到防守点，再在防守范围里打。

走的部分按出生点认路线：认得的重放录好的路线，认不得的按目标标记走，走到了就记成新路线。
"""
import os

from src.run.waves import NO_WAVE
from src.walk import routes
from src.walk.marker_walk import MarkerWalk
from src.walk.minimap import MapLibrary

RESET_WAVE_WAIT = 25


class Defence:
    names = ('扼守',)
    result_each_round = False

    def __init__(self, kit):
        self.kit = kit
        self.mission, self.skills, self.clock = kit.mission, kit.skills, kit.clock
        self.waves = kit.waves()
        self.maps = MapLibrary()
        self.routes = routes.RouteLibrary()
        self.wave, self.wave_since = -1, 0
        self.noted_since = None

    def begin(self):
        """一局开始：走到防守点。返回 False 表示没走到、已经放弃了这一局。"""
        self.waves.reset()
        self.skills.reset()
        # 刚进局内时小地图和目标标记还没画出来，按 ESC 也不出菜单
        self.kit.dev.sleep(2)
        if not self.walk():
            # 已经走了一段，离目标点旁的复位点最近；复位后不在防守范围里就从那儿再按标记走一次
            if not self.mission.reset_position() or not (self.wave_started(RESET_WAVE_WAIT) or
                                                         self.walk_from_here()):
                self.kit.log("复位后也没开始波次，放弃这一局")
                self.mission.give_up()
                return False
        self.wave, self.wave_since = self.waves.current, self.clock()
        return True

    def next_round(self):
        # 保护目标的扼守每轮只有一波，波次一直读成 0/1，只能靠进了下一轮来重新计时
        self.wave_since = self.clock()

    def tick(self):
        """在防守范围里打。返回 False 表示波次超时、已经放弃了这一局。"""
        settings = self.kit.settings
        wave = self.waves.read()
        in_combat = wave != NO_WAVE
        if wave != self.wave:
            self.wave, self.wave_since = wave, self.clock()
        # 读不出波次时也要计时，不然一直读不出就永远不会超时
        detect = settings.get("战斗侦测", True)
        timeout, waited = settings.get("超时时间", 120), self.clock() - self.wave_since
        # 正常一波二三十秒就打完，过了一半还没动多半是有怪卡在打不到的地方，留张画面看是哪儿
        if detect and waited >= timeout / 2 and self.noted_since != self.wave_since:
            self.noted_since = self.wave_since
            self.kit.checkpoint('wave-slow', f"波次 {wave} 已经 {int(waited)} 秒没变")
        if detect and waited >= timeout:
            self.kit.log("波次超时，放弃这一局")
            self.mission.give_up()
            return False
        if self.skills.ready(in_combat, detect):
            self.skills.tick()
        return True

    def wave_started(self, timeout=3, quiet=False):
        """到了目标点波次就会开始；没开始说明其实没到（比如距离读错了）。"""
        if self.waves.started(timeout):
            return True
        if not quiet:
            self.kit.log("走到了但波次没开始")
        return False

    def reach(self, walker, seen):
        # 波次开没开始才算数：进了防守范围标记就会消失，走法自己会以为是跟丢了
        walker.run(seen)
        if self.wave_started():
            return True
        # 有的图防守范围比 6 米小，停下来时还在范围外
        seen = walker.wait_for_marker(timeout=1)
        if seen is None:
            return False
        walker.run(seen, arrive=2)
        return self.wave_started()

    def walker(self):
        return MarkerWalk(self.kit.dev, self.kit.keys['dodge'], self.clock)

    def identify_map(self):
        name, score = self.maps.identify(self.kit.dev.frame())
        self.kit.log(f"地图 {name or '未知'}（{score:.2f}）")
        return name

    def walk_from_here(self):
        walker = self.walker()
        seen = walker.wait_for_marker(timeout=5)
        return seen is not None and self.reach(walker, seen)

    def walk(self):
        kit = self.kit
        walker = self.walker()
        seen = walker.wait_for_marker(timeout=10)
        if seen is None:
            kit.log("没找到目标标记")
            kit.dev.snapshot("walk_no_marker")
            return False
        map_name = self.identify_map()
        spawn, marker = kit.dev.frame(), (seen[0], walker.last_y)
        route = self.routes.find(spawn, marker, map_name)
        if route is not None and route.walk_only:
            kit.log(f"路线 {route.name} 回放走不到，按标记走")
            return self.reach(walker, seen)
        if route is not None:
            kit.log(f"按路线 {route.name} 走")
            routes.play(walker.dev, route, walker.dodge)
            # 回放直接走进了防守范围时标记已经消失，距离也读不出来
            if self.wave_started(timeout=1, quiet=True):
                self.routes.remember_map(route, map_name)
                return True
            seen = walker.wait_for_marker(timeout=3)
            if seen is not None and self.reach(walker, seen):
                self.routes.remember_map(route, map_name)
                return True
            # 回放是照着录下的按键走的，差一点就会被挡住；学的时候按标记走得到，以后就只按标记走
            self.routes.replay_failed(route)
            return False
        near, score, offset = self.routes.closest(spawn, marker)
        if near is not None:
            kit.log(f"没有对上的路线，最像 {near.name}：画面 {score:.2f}，标记差 {offset:.3f}")
        if self.reach(walker, seen):
            path = self.routes.save(spawn, marker, walker.steps, map_name)
            kit.log(f"记下这条路线：{os.path.basename(path)}")
            return True
        return False
