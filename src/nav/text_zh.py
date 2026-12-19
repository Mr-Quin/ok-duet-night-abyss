"""简体中文客户端的界面文字。

导航层从画面上读的字都在这里。换其他语言的客户端时复制一份这个模块、重新采集
atlas，不需要改导航逻辑。
"""

TABS = ['委托', '夜航手册', '委托密函', '悬赏委托']
SECTIONS = ['今日行程', '委托', '梦魔残声', '歧路足音']
BOOK_TITLE = '夜航手册'
BOOK_MARKERS = ('历练', '今日行程', '歧路足音')

# 委托页卡片从左到右的顺序
MISSIONS = ['勘察/无尽', '避险', '驱逐', '探险/无尽', '调停', '驱离', '护送', '追缉', '扼守/无尽', '迁移']
LETTER_COLUMNS = ('角色', '武器', '魔之楔')

GO = '前往'
GO_CHALLENGE = '前往挑战'
DROPS = '击杀可能获得'
DROP_WORDS = ('击杀', '获得')

UID = 'UID'
SHOP = '商店'
EVENTS = '活动'
ESC = 'ESC'
BACK = '返回'
LV = 'Lv'

START = ('开始挑战', '确认选择', '匹配挑战')
EXIT_CONFIRM = '是否结束当前任务'
CANCEL = '取消'
RESULT = '委托完成'
RESULT_BUTTONS = ('再次进行', '退出委托')
RETREAT = '撤离'
CONTINUE = '继续挑战'
AUTO_RUNNING = '轮次中'
AUTO_LABEL = '自动轮次'
AUTO_ROUNDS = r'轮次\s*(\d+)\s*/\s*99'
ELEMENT_LABEL = '选择敌人元素属性'
# 开始界面那一排敌人属性图标，从左到右
ELEMENTS = ('水', '火', '风', '雷', '光', '暗')
GIVE_UP = '放弃挑战'
RESUME = '继续游戏'
SETTINGS = '设置'
MANUAL_SKIP = '不使用'
LETTER_TITLE = '选择密函'
LETTER_GIVE_UP = '放弃'
ENDLESS = '/无尽'
# 委托密函每栏名字下面的「持有数 111」
LETTERS_HELD = r'持有数\s*(\d+)'
ROUND_HUD = ('当前轮次', '波次')
ROUND_NOW = r'当前轮次\s*[:：]?\s*(\d+)'
# 第一波还没开始时任务栏的目标：扼守是走向防守点，探险是去操作装置
TO_OBJECTIVE = ('前往目标点', '调查目标')
RUN_MODES = ('驱离', '驱逐', '避险')
NO_REWARD = '无奖励'
CONFIRM = '确定'
# 委托密函整点轮换时弹出的提示，局内局外都会出现，只有一个「确定」
LETTERS_REFRESHED = '密函委托已刷新'
# 「点击空白区域关闭」，OCR 有时漏掉「白」
CLOSE_ON_BLANK = '区域关闭'
CLAIM_ALL = '全部领取'
# 提交惠赠后的领奖弹窗没有点空白关闭，只有「确认」和「使用消耗品」
GOT_ITEMS = '获得物品'
ACKNOWLEDGE = '确认'
# 登录后的活动轮播，下面有「7日内不再提醒」
SPLASH = '不再提醒'
# 登录后整屏的公告板，左上角是这两个页签，左下角「Esc 退出」
NOTICE_TABS = ('活动公告', '系统公告')

# 从手册分区进入的页面：名称 -> (分区, 入口按钮文字)
PAGE_ENTRY = {'迷津': ('歧路足音', GO), 'boss_map': ('梦魔残声', GO_CHALLENGE)}

# 启动游戏：标题界面、启动过程中的画面（警告、厂商标志、检查更新、登录），左下角都有版本号
TITLE_ENTER = '点击进入游戏'
BOOT_MARKERS = ('光敏性癫痫警告', '检查更新中', '二重螺旋', 'HERO')
BOOT_VERSION = 'Product'
LOGIN = '登录'
# 启动时的弹窗（下载更新、网络错误等）上会有的按钮
BOOT_DIALOG_BUTTONS = ('确定', '取消', '下载', '重试', '退出')


def han(name):
    """只留汉字。罗马数字和引号读得不稳：同一个「Ⅱ」会读成 II 或 ⅡI。"""
    return ''.join(c for c in name if '一' <= c <= '鿿')
