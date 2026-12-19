"""按「任务」跑完若干局：导航进关卡，按关卡类型选打法，每一拍认出阶段交给对应的处理。

阶段每一拍都重新从画面认，不靠记忆；记下来的只有画面上看不出的东西：打了几局、这一局看到
几个轮次弹窗、这一局是不是已经开始了。所以中途接手、手动点过、漏看了一次切换都不要紧。
"""
import time
from dataclasses import dataclass
from typing import Optional

from src.device.okscript import OkScriptDevice
from src.nav import NavError, NoLetters, NoSuchEntry, NotOffered, World
from src.evidence import checkpoint
from src.run import observe as O
from src.run.defence import Defence
from src.run.expulsion import Expulsion
from src.run.exploration import Exploration
from src.run.kit import Kit
from src.run.mission import MissionControl
from src.run.skills import Skills

BEHAVIOURS = (Defence, Exploration, Expulsion)
# 认不出的画面（加载、菜单、别的弹窗）停留这么久就交给导航重新进关卡
STALL_SECONDS = 20
# 开着游戏的自动轮次时，轮次弹窗倒计时约 10 秒后会自己继续；超过这么久还在，就按没开处理
HANDS_OFF_DIALOG_WAIT = 20
ESC_MENU_WAIT = 3
# 认不出的画面停这么久先看看是不是能就地关掉的提示，比如委托密函整点刷新
POPUP_WAIT = 2
MAX_FAILURES = 3
RETRY_SECONDS = 10
RUN_HUD_WAIT = 8
# 驱逐的怪偶尔卡在地图里，同一个关卡连着放弃这么多次就停下，不再重开
MAX_GIVE_UPS = 3
# 打完过轮次再放弃的局不算连续失败，但一局都结算不了时总得停：上次结算以来放弃这么多次就停
MAX_GIVE_UPS_WITHOUT_RESULT = 5
LEAVE_WAIT = 60
# 一局打完后去领奖，至少隔这么久一次
CLAIM_EVERY = 30 * 60


class JobStopped(Exception):
    """再打下去也没用，整个任务停下，不重试。"""


class GaveUpTooOften(JobStopped):
    pass


class RunLost(JobStopped):
    pass


class UnsupportedMission(Exception):
    def __init__(self, mode):
        super().__init__(mode)
        self.mode = mode


@dataclass(frozen=True)
class Job:
    target: object
    rounds: int = 1
    runs: int = 0
    element: Optional[str] = None


def task_keys(task):
    return {'combat': task.get_combat_key(), 'ultimate': task.get_ultimate_key(),
            'geniemon': task.get_geniemon_key(), 'dodge': task.get_dodge_key(), 'interact': task.get_interact_key()}


