"""流程的步骤：按顺序跑哪些任务、检查、等待和循环，每一步临时改哪些设置。

存成 {'version': 2, 'steps': [...]}，每一项是下面一种：
  {'task': 任务类名, 'overrides': {设置名: 值}}
  {'preset': 预设名, 'overrides': {设置名: 值}}    用跑这个预设的任务跑预设，设置按那个任务的检查
  {'check': 检查名, 'with': {设置名: 值}}          去游戏里看一眼，记下看到的事实；有哪些检查、收哪些设置见 checks.py
  {'wait': {'minutes': 分钟}}                   回大世界等一段时间
  {'wait': {'until': 条件, 'every': 分钟, 'most': 分钟, 'with': {设置名: 值}}}
                                                每隔 every 分钟（0 为每次整点轮换后）去看条件用到的检查，
                                                条件满足就往下走，最多等 most 分钟；with 交给那些检查
  {'loop': {'times': 次, 'hours': 小时, 'until_time': 'HH:MM', 'until': 条件}, 'steps': [...]}
                                                重复里面的步骤，任一个结束条件满足就停
  {'if': 条件, 'then': '结束循环' | '下一轮' | '结束流程'}
  {'if': 条件, 'steps': [...]}                    条件成立才跑里面的步骤，不成立就跳过

条件是 [[名字, 值], ...]，任一项成立就算成立。名字和值见 src.step.result.FACTS，由步骤跑完时交回的结果写进流程的上下文。
版本 1 只有 task 一种，照样能读。
任务按类名认，不按序号认：onetime_tasks 的顺序一变，序号就指到别的任务上了。
"""
import re
from dataclasses import dataclass, field

from src.routine.checks import CHECKS, OWNER, WRITER, probes_for
from src.step.params import ParamError, Signature
from src.step.result import FACTS, RESULT, fact_text

VERSION = 2
ALLOWED = ('AutoDailyClaimTask',)
# 存下来的这些 task 步骤读出来就是对应的预设
MIGRATED = {'AutoNightbookTask': '自动夜航手册'}
# 这两项设置挪进了流程：没有委托或密函时预设总是跳过，要等轮换就在前面加一步等待。存下来的旧值读的时候扔掉
RETIRED = {'没有密函就跳过', '等委托最多几小时'}
BREAK, NEXT_ROUND, END = '结束循环', '下一轮', '结束流程'
ACTIONS = (BREAK, NEXT_ROUND, END)
MAX_LOOP_DEPTH = 2


class StepError(ValueError):
    pass


@dataclass(frozen=True)
class TaskSpec:
    name: str
    title: str
    defaults: dict
    types: dict = field(default_factory=dict)


def spec_of(task):
    return TaskSpec(type(task).__name__, task.name, dict(task.default_config), dict(task.config_type or {}))


@dataclass(frozen=True)
class Step:
    task: str
    overrides: dict = field(default_factory=dict)


@dataclass(frozen=True)
class PresetSpec:
    name: str
    host: str
    settings: dict = field(default_factory=dict)
    # settings -> 这些设置跑完会写的事实名
    facts: object = None


@dataclass(frozen=True)
class PresetStep:
    preset: str
    overrides: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Check:
    what: str = '委托密函'
    args: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Wait:
    minutes: int = 0
    until: tuple = ()
    every: int = 0
    most: int = 0
    args: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Loop:
    steps: tuple
    times: int = 0
    hours: int = 0
    until_time: str = ''
    until: tuple = ()


@dataclass(frozen=True)
class If:
    when: tuple
    then: str = ''
    steps: tuple = ()


def dump_steps(steps):
    return {'version': VERSION, 'steps': [_dump(s) for s in steps]}


