"""预设：一件事拆成几个块，每个块跑完报一个结果，结果决定下一个块。

预设是数据：
    {"name": ..., "start": 第一个块,
     "blocks": {块名: {"do": 块的种类, "with": {参数: 值}, "on": {结果: 下一个块}}}}
参数的值写成 "$设置名" 时从任务设置里取。下一个块写 完成、跳过 或 失败 时整件事就此结束；
失败的原因由报出结果的块记在 run.why 里。
"""
import json
import os

DONE, SKIPPED, FAILED = '完成', '跳过', '失败'
ENDS = (DONE, SKIPPED, FAILED)
# 同一件事里块之间跳转太多次，多半是两个块在互相推来推去
MAX_STEPS = 1000


class PresetError(Exception):
    """预设本身写错了。"""


class PresetFailed(Exception):
    pass


class Preset:
    def __init__(self, raw, kinds):
        """kinds：块的种类名 -> 函数 (run, **参数) -> 结果。"""
        self.name = raw.get('name', '')
        self.start = raw.get('start')
        self.blocks = raw.get('blocks') or {}
        self.kinds = kinds
        self.check()

    def check(self):
        if self.start not in self.blocks:
            raise PresetError(f"预设 {self.name} 的开始块 {self.start} 不存在")
        for name, block in self.blocks.items():
            if name in ENDS:
                raise PresetError(f"预设 {self.name} 的块不能叫 {name}")
            if block.get('do') not in self.kinds:
                raise PresetError(f"预设 {self.name} 的块 {name} 的种类 {block.get('do')} 不存在")
            for outcome, nxt in (block.get('on') or {}).items():
                if nxt not in self.blocks and nxt not in ENDS:
                    raise PresetError(f"预设 {self.name} 的块 {name} 在 {outcome} 后去的 {nxt} 不存在")

    def args(self, block, settings):
        return {k: settings.get(v[1:]) if isinstance(v, str) and v.startswith('$') else v
                for k, v in (block.get('with') or {}).items()}

    def run(self, run, settings):
        """从开始块一直跑到 完成 或 跳过，返回是哪一个；到了 失败 就抛 PresetFailed。"""
        name = self.start
        for _ in range(MAX_STEPS):
            block = self.blocks[name]
            outcome = self.kinds[block['do']](run, **self.args(block, settings))
            nxt = (block.get('on') or {}).get(outcome)
            if nxt is None:
                raise PresetError(f"预设 {self.name} 的块 {name} 报了 {outcome}，没写接下来去哪")
            if nxt == FAILED:
                raise PresetFailed(getattr(run, 'why', '') or f"{name}：{outcome}")
            if nxt in ENDS:
                return nxt
            name = nxt
        raise PresetError(f"预设 {self.name} 跳了 {MAX_STEPS} 次还没结束")


HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'presets')


def load(file, kinds):
    with open(os.path.join(HERE, file), encoding='utf-8') as f:
        return Preset(json.load(f), kinds)
