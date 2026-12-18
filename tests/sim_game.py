"""代替游戏的模拟：RunLoop 直接拿它当任务、导航和画面来跑。

游戏按自己的时钟走阶段，对循环的动作（开局、撤离、开局前的加成弹窗、自动轮次设置）做出反应，各段时长取自
委托扼守的实跑日志。faults 打开实机上见过的毛病，实跑里出过的问题在这里几毫秒就能重放。
"""
from types import SimpleNamespace

from src.run import observe as O

# 实跑日志里的时长：进图加载、一轮打完到弹窗之间的过场、自动继续时弹窗和加成弹窗各停多久、最后一轮或撤离后到结算
LOADING = 6.9
BETWEEN = 1.7
AUTO_DIALOG = 1.1
AUTO_POPUP = 1.1
SETTLING = 5.4
LEAVING = 6.6
LIMIT = 3600


class SimTimeout(AssertionError):
    pass


class Evidence:
    def __init__(self):
        self.slugs = []

    def record(self, slug, text, frame=None):
        self.slugs.append(slug)


class SimGame:
    def __init__(self, mode='扼守/无尽', round_secs=(37, 22, 34), ignore_quits=0, auto_ignored=False,
                 result_unreadable=False):
        """ignore_quits：游戏吞掉的撤离点击次数。auto_ignored：nav 设了自动轮次但游戏里还是关着。
        result_unreadable：结算界面在，但认成 OTHER。"""
        self.mode, self.round_secs = mode, round_secs
        self.ignore_quits, self.auto_ignored, self.result_unreadable = ignore_quits, auto_ignored, result_unreadable
        self.now = 0.0
        self.auto = 0
        self.auto_left = 0
        self.rounds_played = 0
        self.phase, self.until, self.then = 'world', None, None
        self.calls = []
        self.log = []
        self.evidence = Evidence()

    # ---- 游戏自己的时钟 ----

    def go_to(self, phase, lasts=None, then=None):
        self.phase = phase
        self.until = None if lasts is None else self.now + lasts
        self.then = then

    def sleep(self, seconds):
        self.now += seconds
        if self.now > LIMIT:
            raise SimTimeout(f'still going after {LIMIT} s, last phase {self.phase}')
        while self.until is not None and self.now >= self.until:
            self.then()

    def round_starts(self):
        self.go_to('in_run', self.round_secs[min(self.rounds_played, len(self.round_secs) - 1)], self.round_ends)

    def round_ends(self):
        self.rounds_played += 1
        self.go_to('other', BETWEEN, self.dialog_shows)

    def dialog_shows(self):
        if self.auto_left:
            self.auto_left -= 1
            self.go_to('round_dialog', AUTO_DIALOG, lambda: self.go_to('manual', AUTO_POPUP, self.round_starts))
        elif self.auto:
            self.go_to('round_dialog', SETTLING, self.result_shows)
        else:
            self.go_to('round_dialog')

    def result_shows(self):
        self.go_to('result')

    # ---- 循环看到的画面 ----

    def look(self, dev):
        if self.phase == 'result' and self.result_unreadable:
            return O.OTHER
        return {'in_run': O.IN_RUN, 'round_dialog': O.ROUND_DIALOG, 'manual': O.MANUAL, 'result': O.RESULT,
                'start': O.START}.get(self.phase, O.OTHER)

    # ---- 任务和开局、弹窗那些按钮 ----

    def log_info(self, msg, **kw):
        self.log.append(msg)

    def info_set(self, key, value):
        pass

    def lost(self):
        return False

    def send_key(self, key):
        self.calls.append(('key', key))

    def close_menu(self):
        self.send_key('esc')

    def wait_until(self, condition, time_out=0, raise_if_not_found=False, post_action=None):
        end = self.now + time_out
        while not condition():
            if self.now >= end:
                return False
            (post_action or (lambda: self.sleep(0.5)))()
        return True

    def start(self):
        self.calls.append('start')
        if self.phase in ('start', 'result'):
            # 自动轮次设成 N，游戏打完第一轮后还会自己继续 N 次，弹窗上 N/N 时也还会继续
            self.auto_left = self.auto
            self.rounds_played = 0
            self.go_to('manual')

    def drop_rate(self, between_rounds=False, round_now=0):
        self.calls.append(('manual', between_rounds))
        if self.phase == 'manual' and self.until is None:
            self.go_to('other', LOADING, self.round_starts)

    def retreat(self):
        self.calls.append('retreat')
        if self.phase != 'round_dialog':
            return
        if self.ignore_quits:
            self.ignore_quits -= 1
            return
        self.go_to('other', LEAVING, self.result_shows)

    # ---- 导航 ----

    def go(self, target):
        self.calls.append(('go', target))
        self.go_to('world' if type(target).__name__ == 'World' else 'start')

    def where(self):
        return SimpleNamespace(screen=self.phase, info={'mode': self.mode}, in_run=self.phase == 'in_run')

    def set_auto_rounds(self, n):
        self.calls.append(('auto', n))
        if not self.auto_ignored:
            self.auto = n

    def dismiss_popup(self):
        return False


class Fighter:
    """代替 Defence 等打法：一直打下去。"""
    names = ('扼守', '驱离', '探险')
    result_each_round = False

    def __init__(self, kit):
        pass

    def begin(self):
        return True

    def tick(self):
        return True

    def next_round(self):
        pass
