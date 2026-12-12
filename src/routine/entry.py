"""旧的委托类任务在流程里从哪进、刷几次。

这几项设置加在任务自己的设置里，编辑框和步骤检查就能照常处理；单独跑任务时用不到。
"""
from src.nav import Mission, Nightbook
from src.nav import screens as S

SOURCE = '流程入口'
LEVEL = '入口等级'
ROW = '入口第几个'
RUNS = '流程里刷几次'
SOURCES = ('委托', '夜航手册')


def setup(task, mode, source=SOURCES[0], level=60):
    """mode 是委托页上的卡片名，比如 '扼守/无尽'。"""
    task.in_routine = True
    task.entry_mode = mode
    task.default_config.update({SOURCE: source, LEVEL: f'Lv.{level}', ROW: 1, RUNS: 1})
    task.config_description.update({
        SOURCE: f'只在流程里用：从委托页的「{mode}」进，还是从夜航手册的一行进',
        LEVEL: '只在流程里用：委托页只有 Lv.40 到 Lv.80',
        ROW: '只在流程里用：夜航手册这个等级里从上往下第几行',
        RUNS: '只在流程里用：开几局后结束这一步',
    })
    task.config_type[SOURCE] = {'type': 'drop_down', 'options': list(SOURCES)}
    task.config_type[LEVEL] = {'type': 'drop_down', 'options': [f'Lv.{lv}' for lv in S.LEVELS]}


def target(config, mode):
    level = int(str(config[LEVEL]).replace('Lv.', ''))
    if config[SOURCE] == SOURCES[1]:
        # 夜航手册的行常是不带「/无尽」的同名关卡，核对时只比前半段
        return Nightbook(level, row=max(1, int(config[ROW])) - 1, mode=mode.split('/')[0])
    return Mission(mode, lv=level)
