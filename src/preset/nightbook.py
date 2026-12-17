"""自动夜航手册的块：进关卡刷若干局、等委托密函轮换、密函用完时跳过或报错、打完领奖。"""
import time
from dataclasses import dataclass, field

from src.nav import Letter, Mission, NavError, Nightbook, NoLetters, NoSuchEntry, NotOffered, World
from src.nav import screens as S
from src.nav import text_zh as T
from src.preset.graph import load
from src.routine.steps import ENDLESS, LETTERS_LEFT, RESULT
from src.run.loop import Job, JobStopped, UnsupportedMission, outcome_text

SOURCES = ["夜航手册", "委托 扼守", "委托密函"]
BOOK_LEVELS = S.LEVELS
COMMISSION_LEVELS = [40, 50, 60, 70, 80]
MODE = '扼守/无尽'
ANY_COLUMN = '任意'
LETTER_MODES = {'任意': T.ENDLESS, '扼守': MODE, '探险': '探险/无尽'}
# 委托密函整点轮换，多等一分钟免得赶在换好之前
LETTER_ROTATION = 3600
ROTATION_GRACE = 60


@dataclass
class Run:
    """这一次跑的东西。loop(job, between_runs) 造一个 RunLoop；report 把看到的告诉流程。"""
    job: Job
    nav: object
    loop: object
    claim: object
    report: object
    checkpoint: object
    log: object = print
    clock: object = time.time
    sleep: object = time.sleep
    why: str = ''
    not_offered: object = None
    started: float = field(default=None)
    played: list = field(default_factory=list)

    def __post_init__(self):
        if self.started is None:
            self.started = self.clock()


def job_from(settings):
    level = int(str(settings.get("等级", BOOK_LEVELS[1])).replace("Lv.", ""))
    rounds = min(99, max(1, int(settings.get("每局轮次", 3) or 1)))
    runs = int(settings.get("刷几次", 0) or 0)
    if settings.get("来源") == SOURCES[1]:
        target = Mission(MODE, lv=level)
    elif settings.get("来源") == SOURCES[2]:
        mode = LETTER_MODES.get(settings.get("密函委托"), T.ENDLESS)
        column = settings.get("密函", T.LETTER_COLUMNS[0])
        target = Letter(mode, column=None if column == ANY_COLUMN else column)
    else:
        target = Nightbook(level, max(1, int(settings.get("第几个", 1) or 1)) - 1)
    return Job(target, rounds=rounds, runs=runs)


def letter_name(mode):
    return "无尽委托" if mode == T.ENDLESS else mode


def describe(target):
    if isinstance(target, Nightbook):
        return f"夜航手册 Lv.{target.level} 第 {target.row + 1} 行"
    if isinstance(target, Letter):
        return f"委托密函「{target.column or ANY_COLUMN}」栏的{letter_name(target.mode)}"
    return f"委托「{target.mode}」Lv.{target.lv}"


def summarize(settings):
    """这些设置会去打什么、打多少，一行说完。"""
    job = job_from(settings)
    text = f"{describe(job.target)}，每局 {job.rounds} 轮，" + (f"打 {job.runs} 局" if job.runs else "一直打")
    if isinstance(job.target, Letter) and settings.get("没有密函就跳过"):
        text += "，没有就跳过"
    return text


def outcome(run, failed=False):
    runs = [r for loop in run.played for r in getattr(loop, 'runs', ())]
    if not failed:
        return outcome_text(runs)
    # 失败的那一局已经写在错误里了，这里只说失败之前打完的
    if runs and runs[-1][0] == '失败':
        runs = runs[:-1]
    return outcome_text(runs) if runs else ''


def play(run, 中途领奖=True):
    target = run.job.target
    try:
        loop = run.loop(run.job, run.claim if 中途领奖 else None)
        run.played.append(loop)
        loop.run()
    except NotOffered as e:
        run.not_offered = e
        return '没有委托'
    except NoLetters as e:
        run.why = f"委托密函{e}"
        run.report({LETTERS_LEFT: '否'})
        return '密函用完'
    except NoSuchEntry as e:
        run.why = f"夜航手册 Lv.{e.level} 现在只有 {len(e.names)} 行，没有第 {target.row + 1} 行"
        return '没有这一行'
    except UnsupportedMission as e:
        run.why = f"{describe(target)}是「{e.mode}」；目前只支持扼守、驱离、驱逐、避险和探险"
        return '不支持'
    except JobStopped as e:
        run.why = f"{describe(target)}：{e}"
        return '停下'
    except NavError as e:
        run.why = f"自动导航失败：{e}"
        return '导航失败'
    if isinstance(target, Letter):
        run.report({ENDLESS: '是', LETTERS_LEFT: '是'})
    return '打完'


def wait_for_rotation(run, 最多几小时=0):
    e = run.not_offered
    deadline = run.started + 3600 * int(最多几小时 or 0)
    wait = LETTER_ROTATION - run.clock() % LETTER_ROTATION + ROTATION_GRACE
    # 没有一栏还有密函时，轮换了也进不去
    if e.offered and run.clock() + wait <= deadline:
        run.checkpoint('letters-wait', f"委托密函现在没有{letter_name(e.mode)}（当前有 {e.offered}），"
                                       f"等 {round(wait / 60)} 分钟轮换后再检查")
        run.nav.go(World())
        run.sleep(wait)
        return '轮换了'
    run.why = (f"委托密函「{e.column or ANY_COLUMN}」栏现在没有{letter_name(e.mode)}（当前有 {e.offered}），"
               f"密函每小时轮换，稍后再试")
    seen = {LETTERS_LEFT: '是' if e.offered else '否'}
    if e.mode == T.ENDLESS and e.column is None:
        seen[ENDLESS] = '否'
    run.report(seen)
    return '等不到'


def no_letters(run, 跳过=False):
    if not 跳过:
        return '不跳过'
    run.report({RESULT: '跳过'})
    run.checkpoint('letters-skipped', f"{run.why}，已跳过")
    return '跳过'


def claim(run, 领=True):
    if 领:
        run.claim()
    return '领完'


KINDS = {'跑局': play, '等轮换': wait_for_rotation, '没有密函': no_letters, '领奖': claim}


def preset():
    return load('nightbook.json', KINDS)
