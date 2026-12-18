"""按顺序跑流程的每一步，循环、等待和「如果」也在这里。

每一步直接调子任务的 run()，不走 enable()：enable() 只会把它排进队列，等流程跑完才轮到。
流程自己一直是 executor 的 current_task，停止和暂停都跟着流程走。

每一步交回一个 Result（失败时抛 Failed），里面的事实和结果写进上下文，循环的结束条件和「如果」读它。
子任务的 run() 或 call_preset() 返回 Result；什么都不返回就算跑了，没有别的事实。
"""
import datetime
import time
from dataclasses import dataclass


from src.evidence import checkpoint
from src.routine.checks import CHECKS, probes_for
from src.routine.steps import BREAK, END, NEXT_ROUND, Check, If, Loop, PresetStep, Step, Wait, describe
from src.step.result import FAILED, RAN, RESULT, SKIPPED, Failed, Result, fact_text

# 委托密函整点轮换，多等一分钟免得赶在换好之前
ROTATION = 3600
ROTATION_GRACE = 60
# 长时间等待切成小段睡，停止按钮才能及时生效
SLEEP_SLICE = 60


@dataclass
class StepResult:
    index: str
    title: str
    error: str = ''
    outcome: str = RAN
    note: str = ''

    @property
    def ok(self):
        return not self.error

    def line(self, title=None):
        head = f'第 {self.index} 步 {title or self.title}'
        if not self.ok:
            return f'{head}失败：{self.error}' + (f'；{self.note}' if self.note else '')
        if self.outcome == SKIPPED:
            return f'{head}：跳过' + (f'，{self.note}' if self.note else '')
        return f'{head}：{self.note or "完成"}'


def summary(results):
    """每一步一行；循环里跑了好几次的步骤只留最后一次。"""
    last, times = {}, {}
    for r in results:
        last[r.index] = r
        times[r.index] = times.get(r.index, 0) + 1
    return [r.line(f'{r.title}（第 {times[i]} 次）' if times[i] > 1 else None) for i, r in last.items()]


class StepFailed(Exception):
    def __init__(self, results):
        self.results = results
        failed = next(r for r in reversed(results) if not r.ok)
        super().__init__(failed.line())


class _Break(Exception):
    pass


class _NextRound(Exception):
    pass


class _End(Exception):
    pass


def run_steps(routine, steps, tasks, keep_going=False, game=None, clock=time.time, stops=(), presets=None):
    """tasks 是 {类名: 任务}，presets 是 {预设名: PresetSpec}，game 管回大世界和看委托密函（见 game.py）。

    返回每一步的结果；有一步失败就抛 StepFailed，keep_going 时跑完再抛。stops 是表示叫停或提前结束的异常，
    碰到时整个流程停下，不算哪一步失败。
    """
    run = _Run(routine, tasks, keep_going, game, clock, stops, presets or {})
    try:
        run.block(steps, '', None)
    except _End:
        pass
    if not all(r.ok for r in run.results):
        raise StepFailed(run.results)
    return run.results


