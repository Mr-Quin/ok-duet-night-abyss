"""一局里现在处在哪个阶段，主要用模板判断，每一拍都能看。

每个阶段是一帧画面上的一个条件，按顺序看，第一个成立的就是。认不出来的（加载、菜单、
别的弹窗）都算 OTHER，交给导航去认。
"""
from src.dna_ui.Defs import DISCRIMINATORS, REF_HEIGHT, REF_WIDTH, SCREEN_BOX, Ui

IN_RUN = 'in_run'
LETTER_REWARD = 'letter_reward'
LETTER = 'letter'
MANUAL = 'manual'
RESULT = 'result'
START = 'start'
ROUND_DIALOG = 'round_dialog'
ESC_MENU = 'esc_menu'
OTHER = 'other'


def region(label):
    x0, y0, x1, y1 = DISCRIMINATORS[label][0]
    return x0 / REF_WIDTH, y0 / REF_HEIGHT, x1 / REF_WIDTH, y1 / REF_HEIGHT


def shows(*labels):
    """画面上有 labels 里任一个界面判据。"""
    return lambda dev, img: any(dev.find(img, label, region(label)) for label in labels)


# 结算界面右下角的两个按钮
RESULT_BUTTONS_REGION = (0.55, 0.84, 1.0, 0.92)
RESULT_BUTTONS = ('再次进行', '退出委托')


def result_buttons(dev, img):
    # 带战斗数据统计的结算界面上，「再次进行」的图标和模板对不上，只能按字认
    H, W = img.shape[:2]
    x0, y0, x1, y1 = RESULT_BUTTONS_REGION
    crop = img[int(y0 * H):int(y1 * H), int(x0 * W):int(x1 * W)]
    return any(b in i['t'] for i in dev.ocr(crop) for b in RESULT_BUTTONS)


def in_team(dev, img):
    # 盖着 HUD 的 ESC 菜单也算局内；HUD 左上角的等级没认出来时，再看右下角的终结技键
    if dev.find(img, 'lv_text', threshold=0.65):
        return True
    w, h, x0, y0, x1, y1, _ = SCREEN_BOX.ULTIMATE_KEY_ICON
    return dev.find(img, 'ultimate_key_icon', (x0 / w, y0 / h, x1 / w, y1 / h), threshold=0.9)


PHASES = (
    # ESC 菜单开着时 in_team 也成立，要先认菜单
    (ESC_MENU, shows(Ui.ESC_MENU_SETTINGS)),
    # 驱逐的开始界面上 in_team 也会认成局内
    (START, shows(Ui.START_SCREEN_START, Ui.START_SCREEN_START_2)),
    (IN_RUN, in_team),
    (LETTER_REWARD, shows(Ui.LETTER_REWARD_CONFIRM)),
    (LETTER, shows(Ui.LETTER_SELECT_NOT_USE)),
    # 手册弹窗的「确认选择」和结算的「再次进行」是同一个金色圆环，手册要排在结算前面
    (MANUAL, shows(Ui.MANUAL_SELECT_NOT_USE)),
    (RESULT, shows(Ui.RESULT_AGAIN_BTN)),
    (ROUND_DIALOG, shows(Ui.ACTION_DIALOG_CONTINUE, Ui.ACTION_DIALOG_CONTINUE_2, Ui.ACTION_DIALOG_RETREAT)),
    # OCR 比模板慢，放在最后，只有前面都不成立时才读
    (RESULT, result_buttons),
)


def observe(dev):
    img = dev.frame()
    return next((phase for phase, holds in PHASES if holds(dev, img)), OTHER)


class Observer:
    """连着看到同一个阶段 SETTLE 次才算进了这个阶段，过渡动画里一闪而过的画面不算。"""

    SETTLE = 2

    def __init__(self, dev, look=observe):
        self.dev = dev
        self.look = look
        self.state = None
        self.since = None
        self._seen, self._count = None, 0

    def next(self, now):
        """现在的阶段；这一帧和认定的阶段不一样（画面在变）时返回 None，别按旧阶段做事。"""
        seen = self.look(self.dev)
        if seen == self._seen:
            self._count += 1
        else:
            self._seen, self._count = seen, 1
        if self._count >= self.SETTLE and seen != self.state:
            self.state, self.since = seen, now
        return self.state if seen == self.state else None
