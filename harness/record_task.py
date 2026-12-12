"""录制导航：在 ok-dna 里用它自己的截图和输入，把导航走过的界面录成一个 world。

只在 fork 里有，录下的是游戏画面和上面的字，所以默认写进 logs/，不进仓库。
"""
import os

from qfluentwidgets import FluentIcon

from src.device.okscript import OkScriptDevice
from src.nav import CACHE_PATH
from src.routine.preflight import Blocked, wait_for_game
from src.tasks.BaseDNATask import BaseDNATask

from harness.record_world import record


class RecordWorldTask(BaseDNATask):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.icon = FluentIcon.CAMERA
        self.name = "录制导航"
        self.description = "随机走一串界面，把看到的界面和点击录下来，给离线的导航测试用"
        self.group_name = "开发"
        self.group_icon = FluentIcon.DEVELOPER_TOOLS
        self.in_routine = True
        self.default_config.update({
            "目标数": 60,
            "随机种子": 7,
            "录到": os.path.join('logs', 'world'),
        })
        self.config_description.update({
            "目标数": "随机去多少个界面；不会开局",
            "随机种子": "同一个种子走同样的顺序",
            "录到": "world 文件夹；已有的录制会接着往里加",
        })

    def run(self):
        if hasattr(self.executor.interaction, 'activate'):
            self.executor.interaction.activate()
        device = OkScriptDevice(self)
        try:
            wait_for_game(device, self.log_info)
        except Blocked as e:
            raise Exception(f"启动时停下：{e}")
        self.move_mouse_to_safe_position(save_current_pos=False)
        plan = record(device, self.config.get("录到"), int(self.config.get("目标数")),
                      seed=int(self.config.get("随机种子")), cache=CACHE_PATH, log=self.log_info)
        ok = sum(e['outcome'] == 'ok' for e in plan)
        self.log_info(f"录完了：{ok}/{len(plan)} 个目标走到了")
