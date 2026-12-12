"""自动夜航手册。

从任意界面导航到夜航手册里选定的一行（或委托页的扼守），在开始界面读出关卡类型，扼守就走到
防守点再打，驱离就开局放技能，打完设定的局数后回到大世界。

界面导航读的是简体中文界面上的文字，所以这个任务只支持简体中文客户端。
"""
import os
import time

from ok import TaskDisabledException
from qfluentwidgets import FluentIcon

from src.evidence import checkpoint
from src.device.okscript import OkScriptDevice
from src.nav import CACHE_PATH, Letter, Mission, Nav, NavError, Nightbook, NoLetters, NoSuchEntry, NotOffered, World
from src.nav import screens as S
from src.run.claims import Claimer
from src.nav import text_zh as T
from src.routine.steps import ENDLESS, LETTERS_LEFT, RESULT
from src.run.loop import Job, JobStopped, RunLoop, UnsupportedMission
from src.run.observe import Observer
from src.tasks.BaseCombatTask import BaseCombatTask
from src.tasks.CommissionsTask import CommissionsTask
from src.tasks.DNAOneTimeTask import DNAOneTimeTask

SOURCES = ["夜航手册", "委托 扼守", "委托密函"]
BOOK_LEVELS = S.LEVELS
COMMISSION_LEVELS = [40, 50, 60, 70, 80]
MODE = '扼守/无尽'
ANY_COLUMN = '任意'
# 不含声名：惠赠会交出需求物品，交给日常领奖任务
CLAIM_PAGES = ('历练', '协会', '吟游诗集')
LETTER_MODES = {'任意': T.ENDLESS, '扼守': MODE, '探险': '探险/无尽'}
# 委托密函整点轮换，多等一分钟免得赶在换好之前
LETTER_ROTATION = 3600
ROTATION_GRACE = 60