def _dump(s):
    if isinstance(s, Step):
        return {'task': s.task, 'overrides': dict(s.overrides)}
    if isinstance(s, PresetStep):
        return {'preset': s.preset, 'overrides': dict(s.overrides)}
    if isinstance(s, Check):
        return {'check': s.what, 'with': dict(s.args)} if s.args else {'check': s.what}
    if isinstance(s, Wait):
        if not s.until:
            return {'wait': {'minutes': s.minutes}}
        wait = {'until': _dump_cond(s.until), 'every': s.every, 'most': s.most}
        if s.args:
            wait['with'] = dict(s.args)
        return {'wait': wait}
    if isinstance(s, Loop):
        ends = {'times': s.times, 'hours': s.hours, 'until_time': s.until_time, 'until': _dump_cond(s.until)}
        return {'loop': {k: v for k, v in ends.items() if v}, 'steps': [_dump(c) for c in s.steps]}
    if s.steps or not s.then:
        return {'if': _dump_cond(s.when), 'steps': [_dump(c) for c in s.steps]}
    return {'if': _dump_cond(s.when), 'then': s.then}


def _dump_cond(cond):
    return [[name, value] for name, value in cond]


def describe(s):
    """检查、等待、循环、「如果」的一行说明，编辑框的列表里用。"""
    if isinstance(s, Check):
        return f'检查{s.what}' + (f'（{_args_text(s.args)}）' if s.args else '')
    if isinstance(s, Wait):
        if not s.until:
            return f'等待 {s.minutes} 分钟'
        every = f'每 {s.every} 分钟' if s.every else '每次轮换后'
        args = f'{_args_text(s.args)}；' if s.args else ''
        return f'等到{_cond_text(s.until)}（{args}{every}检查，最多等 {s.most} 分钟）'
    if isinstance(s, Loop):
        ends = [f'最多 {s.times} 次' if s.times else '', f'最多 {s.hours} 小时' if s.hours else '',
                f'到 {s.until_time}' if s.until_time else '', _cond_text(s.until)]
        ends = [e for e in ends if e]
        return f'循环（{"，或".join(ends)}）' if ends else '循环（没有结束条件）'
    return f'如果{_cond_text(s.when)}，则{s.then or "："}'


def _args_text(args):
    return '，'.join(f'{k}：{v}' for k, v in args.items())


def _cond_text(cond):
    return '或'.join(fact_text(name, value) for name, value in cond)


def parse_steps(raw, specs, presets=None):
    """检查并解析存下来的步骤，specs 是 {类名: TaskSpec}，presets 是 {预设名: PresetSpec}。同一个任务可以出现好几次。"""
    if not isinstance(raw, dict):
        raise StepError('流程格式不对：应为字典')
    if raw.get('version') not in (1, VERSION):
        raise StepError(f'流程版本 {raw.get("version")!r} 不认识，只支持 1 和 {VERSION}')
    items = raw.get('steps')
    if not isinstance(items, list):
        raise StepError('流程格式不对：steps 应为列表')
    known = _Known(specs, presets or {})
    steps = _parse_list(items, known, '', 0)
    _check_sources(steps, known.presets)
    return steps


@dataclass(frozen=True)
class _Known:
    specs: dict
    presets: dict


def _parse_list(items, known, prefix, depth):
    return [_parse_item(f'{prefix}{i}', item, known, depth) for i, item in enumerate(items, 1)]


def _parse_item(label, item, known, depth):
    where = f'第 {label} 步'
    if not isinstance(item, dict):
        raise StepError(f'{where}格式不对：应为字典，且要有 task、preset、check、wait、loop 或 if')
    if 'task' in item:
        return _parse_step(where, item, known)
    if 'preset' in item:
        return _parse_preset(where, item, known)
    if 'check' in item:
        what = item['check']
        if what not in CHECKS:
            raise StepError(f'{where}：检查 {what!r} 认不出，只能检查{"、".join(CHECKS)}')
        return Check(what, _check_args(where, item.get('with'), [CHECKS[what]]))
    if 'wait' in item:
        return _parse_wait(where, item['wait'])
    if 'loop' in item:
        return _parse_loop(label, where, item, known, depth)
    if 'if' in item:
        return _parse_if(label, where, item, known, depth)
    raise StepError(f'{where}：认不出这一步；要有 task、preset、check、wait、loop 或 if')


