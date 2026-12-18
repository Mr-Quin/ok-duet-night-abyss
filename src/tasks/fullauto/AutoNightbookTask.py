"""自动夜航手册。

从任意界面导航到夜航手册里选定的一行（或委托页的扼守），在开始界面读出关卡类型，扼守就走到
防守点再打，驱离就开局放技能，打完设定的局数后回到大世界。

界面导航读的是简体中文界面上的文字，所以这个任务只支持简体中文客户端。
"""
import os

from ok import TaskDisabledException
from qfluentwidgets import FluentIcon

from src.device.okscript import OkScriptDevice
from src.evidence import checkpoint as record
from src.nav import CACHE_PATH, Nav, NavError
from src.preset.catalog import presets
from src.preset import nightbook
from src.preset.engine import Engine
from src.preset.nightbook import summarize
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
        params = nightbook.SIGNATURE
        self.default_config.update(params.defaults())
        self.config_description.update(params.descriptions())
        self.config_description.update({
            "超时时间": "扼守一个波次或驱离一整局超过这个秒数，就放弃重开",
            "挂机模式": "驱离、驱逐和避险开局怎么站位",
        })
        self.config_type.update(params.types())
        self._nav = None

    @property
    def nav(self):
        if self._nav is None:
            self._nav = Nav(OkScriptDevice(self), log=self.log_info, cache_path=CACHE_PATH)
        return self._nav

    def run(self):
        return self.call_preset('自动夜航手册', {})

    def call_preset(self, name, args, checkpoint=None, info=None):
        return presets()[name].call(args, self.engine(checkpoint, info), base=self.config)

    def engine(self, checkpoint=None, info=None):
        observer = Observer(OkScriptDevice(self))
        recorder = None
        if os.environ.get('DNA_DATASET') or os.environ.get('DNA_SHADOW'):
            from harness import dataset
            from harness.ml import shadow
            recorder = dataset.install(observer)
            shadow.install(observer)

        def prepare():
            DNAOneTimeTask.run(self)
            self.move_mouse_to_safe_position(save_current_pos=False)
            self.set_check_monthly_card()
            self.load_char()

        def loop(job, between_runs, settings):
            made = RunLoop(self, self.nav, job, observer=observer, between_runs=between_runs,
                           stops=(TaskDisabledException,), settings=settings, checkpoint=checkpoint, info=info)
            if recorder:
                recorder.loop = made
            return made
        return Engine(self.nav, loop, self.claim, checkpoint or (lambda slug, text: record(self, slug, text)),
                      log=self.log_info, wait=self.sleep, prepare=prepare)

    def summary(self, settings):
        return summarize(settings)

    def claim(self):
        try:
            Claimer(self.nav, log=self.log_info).run(CLAIM_PAGES)
        except NavError as e:
            self.log_info(f"领奖没成功（{e}），继续跑")
