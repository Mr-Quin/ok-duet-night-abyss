"""presets 文件夹里的所有预设，按名字认。块的种类由跑它的任务决定。"""
import os

from src.preset import nightbook
from src.preset.graph import HERE, Preset, PresetError, read

KINDS = {'AutoNightbookTask': nightbook.KINDS}


def presets():
    found = {}
    for file in sorted(os.listdir(HERE)):
        if not file.endswith('.json'):
            continue
        raw = read(file)
        if raw.get('host') not in KINDS:
            raise PresetError(f"预设 {file} 指定的任务 {raw.get('host')} 不能跑预设")
        found[raw['name']] = Preset(raw, KINDS[raw['host']])
    return found