class RunLoop:
    def __init__(self, task, nav, job, observer=None, clock=time.time, behaviours=BEHAVIOURS, between_runs=None,
                 mission=None, skills=None, keys=None, stops=(), settings=None, checkpoint=None, info=None):
        """between_runs：一局打完后调用（最多每 CLAIM_EVERY 秒一次），可以随意导航，之后重新进关卡。

        mission 管开局、弹窗和撤离的按钮（见 mission.py），skills 按技能槽放技能（见 skills.py），
        不给时用任务的「全局任务设定」和「全局技能设定」。keys 是各种按键，不给时从任务的按键设置里读。
        stops 是表示有人叫停的异常，碰到时不重试、直接往外抛。
        settings 是这次跑用的设置，不给就用任务自己的；checkpoint(slug, text) 和 info 字典是记检查点、记进度的去处，
        不给就走任务自己的。
        """
        self.task, self.nav, self.job = task, nav, job
        self.sink, self.info = checkpoint, info
        self.between_runs = between_runs
        self.between_at = float('-inf')
        self.behaviours = behaviours
        self.observer = observer or O.Observer(OkScriptDevice(task))
        self.mission = mission or MissionControl(self.observer.dev, task.commission_config, log=task.log_info)
        keys = keys if keys is not None else task_keys(task)
        self.skills = skills or Skills(self.observer.dev, task.commission_skill_config, keys, clock)
        self.kit = Kit(self.observer.dev, self.mission, self.skills, keys, settings if settings is not None else getattr(task, 'config', {}),
                       clock, task.log_info, lambda slug, text: self.record(f'run{self.runs_done + 1}-{slug}', text))
        self.stops = (JobStopped,) + tuple(stops)
        self.clock = clock
        self.behaviour = None
        self.mode = ''
        self.hands_off = False
        self.runs_done = 0
        self.give_ups = 0
        self.give_ups_since_result = 0
        self.live = False
        self.rounds_seen = 0
        self.fought = False
        self.left = False
        self.acted_on, self.acted_at = None, 0
        self.renavigated_at = 0
        self.failures = 0
        # 每一局怎么结束的：(打完|失败|放弃, 打完几轮)
        self.runs = []

    def record(self, slug, text):
        if self.sink is not None:
            self.sink(slug, text)
        else:
            checkpoint(self.task, slug, text)

    def info_set(self, key, value):
        if self.info is not None:
            self.info[key] = value
        else:
            self.task.info_set(key, value)

    def enter(self):
        self.nav.go(self.job.target)
        self.mode = self.nav.where().info.get('mode') or ''
        kind = next((b for b in self.behaviours if any(n in self.mode for n in b.names)), None)
        if kind is None:
            raise UnsupportedMission(self.mode)
        if type(self.behaviour) is not kind:
            self.behaviour = kind(self.kit)
        if self.job.element:
            self.nav.set_element(self.job.element)
        self.hands_off = self.job.rounds > 1
        # 自动轮次 N 是打完第一轮后再自动继续 N 次，弹窗上 N/N 时还会继续一轮，所以一局一共 N+1 轮；0 是关掉
        self.nav.set_auto_rounds(self.job.rounds - 1 if self.hands_off else 0)
        self.live = False

    def run(self):
        self.enter_with_retries()
        last = None
        while True:
            now = self.clock()
            state = self.observer.next(now)
            if state != last:
                self.task.log_info(f"阶段：{state}")
                last = state
            if state is not None:
                try:
                    if getattr(self, 'on_' + state)(now):
                        break
                except self.stops:
                    raise
                except Exception as e:
                    self.failures += 1
                    self.record(f'run{self.runs_done + 1}-{state}-error', f"{state} 处理出错：{e}")
                    if self.failures >= MAX_FAILURES:
                        raise JobStopped(f"{state} 连续出错 {self.failures} 次：{e}，先停止") from e
                    self.task.log_info("重新导航到关卡")
                    self.enter()
            self.task.sleep(0.1)
        self.nav.go(World())

    def enter_with_retries(self):
        for attempt in range(MAX_FAILURES):
            try:
                return self.enter()
            except (NoSuchEntry, NoLetters, NotOffered):
                raise
            except NavError as e:
                if attempt == MAX_FAILURES - 1:
                    raise
                self.task.log_info(f"导航出错（{e}），回大世界后重试")
                self.nav.go(World())

    def done(self):
        return bool(self.job.runs) and self.runs_done >= self.job.runs

    def on_in_run(self, now):
        if not self.live:
            # in_run 只认得出 HUD，大世界里也有；开局前用导航确认真的在局内，HUD 刚进局时还没画出来，等几秒
            if not self.task.wait_until(lambda: self.nav.where().in_run, time_out=RUN_HUD_WAIT, post_action=self.pause,
                                        raise_if_not_found=False):
                self.task.log_info("看着像局内但不是，重新导航到关卡")
                self.enter()
                return
            self.live = True
            # 重新导航每次都能走到开始界面，所以只有真的进了局才算出错后缓过来了
            self.failures = 0
            self.rounds_seen = 0
            self.left = False
            self.record(f'run{self.runs_done + 1}-start', f"第 {self.runs_done + 1} 局开始（{self.mode}）")
            if not self.behaviour.begin():
                self.gave_up()
        elif not self.behaviour.tick():
            self.gave_up()
        self.fought = self.live

    def gave_up(self):
        self.runs.append(('放弃', self.rounds_seen))
        self.record(f'run{self.runs_done + 1}-gave-up', f"第 {self.runs_done + 1} 局放弃，已打完 {self.rounds_seen} 轮")
        self.live = False
        # 打完过轮次的局奖励已经到手，只有一轮都没打完就放弃的才算连续失败
        self.give_ups = 0 if self.rounds_seen else self.give_ups + 1
        allowed = getattr(self.behaviour, 'max_give_ups', MAX_GIVE_UPS)
        if self.give_ups >= allowed:
            raise GaveUpTooOften(f"连续放弃 {self.give_ups} 局，先停止")
        self.give_ups_since_result += 1
        if self.give_ups_since_result >= max(allowed, MAX_GIVE_UPS_WITHOUT_RESULT):
            raise GaveUpTooOften(f"上次结算后已放弃 {self.give_ups_since_result} 局，先停止")
        # 放弃后回到手册或大世界，不会回开始界面，等加载完就重新进关卡
        def left():
            state = self.nav.where()
            return state.screen != 'unknown' and not state.in_run
        self.task.wait_until(left, time_out=LEAVE_WAIT, post_action=self.pause, raise_if_not_found=False)
        self.enter()

    def pause(self):
        # nav.where() 是整帧 OCR，连着读会占满一个核，游戏正在加载
        self.task.sleep(0.5)

    def count_round(self):
        """打完一轮后第一次看到轮次弹窗、结算或加成选择时算一轮，到下一次局内之前不再算。"""
        if not self.fought:
            return
        self.fought = False
        self.failures = 0
        self.rounds_seen += 1
        self.info_set("当前轮次", self.rounds_seen)
        self.behaviour.next_round()
        self.record(f'run{self.runs_done + 1}-round{self.rounds_seen}',
                    f"第 {self.runs_done + 1} 局第 {self.rounds_seen} 轮已完成")

    def game_goes_on(self, now):
        """开着自动轮次时，轮次之间的画面先留给游戏自己继续，停太久才自己处理。"""
        return self.hands_off and now - self.observer.since < HANDS_OFF_DIALOG_WAIT

    def on_round_dialog(self, now):
        self.count_round()
        if not self.due(now) or self.game_goes_on(now):
            return
        self.record(f'run{self.runs_done + 1}-leave',
                    "轮次弹窗没有自动继续，撤离" if self.hands_off else f"已打完 {self.rounds_seen} 轮，撤离")
        self.mission.retreat()
        self.left = True
        self.acted(now)

    def on_manual(self, now):
        # 轮次弹窗偶尔认不出来，紧接着的加成选择也说明这一轮打完了
        if self.live:
            self.count_round()
        # 自动轮次的下一轮开局前会弹加成选择，自己倒计时开局；这时去点会把开局取消，游戏就停在结算界面不再继续
        if self.live and self.behaviour.result_each_round and self.game_goes_on(now):
            return
        self.mission.drop_rate(between_rounds=self.live, round_now=self.rounds_seen)

    def on_letter(self, now):
        if self.live and self.game_goes_on(now):
            return
        self.mission.letter(between_rounds=self.live)

    def on_letter_reward(self, now):
        self.mission.letter_reward()

    def on_result(self, now):
        if self.live and self.behaviour.result_each_round:
            # 每轮打完都出一次结算界面，自动轮次没打完时游戏倒计时几秒后自己开下一轮；一直停在这里才是整局结束
            self.count_round()
            if self.game_goes_on(now):
                return
        finished = self.live
        if finished:
            self.finish_run()
        if self.done():
            return True
        if finished and self.between_runs and self.clock() - self.between_at >= CLAIM_EVERY:
            self.between_runs()
            self.between_at = self.clock()
            self.enter()
            return
        self.start(now)

    def finish_run(self):
        self.live = False
        if self.mission.lost():
            self.runs.append(('失败', self.rounds_seen))
            self.record(f'run{self.runs_done + 1}-lost',
                        f"第 {self.runs_done + 1} 局失败，已打完 {self.rounds_seen} 轮")
            raise RunLost(f"第 {self.runs_done + 1} 局失败（游戏显示「再接再厉」），已打完 {self.rounds_seen} 轮")
        self.runs.append(('打完', self.rounds_seen))
        self.runs_done += 1
        self.give_ups = 0
        self.give_ups_since_result = 0
        self.record(f'run{self.runs_done}-done',
                    f"第 {self.runs_done} 局结算，完成 {self.runs_done}/{self.job.runs or '不限'} 次，共打完 {self.rounds_seen} 轮")

    def on_start(self, now):
        # 到了开始界面说明上一局已经结束，结算界面没看到也一样，不然下一局会跳过 begin
        self.live = False
        if self.done():
            return True
        self.start(now)

    def start(self, now):
        if self.due(now):
            self.mission.start()
            self.acted(now)

    def due(self, now):
        """同一次出现只处理一次，过了 RETRY_SECONDS 画面还没变才再处理一次。"""
        return self.acted_on != self.observer.since or now - self.acted_at >= RETRY_SECONDS

    def acted(self, now):
        self.acted_on, self.acted_at = self.observer.since, now

    def on_esc_menu(self, now):
        if now - self.observer.since >= ESC_MENU_WAIT:
            self.mission.close_menu()

    def on_other(self, now):
        if now - self.observer.since >= POPUP_WAIT and self.due(now):
            self.acted(now)
            if self.nav.dismiss_popup():
                return
        if now - max(self.observer.since, self.renavigated_at) >= STALL_SECONDS:
            # 已经撤离或打满了轮次，结算界面却一直认不出来：这一局其实打完了，先记上再重新导航，不然会一直重开
            if self.live and (self.left or self.rounds_seen >= self.job.rounds):
                self.finish_run()
                if self.done():
                    return True
            self.record(f'run{self.runs_done + 1}-stalled', f"认不出的画面停了 {STALL_SECONDS} 秒，重新导航到关卡")
            self.enter()
            self.renavigated_at = self.clock()


def outcome_text(runs):
    """几局打完、几局放弃、几局失败，一行说完。"""
    done = [rounds for kind, rounds in runs if kind == '打完']
    parts = []
    if done:
        parts.append(f'打完 {len(done)} 局（{done[0]} 轮）' if len(done) == 1 else f'打完 {len(done)} 局（共 {sum(done)} 轮）')
    if gave_up := sum(1 for kind, _ in runs if kind == '放弃'):
        parts.append(f'放弃 {gave_up} 局')
    parts += [f'1 局失败（打完 {rounds} 轮）' for kind, rounds in runs if kind == '失败']
    return '，'.join(parts) or '没有开打'
