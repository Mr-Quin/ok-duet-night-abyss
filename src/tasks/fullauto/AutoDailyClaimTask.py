"""日常领奖：历练的备忘手记、协会活跃、吟游诗集、声名惠赠，主菜单图标带红点的才进去。

界面导航读的是简体中文界面上的文字，所以这个任务只支持简体中文客户端。
"""
from qfluentwidgets import FluentIcon

from src.device.okscript import OkScriptDevice
from src.nav import CACHE_PATH, Nav, NavError
from src.run.claims import PAGES, Claimer
from src.evidence import checkpoint
from src.step.result import Result
from src.tasks.BaseDNATask import BaseDNATask


class AutoDailyClaimTask(BaseDNATask):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.icon = FluentIcon.COMPLETED
        self.name = "日常领奖"
        self.description = "从任意界面打开主菜单，领取带红点的历练、协会、吟游诗集和声名奖励；仅支持简体中文客户端"
        self.group_name = "全自动"
        self.group_icon = FluentIcon.CAFE
        self.default_config.update({name: True for name in PAGES})
        self.config_description.update({
            "历练": "备忘手记的每日任务和完成度奖励",
            "协会": "每日、每周考察和本周个人活跃宝箱",
            "吟游诗集": "见闻报酬和装订报酬",
            "声名": "惠赠中可提交的委托；会交出所需物品，每个已激活地区都会提交",
        })

    def run(self):
        # 不走 DNAOneTimeTask.run：它会开挂机小动作，随机按键会在菜单里乱按
        if hasattr(self.executor.interaction, 'activate'):
            self.executor.interaction.activate()
        self.sleep(0.5)
        self.move_mouse_to_safe_position(save_current_pos=False)
        nav = Nav(OkScriptDevice(self), log=self.log_info, cache_path=CACHE_PATH)
        names = [name for name in PAGES if self.config.get(name, True)]
        try:
            claimed = Claimer(nav, log=self.log_info).run(names)
        except NavError as e:
            raise Exception(f"自动导航失败：{e}")
        checkpoint(self, 'claims', f"领奖完成：{'、'.join(claimed) or '没有可领的'}", notify=True)
        return Result(note=f"领了{'、'.join(claimed)}" if claimed else '没有可领的')

    def summary(self, settings):
        return '领' + '、'.join(name for name in PAGES if settings.get(name, True))
