"""流程能去游戏里看一眼的东西。加一种检查就在 CHECKS 里加一项：流程的检查、等待、条件和编辑框都从这里认。

read 拿到 game（见 game.py），返回 {事实名: 值}。这里不引用游戏那一层，解析流程和编辑框不用装它。
"""
from dataclasses import dataclass

from src.step.result import ENDLESS, LETTERS_LEFT, MENU_DOTS


@dataclass(frozen=True)
class Probe:
    name: str
    facts: tuple
    about: str
    read: object
    # 整点轮换后才会变，等待可以只在轮换后看
    rotates: bool = False


CHECKS = {p.name: p for p in (
    Probe('委托密函', (ENDLESS, LETTERS_LEFT),
          '打开委托密函页签看一眼，记下还有密函的栏里有没有无尽委托；不进委托',
          lambda game: game.letters(), rotates=True),
    Probe('主菜单红点', (MENU_DOTS,),
          '打开主菜单，看历练、协会、吟游诗集、声名的图标上有没有红点；不领。有的红点领完也不会消失',
          lambda game: game.menu_dots()),
)}

# 等待按条件里的事实找该看哪个检查，所以一项事实只能由一个检查读到
WRITER = {}
for _probe in CHECKS.values():
    for _name in _probe.facts:
        assert _name not in WRITER, _name
        WRITER[_name] = _probe


def probes_for(names):
    """要知道 names 这些事实得看哪些检查，按 CHECKS 的顺序。"""
    wanted = {WRITER[n].name for n in names if n in WRITER}
    return [p for p in CHECKS.values() if p.name in wanted]
