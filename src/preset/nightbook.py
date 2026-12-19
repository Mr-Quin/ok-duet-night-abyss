"""自动夜航手册的块：进关卡刷若干局、没有委托或密函用完时跳过、打完领奖。

等委托密函轮换、跳过之后做什么，交给流程：先检查委托密函或等到有无尽委托，再跑这个预设。
"""
from dataclasses import dataclass, field

from src.nav import Letter, Mission, NavError, Nightbook, NoLetters, NoSuchEntry, NotOffered
from src.nav import screens as S
from src.nav import text_zh as T
from src.run.loop import Job, JobStopped, UnsupportedMission, outcome_text
from src.step.params import Param, Signature
from src.step.result import ENDLESS, LETTERS_LEFT

SOURCES = BOOK, HOLD, EXPLORE, LETTERS = ("夜航手册", "委托 扼守", "委托 探险", "委托密函")
BOOK_LEVELS = S.LEVELS
MODE = '扼守/无尽'
MISSIONS = {HOLD: MODE, EXPLORE: '探险/无尽'}
KEEP = '不改'
ANY_COLUMN = '任意'
LETTER_MODES = {'任意': T.ENDLESS, '扼守': MODE, '探险': '探险/无尽'}

SIGNATURE = Signature([
    Param("来源", BOOK, "选择从哪里进：夜航手册的某一行、委托页的「扼守/无尽」或「探险/无尽」，或委托密函里的无尽委托",
          options=tuple(SOURCES)),
    Param("等级", f"Lv.{BOOK_LEVELS[1]}", "「委托 扼守」只有 Lv.40 到 Lv.80，「委托 探险」只有 Lv.20 到 Lv.70 的整十级",
          options=tuple(f"Lv.{lv}" for lv in BOOK_LEVELS)),
    Param("敌人属性", KEEP, "从委托页进时选的敌人属性，决定掉哪种属性的突破材料；「不改」照游戏里现在选的",
          options=(KEEP,) + T.ELEMENTS),
    Param("第几个", 1, "夜航手册当前等级里从上往下第几行"),
    Param("密函", T.LETTER_COLUMNS[0], "进哪一栏的委托密函；「任意」选还有密函且有这个委托的第一栏。"
          "密函用完或这一栏现在没有要找的委托时跳过；要等整点轮换，在流程里这一步前面加等待",
          options=tuple(T.LETTER_COLUMNS) + (ANY_COLUMN,)),
    Param("密函委托", "任意", "同一栏里有几个无尽委托时选哪个；「任意」选最上面的一个", options=tuple(LETTER_MODES)),
    Param("每局轮次", 3, "每局打几轮后结算。委托里的敌人一轮比一轮强，一般不超过 15 轮；夜航手册的不会变强。"
          "大于 1 时开游戏自动轮次；为 1 时关掉，打完第一轮就撤离"),
    Param("刷几次", 0, "一共打几局，打完回大世界；0 为不限"),
    Param("打完领奖", True, "领历练、协会、吟游诗集带红点的奖励：每局打完后领（最多每半小时一次），全部打完再领一次"),
])


@dataclass
class Run:
    """这一次跑的东西。loop(job, between_runs) 造一个 RunLoop；facts 记下看到的，交给流程。"""
    job: Job
    nav: object
    loop: object
    claim: object
    checkpoint: object
    why: str = ''
    played: list = field(default_factory=list)
    facts: dict = field(default_factory=dict)

    def note(self, failed=False):
        runs = [r for loop in self.played for r in getattr(loop, 'runs', ())]
        if not failed:
            return outcome_text(runs)
        # 失败的那一局已经写在错误里了，这里只说失败之前打完的
        if runs and runs[-1][0] == '失败':
            runs = runs[:-1]
        return outcome_text(runs) if runs else ''


def job_from(settings):
    level = int(str(settings.get("等级", BOOK_LEVELS[1])).replace("Lv.", ""))
    rounds = min(99, max(1, int(settings.get("每局轮次", 3) or 1)))
    runs = int(settings.get("刷几次", 0) or 0)
    source = settings.get("来源")
    element = None
    if source in MISSIONS:
        target = Mission(MISSIONS[source], lv=level)
        element = settings.get("敌人属性", KEEP)
        element = None if element == KEEP else element
    elif source == LETTERS:
        mode = LETTER_MODES.get(settings.get("密函委托"), T.ENDLESS)
        column = settings.get("密函", T.LETTER_COLUMNS[0])
        target = Letter(mode, column=None if column == ANY_COLUMN else column)
    else:
        target = Nightbook(level, max(1, int(settings.get("第几个", 1) or 1)) - 1)
    return Job(target, rounds=rounds, runs=runs, element=element)


def start(engine, settings):
    job = job_from(settings)
    engine.log(f"导航到 {describe(job.target)}")
    return Run(job, engine.nav, lambda job, between_runs: engine.loop(job, between_runs, settings), engine.claim,
               engine.checkpoint)


def facts(settings):
    """只有委托密函会写这两条事实。"""
    return (ENDLESS, LETTERS_LEFT) if settings.get('来源') == LETTERS else ()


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
    text = describe(job.target) + (f"，敌人属性{job.element}" if job.element else "")
    text += f"，每局 {job.rounds} 轮，" + (f"打 {job.runs} 局" if job.runs else "一直打")
    return text


def play(run, 中途领奖=True):
    target = run.job.target
    try:
        loop = run.loop(run.job, run.claim if 中途领奖 else None)
        run.played.append(loop)
        loop.run()
    except NotOffered as e:
        run.why = (f"委托密函「{e.column or ANY_COLUMN}」栏现在没有{letter_name(e.mode)}（当前有 {e.offered}），"
                   f"密函每小时轮换，稍后再试")
        run.facts.update({ENDLESS: '否', LETTERS_LEFT: '是' if e.offered else '否'})
        return '没有委托'
    except NoLetters as e:
        run.why = f"委托密函{e}"
        run.facts[LETTERS_LEFT] = '否'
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
        run.facts.update({ENDLESS: '是', LETTERS_LEFT: '是'})
    return '打完'


def no_letters(run):
    run.checkpoint('letters-skipped', f"{run.why}，已跳过")
    return '跳过'


def claim(run, 领=True):
    if 领:
        run.claim()
    return '领完'


KINDS = {'跑局': play, '没有密函': no_letters, '领奖': claim}
