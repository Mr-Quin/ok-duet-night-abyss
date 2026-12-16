"""局外和轮次之间的按钮：开局或再次进行、委托手册、密函、密函奖励、撤离，以及这一局输没输。

认界面用和 observe 同一套模板，点哪里用 1600x900 基准的 COORD。点了不算数，界面换掉了才算，
没换就接着点，到时间还没换就抛 MissionStuck。

settings 是「全局任务设定」那一页的设置（委托手册、自动处理密函、密函奖励偏好）。
"""
import re
import time

from src.device.base import Screen
from src.nav import screens as S
from src.nav import text_zh as T
from src.dna_ui.Defs import COORD, DISCRIMINATORS, REF_HEIGHT, REF_WIDTH, REWARD_COUNT_BOX, REWARD_SELECTED_BOX, Ui
from src.run.observe import in_team

LETTER_HANDLE_AUTO_SELECT_FIRST = "自动选择第一个密函"
LETTER_HANDLE_START_DIRECTLY = "直接开始"
LETTER_HANDLE_WAIT_USER = "等待用户选择"
LETTER_HANDLE_MODES = [LETTER_HANDLE_AUTO_SELECT_FIRST, LETTER_HANDLE_START_DIRECTLY, LETTER_HANDLE_WAIT_USER]

LETTER_REWARD_DEFAULT = "默认选择"
LETTER_REWARD_COUNT_ZERO = "持有数为0"
LETTER_REWARD_COUNT_MIN = "持有数最少"
LETTER_REWARD_COUNT_MAX = "持有数最多"
LETTER_REWARD_WAIT_USER = "等待用户选择"
LETTER_REWARD_PREFERENCES = [LETTER_REWARD_DEFAULT, LETTER_REWARD_COUNT_ZERO, LETTER_REWARD_COUNT_MIN,
                             LETTER_REWARD_COUNT_MAX, LETTER_REWARD_WAIT_USER]

NO_MANUAL = "不使用"
ACTION_TIMEOUT = 15
# 要人自己选密函或奖励时，等这么久
USER_WAIT = 300
CHECK_EVERY = 0.2
RESULT_TITLE = (0.03, 0.54, 0.16, 0.67)
TITLE_WAIT = 5

# 设置里的页签只有图标，选中的那个下面才写着名字；「其他」是最后一个
SETTINGS = '设置'
OTHER_TAB = (0.351, 0.028)
OTHER_TAB_NAME = ('其他', (0.3, 0.05, 0.4, 0.1))
RESET_BUTTON = '复位角色'
RESET_ASK = '尝试重置角色位置'


class MissionStuck(Exception):
    pass


def ref(x, y):
    return x / REF_WIDTH, y / REF_HEIGHT


def ref_box(x0, y0, x1, y1):
    return x0 / REF_WIDTH, y0 / REF_HEIGHT, x1 / REF_WIDTH, y1 / REF_HEIGHT


def search_region(label):
    return ref_box(*DISCRIMINATORS[label][0])


