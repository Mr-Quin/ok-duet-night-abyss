"""游戏界面导航：从任意界面走到指定界面，再把控制交还给调用的功能。

    from src.nav import Nav, Nightbook
    from src.device.okscript import OkScriptDevice

    Nav(OkScriptDevice(task)).go(Nightbook(65, row=2))

导航层本身不依赖 ok-script，只通过 src.device 取画面、做 OCR 和输入。
"""
from src.nav import edges, handlers  # noqa: F401  导入时登记内置的路线和界面处理方式
from src.nav.graph import NavError, NoLetters, NoSuchEntry, NotOffered, WrongMission
from src.nav.nav import CACHE_PATH, Nav, State
from src.nav.targets import (BookSection, CommissionTab, Letter, MainMenu, Menu, Mission, Nightbook, Page, Target,
                             World)

__all__ = ['CACHE_PATH', 'NavError', 'NoLetters', 'NoSuchEntry', 'NotOffered', 'WrongMission', 'Nav', 'State', 'Target',
           'World', 'MainMenu', 'Menu', 'BookSection', 'Page', 'CommissionTab', 'Mission', 'Nightbook', 'Letter']
