"""一步跑完交回给流程的东西：结果、看到了什么、一句经过。

任务、预设、流程自己的检查和等待都用这一套词。事实的名字和值也写在这里，
流程的条件读它们，跑步骤的代码写它们。
"""
from dataclasses import dataclass, field

RAN, SKIPPED, FAILED = '跑了', '跳过', '失败'

RESULT = '上一步结果'
ENDLESS = '有无尽委托'
LETTERS_LEFT = '密函还有'
MENU_DOTS = '主菜单有红点'
FACTS = {
    RESULT: (RAN, SKIPPED, FAILED),
    ENDLESS: ('是', '否'),
    LETTERS_LEFT: ('是', '否'),
    MENU_DOTS: ('是', '否'),
}
FACT_TEXT = {
    (RESULT, RAN): '上一步跑完了', (RESULT, SKIPPED): '上一步跳过了', (RESULT, FAILED): '上一步失败了',
    (ENDLESS, '是'): '有无尽委托', (ENDLESS, '否'): '没有无尽委托',
    (LETTERS_LEFT, '是'): '还有密函', (LETTERS_LEFT, '否'): '密函用完了',
    (MENU_DOTS, '是'): '主菜单有红点', (MENU_DOTS, '否'): '主菜单没有红点',
}


def fact_text(name, value):
    return FACT_TEXT.get((name, value), f'{name}={value}')


@dataclass
class Result:
    outcome: str = RAN
    facts: dict = field(default_factory=dict)
    # 这一步自己说的经过，比如打了几局几轮、领了哪些奖励
    note: str = ''


class Failed(Exception):
    """这一步失败了。失败之前看到的和做完的也一起交回去。"""

    def __init__(self, error, facts=None, note=''):
        super().__init__(error)
        self.facts = dict(facts or {})
        self.note = note
