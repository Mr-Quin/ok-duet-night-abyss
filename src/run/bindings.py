"""对照游戏自己的按键设置，看 ok-dna 里设的技能键对不对。"""
import os
import re

# ok-dna 的设置项 -> 游戏 Input.ini 里的动作名、给人看的名字
ACTIONS = (
    ("Combat Key", "Skill1", "战技"),
    ("Ultimate Key", "Skill2", "终结技"),
    ("Geniemon Key", "Skill3", "魔灵支援"),
    ("Dodge Key", "Avoid", "闪避"),
    ("Interact Key", "Interactive", "交互"),
    ("HelixLeap Key", "BulletJump", "螺旋飞跃"),
)

DIGITS = dict(zip(("Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine"), "0123456789"))
NAMES = {"LeftShift": "lshift", "RightShift": "rshift", "LeftControl": "lctrl", "RightControl": "rctrl",
         "LeftAlt": "lalt", "RightAlt": "ralt", "SpaceBar": "space"}
MAPPING = re.compile(r'ActionName="([^"]+)",bShift=False,bCtrl=False,bAlt=False,bCmd=False,Key=(\w+)\)')


def key_name(ue_key):
    return DIGITS.get(ue_key) or NAMES.get(ue_key) or ue_key.lower()


def game_keys(ini_text):
    keys = {}
    for action, key in MAPPING.findall(ini_text):
        if not key.startswith("Gamepad"):
            keys.setdefault(action, []).append(key_name(key))
    return keys


def mismatches(bot_keys, ini_text):
    game = game_keys(ini_text)
    found = []
    for setting, action, label in ACTIONS:
        mine = str(bot_keys.get(setting, "")).lower()
        if action in game and mine not in game[action]:
            found.append(f"{label}：游戏里是 {game[action][0]}，ok-dna 设的是 {mine}")
    return found


def ini_path(exe_path):
    # EM\Binaries\Win64\EM-Win64-Shipping.exe -> EM\Saved\Config\WindowsNoEditor\Input.ini
    em = os.path.dirname(os.path.dirname(os.path.dirname(exe_path)))
    return os.path.join(em, "Saved", "Config", "WindowsNoEditor", "Input.ini")


def check(bot_keys, exe_path):
    """游戏没改过按键时没有 Input.ini，那就没什么可对照的。"""
    if not exe_path:
        return []
    try:
        with open(ini_path(exe_path), encoding="utf-8") as f:
            return mismatches(bot_keys, f.read())
    except FileNotFoundError:
        return []
