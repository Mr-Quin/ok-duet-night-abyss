"""预设：一件事拆成几个块，每个块跑完报一个结果，结果决定下一个块。

预设是数据：
    {"name": ..., "kind": 块和参数从哪一类来, "start": 第一个块, "settings": {设置名: 值},
     "blocks": {块名: {"do": 块的种类, "with": {参数: 值}, "on": {结果: 下一个块}}}}
settings 是这个预设定死的设置，盖在任务自己的设置上，名字和值都要是这一类声明过的参数。写了 "base": 另一个文件 时，没写的都用那个文件的，
settings 叠在它的上面。参数的值写成 "$设置名" 时从设置里取。下一个块写 完成、跳过 或 失败 时整件事就此结束；
失败的原因由报出结果的块记在 run.why 里。

块拿到的 run 由跑预设的任务给，要有 why、facts（块看到的事实）和 note(failed)（这一趟的经过）。
"""
import json
import os

from src.step.params import ParamError
from src.step.result import FAILED, RAN, SKIPPED, Failed, Result

# 预设数据里写的是 完成，交给流程时就是这一步 跑了
DONE = '完成'
ENDS = (DONE, SKIPPED, FAILED)
# 同一件事里块之间跳转太多次，多半是两个块在互相推来推去
MAX_STEPS = 1000


class PresetError(Exception):
    """预设本身写错了。"""


class Preset:
    def __init__(self, raw, kinds, signature=None, kind='', host='', start=None, facts=None):
        """kinds：块的种类名 -> 函数 (run, **参数) -> 结果。signature：这一类收的参数，给了就按它检查。
        start(engine, settings) 造这一类的 run；facts(settings) 说这些设置跑完会写哪些事实。"""
        self.name = raw.get('name', '')
        self.kind, self.host = kind, host
        self.signature = signature
        self.settings = dict(raw.get('settings') or {})
        self.first = raw.get('start')
        self.start, self.facts = start, facts
        self.blocks = raw.get('blocks') or {}
        self.kinds = kinds
        self.check()

    def check(self):
        if self.first not in self.blocks:
            raise PresetError(f"预设 {self.name} 的开始块 {self.first} 不存在")
        for name, block in self.blocks.items():
            if name in ENDS:
                raise PresetError(f"预设 {self.name} 的块名不能用 {name}")
            if block.get('do') not in self.kinds:
                raise PresetError(f"预设 {self.name} 的块 {name} 的种类 {block.get('do')} 不存在")
            for outcome, nxt in (block.get('on') or {}).items():
                if nxt not in self.blocks and nxt not in ENDS:
                    raise PresetError(f"预设 {self.name} 的块 {name} 在结果 {outcome} 后指向的 {nxt} 不存在")
        if self.signature is not None:
            self.check_params()

    def check_params(self):
        try:
            self.signature.check(self.settings)
        except ParamError as e:
            raise PresetError(f"预设 {self.name} 的设置「{e.key}」：{e}")
        for name, block in self.blocks.items():
            for arg, value in (block.get('with') or {}).items():
                if isinstance(value, str) and value.startswith('$') and value[1:] not in self.signature:
                    raise PresetError(f"预设 {self.name} 的块 {name} 的参数 {arg} 引用的设置「{value[1:]}」不存在")

    def args(self, block, settings):
        return {k: settings.get(v[1:]) if isinstance(v, str) and v.startswith('$') else v
                for k, v in (block.get('with') or {}).items()}

    def call(self, args, engine, base=None):
        """像调函数一样跑：设置是 base 叠上预设定死的，再叠上 args。返回这一步的结果，失败抛 Failed。"""
        base = base or {}
        checked = {}
        for key, value in args.items():
            if self.signature is not None and key in self.signature:
                try:
                    checked[key] = self.signature.check_value(key, value)
                except ParamError as e:
                    raise PresetError(f"预设 {self.name} 的参数「{key}」：{e}")
            elif key in base:
                checked[key] = value
            else:
                raise PresetError(f"预设 {self.name} 没有参数「{key}」")
        settings = {**base, **self.settings, **checked}
        engine.prepare()
        return self.run(self.start(engine, settings), settings)

    def facts_for(self, overrides, base=None):
        """这个预设套上 overrides 跑完会写哪些事实；base 和 call 的一样，是跑它的任务存下的设置。"""
        return tuple(self.facts({**(base or {}), **self.settings, **overrides})) if self.facts else ()

    def run(self, run, settings):
        """从开始块一直跑到 完成 或 跳过，交回这一步的结果；到了 失败 就抛 Failed。"""
        end = self._walk(run, settings)
        return Result(SKIPPED if end == SKIPPED else RAN, dict(run.facts), run.note())

    def _walk(self, run, settings):
        name = self.first
        for _ in range(MAX_STEPS):
            block = self.blocks[name]
            outcome = self.kinds[block['do']](run, **self.args(block, settings))
            nxt = (block.get('on') or {}).get(outcome)
            if nxt is None:
                raise PresetError(f"预设 {self.name} 的块 {name} 返回 {outcome}，但没有配置接下来去哪")
            if nxt == FAILED:
                raise Failed(run.why or f"{name}：{outcome}", run.facts, run.note(failed=True))
            if nxt in ENDS:
                return nxt
            name = nxt
        raise PresetError(f"预设 {self.name} 跳转超过 {MAX_STEPS} 次还没结束")


HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'presets')


def _open(file):
    with open(os.path.join(HERE, file), encoding='utf-8') as f:
        return json.load(f)


def read(file, opener=_open):
    raw = dict(opener(file))
    base = raw.pop('base', None)
    if base is None:
        return raw
    under = read(base, opener)
    return {**under, **raw, 'settings': {**under.get('settings', {}), **raw.get('settings', {})}}