class MissionControl:
    def __init__(self, dev, settings, log=None, clock=time.time, timeout=ACTION_TIMEOUT):
        self.dev = dev
        self.settings = settings
        self.log = log or dev.log
        self.clock = clock
        self.timeout = timeout

    # ---- 看 ----

    def shows(self, *labels):
        img = self.dev.frame()
        return any(self.dev.find(img, label, search_region(label)) for label in labels)

    def start_screen(self):
        return self.shows(Ui.START_SCREEN_START, Ui.START_SCREEN_START_2)

    def manual_popup(self):
        return self.shows(Ui.MANUAL_SELECT_NOT_USE)

    def letter_popup(self):
        return self.shows(Ui.LETTER_SELECT_NOT_USE)

    def letter_reward_popup(self):
        return self.shows(Ui.LETTER_REWARD_CONFIRM)

    def result_again(self):
        return self.shows(Ui.RESULT_AGAIN_BTN)

    def retreat_button(self):
        return self.shows(Ui.ACTION_DIALOG_RETREAT)

    def past_start(self):
        """开局之后的下一步：手册弹窗、密函弹窗，或者开着游戏内自动确认时直接进了局。"""
        return self.manual_popup() or self.letter_popup() or self.in_run()

    def in_run(self):
        return in_team(self.dev, self.dev.frame())

    def text_in(self, img, box):
        # 1600x900 下持有数的字只有 16px 高，整帧识别会漏，放大到 1600 宽时的两倍再读
        scale = max(1.0, 2.0 * REF_WIDTH / img.shape[1])
        return self.dev.ocr_region(Screen(img, []), *box, scale=scale)

    def lost(self):
        """结算界面左下角写着「再接再厉」；赢了的那一局写的是「委托完成」。

        结算界面认出来时标题还没淡入，等标题出来再判断；一直没出来就当打完了。
        """
        title = []

        def shown():
            title[:] = [i['t'] for i in self.text_in(self.dev.frame(), RESULT_TITLE)]
            return any(w in t for t in title for w in ('再接再厉', '委托完成'))
        self.until(shown, timeout=TITLE_WAIT)
        return any('再接再厉' in t for t in title)

    # ---- 等 ----

    def until(self, cond, timeout=None, act=None):
        """cond 成立返回 True；每次不成立先做 act 再等一会。"""
        end = self.clock() + (self.timeout if timeout is None else timeout)
        while True:
            if cond():
                return True
            if self.clock() >= end:
                return False
            if act:
                act()
            self.dev.sleep(CHECK_EVERY)

    def must(self, cond, what, timeout=None, act=None):
        if not self.until(cond, timeout, act):
            raise MissionStuck(what)

    def tap(self, x, y):
        self.dev.click(*ref(x, y))

    # ---- 做 ----

    def start(self):
        """开始界面点开始，结算界面点再次进行，等到下一步出来。"""
        end = self.clock() + self.timeout
        clicked = False
        while self.clock() < end:
            if self.start_screen():
                self.tap(*COORD.START_SCREEN_BTN)
            elif self.result_again():
                self.tap(*COORD.RESULT_AGAIN)
            elif self.past_start():
                return
            else:
                self.dev.sleep(CHECK_EVERY)
                continue
            clicked = True
            if self.until(self.past_start, timeout=2):
                return
        raise MissionStuck('已点「开始」，但下一步没有出现' if clicked else '没看到「开始」或「再次进行」')

    def drop_rate(self, between_rounds=False, round_now=0):
        """委托手册：按设置点一格，再点确认直到弹窗关掉。

        开局前的弹窗是「取消 / 开始挑战」两个按钮，轮次之间的只有居中的「确认选择」，判据长得一样，
        所以要调用方说是哪一种。round_now 是已经打完的轮次，按「委托手册指定轮次」挑下一轮用不用。
        """
        self.dev.sleep(0.5)
        item = self.manual_item(between_rounds, round_now)
        if item:
            self.tap(*COORD.MANUAL_ITEM[item])
            self.log(f"使用委托手册「{item}」")
            self.dev.sleep(0.25)
        confirm = COORD.MANUAL_CONFIRM_NEXT if between_rounds else COORD.MANUAL_CONFIRM
        self.must(lambda: not self.manual_popup(), '委托手册弹窗没有关闭', act=lambda: self.tap(*confirm))

    def manual_item(self, between_rounds, round_now):
        item = self.settings.get("委托手册", NO_MANUAL)
        if item == NO_MANUAL or item not in COORD.MANUAL_ITEM:
            return None
        rounds = [int(n) for n in re.findall(r'\d+', str(self.settings.get("委托手册指定轮次", "")))]
        if rounds:
            upcoming = round_now + 1 if between_rounds else 1
            if between_rounds and round_now == 0 or upcoming not in rounds:
                return None
        return item

    def letter_mode(self):
        mode = self.settings.get("自动处理密函", LETTER_HANDLE_AUTO_SELECT_FIRST)
        return mode if mode in LETTER_HANDLE_MODES else LETTER_HANDLE_AUTO_SELECT_FIRST

    def letter(self, between_rounds=False):
        """密函：按设置选第一个可用的、直接开始，或者等人选。

        第一格是「不使用」，第一个可用的密函在第二格。确认按钮的模板在实拍帧上过不了阈值，直接点坐标，
        开局前和轮次之间位置不同。
        """
        mode = self.letter_mode()
        if mode == LETTER_HANDLE_WAIT_USER:
            self.log("请手动选择密函")
            self.must(lambda: not self.letter_popup(), '等待手动选择密函超时', timeout=USER_WAIT)
            return
        if not self.letter_popup():
            return
        if mode == LETTER_HANDLE_AUTO_SELECT_FIRST:
            self.dev.sleep(0.1)
            x0, y0, x1, y1 = COORD.LETTER_FIRST
            self.tap((x0 + x1) / 2, (y0 + y1) / 2)
            self.dev.sleep(0.3)
        confirm = COORD.LETTER_INGAME_CONFIRM if between_rounds else COORD.LETTER_CONFIRM

        def press():
            self.tap(*confirm)
            self.dev.sleep(1)
        self.must(lambda: not self.letter_popup(), '密函弹窗没有关闭', act=press)

    def letter_reward(self):
        strategy = self.settings.get("密函奖励偏好", LETTER_REWARD_DEFAULT)
        if strategy == LETTER_REWARD_WAIT_USER:
            self.log("请手动选择密函奖励")
            self.must(lambda: not self.letter_reward_popup(), '等待手动选择密函奖励超时', timeout=USER_WAIT)
        else:
            if strategy in (LETTER_REWARD_COUNT_ZERO, LETTER_REWARD_COUNT_MIN, LETTER_REWARD_COUNT_MAX):
                self.pick_reward(strategy)
            self.must(lambda: not self.letter_reward_popup(), '密函奖励弹窗没有关闭',
                      act=lambda: self.tap(*COORD.LETTER_REWARD_CONFIRM))
        self.dev.sleep(0.1)

    def reward_counts(self, tries=3):
        """三个奖励的持有数。卡片刚出来时在做淡入动画，先等一秒。"""
        self.dev.sleep(1)
        for _ in range(tries):
            img = self.dev.frame()
            counts = []
            for box in REWARD_COUNT_BOX:
                found = [m for i in self.text_in(img, ref_box(*box)) if (m := re.search(r'\d+', i['t']))]
                if not found:
                    break
                counts.append(int(found[0].group()))
            if len(counts) == len(REWARD_COUNT_BOX):
                return counts
            self.dev.sleep(1)
        raise MissionStuck('读不出密函奖励的持有数')

    def pick_reward(self, strategy):
        counts = self.reward_counts()
        self.log(f"当前奖励持有数：{counts}")
        if strategy == LETTER_REWARD_COUNT_ZERO:
            index = next((i for i, n in enumerate(counts) if n == 0), None)
            if index is None:
                self.log("没有识别到持有数为 0 的奖励，保持默认选择")
                return
        elif strategy == LETTER_REWARD_COUNT_MIN:
            index = counts.index(min(counts))
        else:
            index = counts.index(max(counts))
        self.log(f"按「{strategy}」选第 {index + 1} 个奖励，持有数：{counts[index]}")
        x0, y0, x1, y1 = REWARD_COUNT_BOX[index]
        # 点持有数那一条；点卡片中间的图案只会弹出物品详情
        self.must(lambda: self.reward_selected(index), f'第 {index + 1} 个奖励没有选中', timeout=10,
                  act=lambda: (self.tap((x0 + x1) / 2, (y0 + y1) / 2), self.dev.sleep(0.3)))

    def reward_selected(self, index):
        img = self.dev.frame()
        return self.dev.find(img, 'reward_selected', ref_box(*REWARD_SELECTED_BOX[index]), threshold=0.9)

    def retreat(self):
        """轮次弹窗点撤离，等弹窗关掉、离开局内。"""
        self.must(self.retreat_button, '没找到「撤离」按钮')
        self.must(lambda: not self.retreat_button(), '点「撤离」没有反应', act=lambda: self.tap(*COORD.ACTION_RETREAT))
        self.dev.sleep(1)
        self.must(lambda: not self.in_run(), '撤离后仍在局内')

    def close_menu(self):
        self.dev.key('esc')

    # ---- 局内菜单 ----

    def menu(self):
        """局内菜单开着时返回它上面的按钮（见 nav 的 dungeon_menu），没开时为 None。"""
        hit = S.detect_dungeon_menu(self.dev.read(), None)
        return hit[1] if hit else None

    def open_menu(self):
        # 刚按过 Esc 时菜单还在淡入，按得太勤会把刚打开的菜单又关掉
        found = {}

        def look():
            found['menu'] = self.menu()
            return found['menu'] is not None

        def press():
            self.dev.key('esc')
            self.until(look, timeout=2)
        self.must(look, '打不开局内菜单', act=press)
        return found['menu']

    def reset_position(self):
        """局内菜单 → 设置 → 其他 → 复位角色 → 确定，回到局内。回不到局内时返回 False。"""
        menu = self.open_menu()
        if menu['settings'] is None:
            raise MissionStuck('局内菜单上认不出「设置」按钮')
        self.dev.click(menu['settings']['x'], menu['settings']['y'])
        self.must(lambda: self.dev.read().first(SETTINGS, (0, 0, 0.15, 0.06), exact=True), '设置界面没有打开')
        name, region = OTHER_TAB_NAME
        self.must(lambda: self.dev.read().first(name, region, exact=True), '无法切到「其他」页签',
                  act=lambda: (self.dev.click(*OTHER_TAB), self.dev.sleep(0.5)))
        button = self.dev.read().first(RESET_BUTTON)
        if button is None:
            raise MissionStuck('「其他」里没有「复位角色」')
        self.must(lambda: self.dev.read().first(RESET_ASK), '点「复位角色」后没有出现确认弹窗',
                  act=lambda: self.dev.click(button['x'], button['y']))
        self.must(lambda: not self.dev.read().first(RESET_ASK), '复位确认没有关闭',
                  act=self.press_confirm)
        return self.until(self.in_run, timeout=10)

    def press_confirm(self):
        hits = self.dev.read().find(T.CONFIRM)
        if hits:
            self.dev.click(hits[-1]['x'], hits[-1]['y'])

    def give_up(self):
        """局内菜单里放弃挑战，再确认结束。之后回到哪个界面由调用方去等。"""
        menu = self.open_menu()
        self.dev.click(menu['give_up']['x'], menu['give_up']['y'])
        confirm = {}

        def asked():
            hit = S.detect_exit_confirm(self.dev.read(), None)
            confirm['item'] = hit[1]['confirm'] if hit else None
            return confirm['item'] is not None
        self.must(asked, '点「放弃挑战」后没有出现确认弹窗')
        self.must(lambda: S.detect_exit_confirm(self.dev.read(), None) is None, '结束确认没有关闭',
                  act=lambda: confirm['item'] and self.dev.click(confirm['item']['x'], confirm['item']['y']))