class _Run:
    def __init__(self, routine, tasks, keep_going, game, clock, stops, presets):
        self.routine, self.tasks, self.keep_going, self.game, self.clock = routine, tasks, keep_going, game, clock
        self.presets = presets
        self.stops = tuple(stops)
        self.facts = {}
        self.results = []

    def block(self, steps, prefix, deadline):
        for n, step in enumerate(steps, 1):
            label = f'{prefix}{n}'
            if isinstance(step, (Step, PresetStep)):
                self.task(step, label)
            elif isinstance(step, Check):
                self.attempt(label, describe(step), lambda: self.check([CHECKS[step.what]], step.args))
            elif isinstance(step, Wait):
                self.attempt(label, '等待', lambda: self.wait(step, deadline))
            elif isinstance(step, Loop):
                self.loop(step, label, deadline)
            elif isinstance(step, If):
                self.decide(step, label, deadline)

    def task(self, step, label):
        if isinstance(step, PresetStep):
            return self.preset(step, label)
        child = self.tasks[step.task]
        saved_config, saved_info = child.config, child.info
        # 临时设置只放在这份副本里：ok-script 的 Config 一赋值就写盘
        child.config = dict(saved_config)
        child.config.update(step.overrides)
        child.info = self.routine.info
        child.evidence = getattr(self.routine, 'evidence', None)
        title = child.name
        about = getattr(child, 'summary', None)
        if about is not None:
            title = f'{title}（{about(child.config)}）'
        try:
            self.attempt(label, child.name, child.run, starting=title)
        finally:
            child.config, child.info = saved_config, saved_info
            child.evidence = None

    def preset(self, step, label):
        preset = self.presets[step.preset]
        child = self.tasks[preset.host]
        title = preset.name
        about = getattr(child, 'summary', None)
        if about is not None:
            title = f'{title}（{about({**child.config, **preset.settings, **step.overrides})}）'

        def run():
            return child.call_preset(preset.name, dict(step.overrides),
                                     checkpoint=lambda slug, text: checkpoint(self.routine, slug, text),
                                     info=self.routine.info)
        self.attempt(label, preset.name, run, starting=title)

    def attempt(self, label, title, fn, starting=None):
        result = StepResult(label, title)
        checkpoint(self.routine, f'step{label}-start', f'第 {label} 步开始：{starting or title}')
        try:
            got = fn()
        except self.stops:
            raise
        except Failed as e:
            got = Result(FAILED, e.facts, e.note)
            result.error = str(e)
        except Exception as e:
            got = Result(FAILED)
            result.error = str(e) or type(e).__name__
        if not isinstance(got, Result):
            got = Result()
        result.outcome, result.note = got.outcome, got.note
        self.facts.update(got.facts)
        self.facts[RESULT] = result.outcome
        self.results.append(result)
        checkpoint(self.routine, f'step{label}-' + ('done' if result.ok else 'failed'), result.line())
        if not result.ok and not self.keep_going:
            raise StepFailed(self.results)

    def check(self, probes, args):
        seen, notes = {}, []
        for probe in probes:
            got = probe.read(self.game, **{k: v for k, v in args.items() if k in probe.params})
            seen.update(got)
            note = '，'.join(fact_text(name, got[name]) for name in probe.facts)
            self.routine.log_info(f'{probe.name}：{note}')
            notes.append(note)
        self.facts.update(seen)
        return Result(facts=seen, note='；'.join(notes))

    def wait(self, step, deadline):
        limit = deadline or float('inf')
        if not step.until:
            self.sleep_until(min(self.clock() + step.minutes * 60, limit))
            return Result()
        end = min(self.clock() + step.most * 60, limit)
        probes = probes_for(name for name, _ in step.until)
        while True:
            seen = self.check(probes, step.args)
            if self.met(step.until):
                return seen
            now = self.clock()
            later = now + step.every * 60 if step.every else now - now % ROTATION + ROTATION + ROTATION_GRACE
            if later > end:
                self.routine.log_info('等到了上限，条件还没满足')
                return Result(SKIPPED, seen.facts, seen.note)
            self.routine.log_info(f'条件还没满足，{clock_text(later)} 再检查')
            self.sleep_until(later)

    def sleep_until(self, when):
        if when <= self.clock():
            return
        self.game.world()
        while (left := when - self.clock()) > 0:
            self.routine.sleep(min(SLEEP_SLICE, left))

    def loop(self, step, label, deadline):
        start = self.clock()
        ends = [t for t in (deadline, step.hours and start + step.hours * 3600, end_time(start, step.until_time)) if t]
        end = min(ends) if ends else None
        rounds = 0
        while True:
            if step.times and rounds >= step.times:
                why = f'已循环 {step.times} 次'
            elif end is not None and self.clock() >= end:
                why = '到了结束时间'
            elif step.until and self.met(step.until):
                why = '结束条件已满足'
            else:
                rounds += 1
                checkpoint(self.routine, f'step{label}-round{rounds}', f'第 {label} 步循环第 {rounds} 次')
                try:
                    self.block(step.steps, f'{label}.', end)
                except _NextRound:
                    pass
                except _Break:
                    why = '「如果」结束了循环'
                    break
                continue
            break
        checkpoint(self.routine, f'step{label}-end', f'第 {label} 步循环结束：{why}，共 {rounds} 次')

    def decide(self, step, label, deadline):
        if not self.met(step.when):
            if step.steps:
                checkpoint(self.routine, f'step{label}-if', f'第 {label} 步：条件不满足，跳过里面的步骤')
            return
        if step.steps:
            checkpoint(self.routine, f'step{label}-if', f'第 {label} 步：条件满足，跑里面的步骤')
            self.block(step.steps, f'{label}.', deadline)
            return
        checkpoint(self.routine, f'step{label}-if', f'第 {label} 步：条件满足，执行 {step.then}')
        raise {BREAK: _Break, NEXT_ROUND: _NextRound, END: _End}[step.then]()

    def met(self, cond):
        return any(self.facts.get(name) == value for name, value in cond)


def clock_text(when):
    return datetime.datetime.fromtimestamp(when).strftime('%H:%M')


def end_time(start, hhmm):
    """start 之后第一个 HH:MM；今天已经过了就是明天。"""
    if not hhmm:
        return None
    hour, minute = map(int, hhmm.split(':'))
    begin = datetime.datetime.fromtimestamp(start)
    at = begin.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if at <= begin:
        at += datetime.timedelta(days=1)
    return at.timestamp()