class AutoNightbookTask(DNAOneTimeTask, CommissionsTask, BaseCombatTask):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.icon = FluentIcon.FLAG
        self.name = "自动夜航手册"
        self.description = "从任意界面导航到夜航手册、委托或委托密函的关卡，支持扼守、驱离、驱逐、避险和探险；仅支持简体中文客户端"
        self.group_name = "全自动"
        self.group_icon = FluentIcon.CAFE

        self.setup_commission_config()
        self.setup_mission_start_config()
        self.setup_combat_detection_config()
        for unused in ("轮次", "随机游走"):
            self.default_config.pop(unused, None)
            self.config_description.pop(unused, None)
        self.default_config.update({
            "来源": SOURCES[0],
            "等级": f"Lv.{BOOK_LEVELS[1]}",
            "第几个": 1,
            "密函": T.LETTER_COLUMNS[0],
            "密函委托": "任意",
            "没有密函就跳过": False,
            "等委托最多几小时": 0,
            "每局轮次": 3,
            "刷几次": 0,
            "打完领奖": True,
        })
        self.config_description.update({
            "来源": "夜航手册的一行、委托页的「扼守/无尽」，或委托密函一栏里的无尽委托",
            "等级": "委托 扼守 只有 Lv.40 到 Lv.80",
            "第几个": "夜航手册这个等级里从上往下第几行",
            "密函": "委托密函的哪一栏；进这一栏里的无尽委托（扼守/无尽、探险/无尽），密函每小时轮换；任意就是还有密函、有这个委托的第一栏",
            "密函委托": "这一栏有好几个无尽委托时进哪个；任意就是排在最上面的",
            "没有密函就跳过": "委托密函的密函用完了、或者现在没有要找的委托时不算失败，直接结束这个任务，流程接着跑下一步",
            "等委托最多几小时": "委托密函现在没有要找的委托时，回大世界等整点轮换后再看，最多等这么多小时；0 为不等",
            "每局轮次": "扼守每局打几轮后结算。大于 1 时交给游戏自带的自动轮次；为 1 时关掉自动轮次，打完第一轮就撤离",
            "刷几次": "一共进本几次，打完回到大世界；0 为不限",
            "打完领奖": "一局打完（最多半小时一次）和全部打完后，领历练、协会、吟游诗集带红点的奖励",
            "超时时间": "扼守一个波次、驱离一整局超过这么多秒就放弃重开",
            "挂机模式": "驱离开局时怎么处理站位",
        })
        self.config_type["来源"] = {"type": "drop_down", "options": SOURCES}
        self.config_type["密函"] = {"type": "drop_down", "options": list(T.LETTER_COLUMNS) + [ANY_COLUMN]}
        self.config_type["密函委托"] = {"type": "drop_down", "options": list(LETTER_MODES)}
        self.config_type["等级"] = {"type": "drop_down", "options": [f"Lv.{lv}" for lv in BOOK_LEVELS]}
        self._nav = None

    @property
    def nav(self):
        if self._nav is None:
            self._nav = Nav(OkScriptDevice(self), log=self.log_info, cache_path=CACHE_PATH)
        return self._nav

    def run(self):
        DNAOneTimeTask.run(self)
        self.move_mouse_to_safe_position(save_current_pos=False)
        self.set_check_monthly_card()
        self.load_char()
        job = self.job()
        self.log_info(f"导航到{self.describe(job.target)}")
        try:
            observer = Observer(OkScriptDevice(self))
            recorder = None
            if os.environ.get('DNA_DATASET') or os.environ.get('DNA_SHADOW'):
                from harness import dataset
                from harness.ml import shadow
                recorder = dataset.install(observer)
                shadow.install(observer)
            claim = self.claim if self.config.get("打完领奖", True) else None
            loop = RunLoop(self, self.nav, job, observer=observer, between_runs=claim, stops=(TaskDisabledException,))
            if recorder:
                recorder.loop = loop
            until_offered(self, loop.run)
            if isinstance(job.target, Letter):
                report(self, {ENDLESS: '是', LETTERS_LEFT: '是'})
            if claim:
                claim()
        except NoSuchEntry as e:
            raise Exception(f"夜航手册 Lv.{e.level} 现在只有 {len(e.names)} 行，选的是第 {job.target.row + 1} 行")
        except (NoLetters, NotOffered) as e:
            if isinstance(e, NoLetters):
                why = f"委托密函 {e}"
                seen = {LETTERS_LEFT: '否'}
            else:
                why = f"委托密函 {e.column or ANY_COLUMN} 栏现在没有{self.letter_name(e.mode)}（有 {e.offered}），密函每小时轮换，过会儿再试"
                seen = {LETTERS_LEFT: '是' if e.offered else '否'}
                if e.mode == T.ENDLESS and e.column is None:
                    seen[ENDLESS] = '否'
            report(self, seen)
            if not self.config.get("没有密函就跳过"):
                raise Exception(why)
            report(self, {RESULT: '跳过'})
            checkpoint(self, 'letters-skipped', f"{why}，跳过")
        except UnsupportedMission as e:
            raise Exception(f"{self.describe(job.target)}是「{e.mode}」，现在只支持扼守、驱离、驱逐、避险和探险")
        except JobStopped as e:
            raise Exception(f"{self.describe(job.target)}{e}")
        except NavError as e:
            raise Exception(f"自动导航失败：{e}")

    def claim(self):
        try:
            Claimer(self.nav, log=self.log_info).run(CLAIM_PAGES)
        except NavError as e:
            self.log_info(f"领奖没成功（{e}），接着刷")

    def job(self):
        level = int(str(self.config.get("等级", BOOK_LEVELS[1])).replace("Lv.", ""))
        rounds = min(100, max(1, int(self.config.get("每局轮次", 3) or 1)))
        runs = int(self.config.get("刷几次", 0) or 0)
        if self.config.get("来源") == SOURCES[1]:
            target = Mission(MODE, lv=level)
        elif self.config.get("来源") == SOURCES[2]:
            mode = LETTER_MODES.get(self.config.get("密函委托"), T.ENDLESS)
            column = self.config.get("密函", T.LETTER_COLUMNS[0])
            target = Letter(mode, column=None if column == ANY_COLUMN else column)
        else:
            target = Nightbook(level, max(1, int(self.config.get("第几个", 1) or 1)) - 1)
        return Job(target, rounds=rounds, runs=runs)

    @staticmethod
    def describe(target):
        if isinstance(target, Nightbook):
            return f"夜航手册 Lv.{target.level} 第 {target.row + 1} 行"
        if isinstance(target, Letter):
            return f"委托密函 {target.column or ANY_COLUMN} 栏的{AutoNightbookTask.letter_name(target.mode)}"
        return f"委托 {target.mode} Lv.{target.lv}"

    @staticmethod
    def letter_name(mode):
        return "无尽委托" if mode == T.ENDLESS else mode


def report(task, facts):
    """在流程里跑时，把看到的告诉流程。"""
    if isinstance(getattr(task, 'routine_facts', None), dict):
        task.routine_facts.update(facts)


def until_offered(task, run, clock=time.time):
    deadline = clock() + 3600 * int(task.config.get("等委托最多几小时", 0) or 0)
    while True:
        try:
            return run()
        except NotOffered as e:
            wait = LETTER_ROTATION - clock() % LETTER_ROTATION + ROTATION_GRACE
            # 没有一栏还有密函时，轮换了也进不去
            if not e.offered or clock() + wait > deadline:
                raise
            checkpoint(task, 'letters-wait', f"委托密函现在没有{AutoNightbookTask.letter_name(e.mode)}（有 {e.offered}），"
                                             f"等 {round(wait / 60)} 分钟轮换后再看")
            task.nav.go(World())
            task.sleep(wait)
