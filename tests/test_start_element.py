# 开始界面的敌人属性：真实截图 + 真实 OCR。和 test_nav_screens 分开放，两个 TaskTestCase 放在同一个进程里第二个起不来
from ok.test.TaskTestCase import TaskTestCase

from src.config import config
from src.device.okscript import OkScriptDevice
from src.nav import screens as S
from src.tasks.AutoDefence import AutoDefence


class TestStartElement(TaskTestCase):
    task_class = AutoDefence

    config = config

    def test_the_chosen_enemy_element(self):
        self.set_image('tests/images/start_screen_explore_attr.png')
        scr = OkScriptDevice(self.task).read()
        screen, info = S.classify(scr, S.load_atlas())
        self.assertEqual((screen, info.get('element')), ('start', '水'))
