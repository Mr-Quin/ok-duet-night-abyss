"""自动夜航手册。

从任意界面导航到夜航手册里选定的一行（或委托页的扼守），在开始界面读出关卡类型，扼守就走到
防守点再打，驱离就开局放技能，打完设定的局数后回到大世界。

界面导航读的是简体中文界面上的文字，所以这个任务只支持简体中文客户端。
"""
import os

from ok import TaskDisabledException
from qfluentwidgets import FluentIcon

from src.device.okscript import OkScriptDevice
from src.evidence import checkpoint
from src.nav import CACHE_PATH, Nav, NavError
from src.nav import text_zh as T
from src.preset.catalog import presets
from src.preset.graph import PresetFailed
from src.preset.nightbook import (ANY_COLUMN, BOOK_LEVELS, LETTER_MODES, SOURCES, Run, describe, job_from, outcome,
                                  preset, summarize)
from src.run.claims import Claimer
from src.run.loop import RunLoop
from src.run.observe import Observer
from src.tasks.BaseCombatTask import BaseCombatTask
from src.tasks.CommissionsTask import CommissionsTask
from src.tasks.DNAOneTimeTask import DNAOneTimeTask

# 不含声名：惠赠会交出需求物品，交给日常领奖任务
CLAIM_PAGES = ('历练', '协会', '吟游诗集')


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
            "来源": "选择从哪里进：夜航手册的某一行、委托页的「扼守/无尽」，或委托密函里的无尽委托",
            "等级": "选「委托 扼守」时只有 Lv.40 到 Lv.80",
            "第几个": "夜航手册当前等级里从上往下第几行",
            "密函": "进哪一栏的委托密函；「任意」选还有密函且有这个委托的第一栏，密函每小时轮换",
            "密函委托": "同一栏里有几个无尽委托时选哪个；「任意」选最上面的一个",
            "没有密函就跳过": "密函用完或暂时没有要找的委托时，不算失败；结束这个任务，流程继续下一步",
            "等委托最多几小时": "没有要找的委托时，回大世界等整点轮换，最多等这么多小时；0 为不等",
            "每局轮次": "每局打几轮后结算。大于 1 时开游戏自动轮次；为 1 时关掉，打完第一轮就撤离",
            "刷几次": "一共打几局，打完回大世界；0 为不限",
            "打完领奖": "领历练、协会、吟游诗集带红点的奖励：每局打完后领（最多每半小时一次），全部打完再领一次",
            "超时时间": "扼守一个波次或驱离一整局超过这个秒数，就放弃重开",
            "挂机模式": "驱离、驱逐和避险开局怎么站位",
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
        self.run_preset(preset().name)

    def run_preset(self, name):
        DNAOneTimeTask.run(self)
        self.move_mouse_to_safe_position(save_current_pos=False)
        self.set_check_monthly_card()
        self.load_char()
        job = job_from(self.config)
        self.log_info(f"导航到 {describe(job.target)}")
        observer = Observer(OkScriptDevice(self))
        recorder = None
        if os.environ.get('DNA_DATASET') or os.environ.get('DNA_SHADOW'):
            from harness import dataset
            from harness.ml import shadow
            recorder = dataset.install(observer)
            shadow.install(observer)

        def loop(job, between_runs):
            made = RunLoop(self, self.nav, job, observer=observer, between_runs=between_runs,
                           stops=(TaskDisabledException,))
            if recorder:
                recorder.loop = made
            return made

        run = Run(job, self.nav, loop, self.claim, lambda facts: report(self, facts),
                  lambda slug, text: checkpoint(self, slug, text), log=self.log_info, sleep=self.sleep)
        failed = False
        try:
            presets()[name].run(run, self.config)
        except PresetFailed as e:
            failed = True
            raise Exception(str(e))
        finally:
            self.routine_note = outcome(run, failed)

    def summary(self, settings):
        return summarize(settings)

    def claim(self):
        try:
            Claimer(self.nav, log=self.log_info).run(CLAIM_PAGES)
        except NavError as e:
            self.log_info(f"领奖没成功（{e}），继续跑")


def report(task, facts):
    """在流程里跑时，把看到的告诉流程。"""
    if isinstance(getattr(task, 'routine_facts', None), dict):
        task.routine_facts.update(facts)