def _parse_if(label, where, item, known, depth):
    when = _parse_cond(where, item['if'])
    if 'steps' in item:
        if 'then' in item:
            raise StepError(f'{where}：「如果」要么跑里面的步骤，要么{"、".join(ACTIONS)}，只能选一个')
        items = item['steps']
        if not isinstance(items, list) or not items:
            raise StepError(f'{where}：「如果」里没有步骤')
        return If(when, steps=tuple(_parse_list(items, known, f'{label}.', depth)))
    then = item.get('then')
    if then not in ACTIONS:
        raise StepError(f'{where}：「如果」之后做什么 {then!r} 认不出，只能是{"、".join(ACTIONS)}，或者给里面的步骤')
    if then != END and depth == 0:
        raise StepError(f'{where}：「{then}」只能放在循环里')
    return If(when, then)


def _parse_step(where, item, known):
    specs = known.specs
    name = item['task']
    if not isinstance(name, str):
        raise StepError(f'{where}格式不对：要有 task')
    spec = specs.get(name)
    if spec is None:
        raise StepError(f'{where}：找不到任务 {name}')
    if name in MIGRATED:
        if MIGRATED[name] not in known.presets:
            raise StepError(f'{where}：{spec.title} 现在是预设 {MIGRATED[name]}，但找不到这个预设')
        return PresetStep(MIGRATED[name], _overrides(where, item, spec, RETIRED))
    if name not in ALLOWED:
        raise StepError(f'{where}：{spec.title} 还不支持放进流程')
    return Step(name, _overrides(where, item, spec))


def _parse_preset(where, item, known):
    name = item['preset']
    preset = known.presets.get(name) if isinstance(name, str) else None
    if preset is None:
        raise StepError(f'{where}：找不到预设 {name!r}')
    spec = known.specs.get(preset.host)
    if spec is None:
        raise StepError(f'{where}：预设 {name} 由任务 {preset.host} 跑，但找不到这个任务')
    return PresetStep(name, _overrides(where, item, spec, RETIRED))


def _overrides(where, item, spec, retired=()):
    overrides = item.get('overrides')
    if overrides is None:
        overrides = {}
    if not isinstance(overrides, dict):
        raise StepError(f'{where} {spec.title}：overrides 应为字典')
    if overrides.get('等委托最多几小时') and '等委托最多几小时' in retired:
        raise StepError(f'{where} {spec.title}：「等委托最多几小时」挪进了流程；去掉这项设置，'
                        f'在这一步前面加一步「等到有无尽委托」')
    return {key: _check_value(where, spec, key, value) for key, value in overrides.items() if key not in retired}


def _parse_wait(where, raw):
    if not isinstance(raw, dict):
        raise StepError(f'{where}：等待的设置应为字典')
    minutes = _count(where, raw, 'minutes', '等几分钟')
    until = raw.get('until')
    if bool(minutes) == bool(until):
        raise StepError(f'{where}：等待要么给等多久（分钟），要么给等到什么条件，只能选一个')
    if minutes:
        return Wait(minutes=minutes)
    cond = _parse_cond(where, until)
    others = [name for name, _ in cond if name not in WRITER]
    if others:
        raise StepError(f'{where}：等待条件只能用检查读得到的（{"、".join(WRITER)}），'
                        f'不能用{"、".join(others)}')
    most = _count(where, raw, 'most', '最多等多少分钟')
    if not most:
        raise StepError(f'{where}：等条件时要给最多等几分钟')
    every = _count(where, raw, 'every', '隔几分钟看一次')
    probes = probes_for(name for name, _ in cond)
    still = [p.name for p in probes if not p.rotates]
    if not every and still:
        raise StepError(f'{where}：{"、".join(still)}不会整点轮换，要给隔几分钟看一次')
    return Wait(until=cond, every=every, most=most, args=_check_args(where, raw.get('with'), probes))


