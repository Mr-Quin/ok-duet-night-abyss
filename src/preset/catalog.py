"""presets 文件夹里的所有预设，按名字认。块和参数由预设写的 kind 决定，ok-script 里由 HOSTS 里的任务来跑。"""
import os

from src.preset import nightbook
from src.preset.graph import HERE, Preset, PresetError, read

KINDS = {'夜航手册': nightbook}
HOSTS = {'夜航手册': 'AutoNightbookTask'}


def presets():
    found = {}
    for file in sorted(os.listdir(HERE)):
        if not file.endswith('.json'):
            continue
        raw = read(file)
        kind = raw.get('kind')
        if kind not in KINDS:
            raise PresetError(f"预设 {file} 的种类 {kind} 不认识，只有{'、'.join(KINDS)}")
        module = KINDS[kind]
        found[raw['name']] = Preset(raw, module.KINDS, module.SIGNATURE, kind, HOSTS[kind], module.start, module.facts)
    return found
