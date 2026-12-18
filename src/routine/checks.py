"""流程能去游戏里看一眼的东西。加一种检查就在 CHECKS 里加一项：流程的检查、等待、条件和编辑框都从这里认。

read 拿到 game（见 game.py）和这一步给的设置，返回 {事实名: 值}。这里不引用游戏那一层，解析流程和编辑框不用装它。
"""
from dataclasses import dataclass, field

from src.step.params import Param, Signature
from src.step.result import ENDLESS, LETTERS_LEFT, MENU_DOTS

ANY = '任意'
# 和夜航手册预设的「密函」「密函委托」是同一组可选项，测试里对着
LETTER_COLUMNS = ('角色', '武器', '魔之楔', ANY)
LETTER_MODES = (ANY, '扼守', '探险')


@dataclass(frozen=True)
class Probe:
    name: str
    facts: tuple
    about: str
    read: object
    # 整点轮换后才会变，等待可以只在轮换后看
    rotates: bool = False
    params: Signature = field(default_factory=lambda: Signature([]))


CHECKS = {p.name: p for p in (
    Probe('委托密函', (ENDLESS, LETTERS_LEFT),
          '打开委托密函页签看一眼，记下这一栏（或任一栏）还有没有密函、有没有要找的无尽委托；不进委托',
          lambda game, **args: game.letters(**args), rotates=True,
          params=Signature([
              Param('密函', ANY, '看哪一栏；「任意」看所有还有密函的栏', options=LETTER_COLUMNS),
              Param('密函委托', ANY, '找哪种无尽委托；「任意」是哪种都行', options=LETTER_MODES),
          ])),
    Probe('主菜单红点', (MENU_DOTS,),
          '打开主菜单，看历练、协会、吟游诗集、声名的图标上有没有红点；不领。有的红点领完也不会消失',
          lambda game, **args: game.menu_dots()),
)}

# 等待按条件里的事实找该看哪个检查，按设置名找设置给哪个检查，所以两样都只能属于一个检查
WRITER, OWNER = {}, {}
for _probe in CHECKS.values():
    for _name in _probe.facts:
        assert _name not in WRITER, _name
        WRITER[_name] = _probe
    for _name in _probe.params.params:
        assert _name not in OWNER, _name
        OWNER[_name] = _probe


def probes_for(names):
    """要知道 names 这些事实得看哪些检查，按 CHECKS 的顺序。"""
    wanted = {WRITER[n].name for n in names if n in WRITER}
    return [p for p in CHECKS.values() if p.name in wanted]
