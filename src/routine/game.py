"""流程里不属于任何任务的游戏操作：回大世界、看一眼委托密函或主菜单。"""
from src.nav import CommissionTab, MainMenu, NavError, World
from src.nav import text_zh as T
from src.nav.edges import letter_entries, letter_heads, letters_left
from src.routine.checks import ANY
from src.run.claims import MENU_TILES, PAGES, tile_has_dot
from src.step.result import ENDLESS, LETTERS_LEFT, MENU_DOTS

# 切到委托密函页签或主菜单后，要过一两秒才画出来
READ_TRIES = 6


def yes(flag):
    return '是' if flag else '否'


def letter_facts(scr, 密函=ANY, 密函委托=ANY):
    """委托密函页上这一栏（「任意」时是所有栏）还有没有密函、还有密函的栏里有没有要找的无尽委托；
    栏位还没画出来时为 None。"""
    heads = letter_heads(scr)
    # 只读到别的栏时，这一栏还没画出来或没认出，不能当作用完了
    if not heads or 密函 != ANY and 密函 not in heads:
        return None
    if 密函 != ANY:
        heads = {c: h for c, h in heads.items() if c == 密函}
    mode = T.ENDLESS if 密函委托 == ANY else f'{密函委托}{T.ENDLESS}'
    open_heads = [h for h in heads.values() if letters_left(scr, h) != 0]
    endless = any(mode in e['t'] for h in open_heads for e in letter_entries(scr, h))
    return {ENDLESS: yes(endless), LETTERS_LEFT: yes(open_heads)}


class Game:
    def __init__(self, make_nav, clear_cursor=lambda: None):
        self.make_nav = make_nav
        # 点击是发给窗口的消息，真鼠标不跟着动；它停在委托卡片上时，游戏不认对页签的点击
        self.clear_cursor = clear_cursor
        self._nav = None

    @property
    def nav(self):
        if self._nav is None:
            self._nav = self.make_nav()
        return self._nav

    def world(self):
        self.clear_cursor()
        self.nav.go(World())

    def letters(self, **args):
        """到委托密函页签读一遍，不进任何委托。args 见 letter_facts。"""
        self.clear_cursor()
        self.nav.go(CommissionTab(T.TABS[2]))
        for _ in range(READ_TRIES):
            facts = letter_facts(self.nav.b.read(), **args)
            if facts is not None:
                return facts
            self.nav.b.sleep(1)
        raise NavError('委托密函页签上读不出栏位')

    def menu_dots(self):
        """到主菜单看领奖的几个图标上有没有红点，不点进去。"""
        self.clear_cursor()
        self.nav.go(MainMenu())
        for _ in range(READ_TRIES):
            scr = self.nav.b.read()
            if any(scr.first(name, MENU_TILES, exact=True) for name in PAGES):
                return {MENU_DOTS: yes(any(tile_has_dot(scr, name) for name in PAGES))}
            self.nav.b.sleep(1)
        raise NavError('主菜单上找不到领奖的图标')