def _check_args(where, raw, probes):
    """检查的设置，每一项要属于 probes 里的一个检查。"""
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise StepError(f'{where}：检查的设置应为字典')
    args = {}
    for key, value in raw.items():
        owner = OWNER.get(key)
        if owner not in probes:
            names = '、'.join(p.name for p in probes)
            raise StepError(f'{where}：检查{names}没有设置「{key}」')
        try:
            args[key] = owner.params.check_value(key, value)
        except ParamError as e:
            raise StepError(f'{where}：检查{owner.name}的「{key}」：{e}')
    return args


def _parse_loop(label, where, item, known, depth):
    raw = item['loop']
    if not isinstance(raw, dict):
        raise StepError(f'{where}：循环的设置应为字典')
    if depth >= MAX_LOOP_DEPTH:
        raise StepError(f'{where}：循环最多嵌套两层')
    until_time = raw.get('until_time') or ''
    if until_time and not (isinstance(until_time, str) and re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', until_time)):
        raise StepError(f'{where}：结束时间 {until_time!r} 应该是 HH:MM，比如 06:00')
    times, hours = _count(where, raw, 'times', '次数'), _count(where, raw, 'hours', '小时')
    if not (times or hours or until_time):
        raise StepError(f'{where}：循环要给次数、小时或结束时间，免得一直跑下去')
    until = _parse_cond(where, raw['until']) if raw.get('until') else ()
    items = item.get('steps')
    if not isinstance(items, list) or not items:
        raise StepError(f'{where}：循环里没有步骤')
    steps = tuple(_parse_list(items, known, f'{label}.', depth + 1))
    return Loop(steps, times=times, hours=hours, until_time=until_time, until=until)


def _count(where, raw, key, title):
    value = raw.get(key, 0) or 0
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise StepError(f'{where}：{title}应为不小于 0 的整数，现在是 {value!r}')
    return value


def _parse_cond(where, raw):
    if not isinstance(raw, list) or not raw:
        raise StepError(f'{where}：条件应为非空列表')
    cond = []
    for pair in raw:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise StepError(f'{where}：条件 {pair!r} 应为 [条件名, 值]')
        name, value = pair
        if name not in FACTS:
            raise StepError(f'{where}：条件名 {name!r} 认不出，只能是{"、".join(FACTS)}')
        if value not in FACTS[name]:
            raise StepError(f'{where}：条件「{name}」的值 {value!r} 不对，只能是{"、".join(FACTS[name])}')
        cond.append((name, value))
    return tuple(cond)


def walk(steps):
    for s in steps:
        yield s
        if isinstance(s, (Loop, If)):
            yield from walk(s.steps)


def writes(step, presets):
    """这一步跑完会写进上下文的事实名，上一步结果不算。"""
    if isinstance(step, Check):
        return set(CHECKS[step.what].facts)
    if isinstance(step, Wait):
        return {n for p in probes_for(name for name, _ in step.until) for n in p.facts}
    if isinstance(step, PresetStep):
        preset = presets[step.preset]
        return set(preset.facts({**preset.settings, **step.overrides})) if preset.facts else set()
    return set()


def reads(step):
    cond = step.when if isinstance(step, If) else step.until if isinstance(step, (Loop, Wait)) else ()
    return [name for name, _ in cond]


def _check_sources(steps, presets):
    """条件里的事实要有步骤写。只看流程里有没有，不看先后。"""
    written = set().union(*(writes(s, presets) for s in walk(steps)))
    for s in walk(steps):
        if isinstance(s, Wait):
            continue
        for name in reads(s):
            if name == RESULT or name in written:
                continue
            probe = WRITER.get(name)
            if probe is None:
                raise StepError(f'条件「{name}」没有哪一步会读到')
            raise StepError(f'条件「{name}」要先检查{probe.name}才知道；流程里需要先加「检查{probe.name}」，'
                            f'或加会读到它的预设')


def _check_value(where, spec, key, value):
    signature = Signature.from_config(spec.defaults, spec.types)
    if key not in signature:
        raise StepError(f'{where} {spec.title}：没有设置「{key}」')
    try:
        return signature.check_value(key, value)
    except ParamError as e:
        raise StepError(f'{where} {spec.title} 的「{key}」：{e}')
