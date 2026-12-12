"""Record a world by navigating the live game through a random sequence of targets.

Inside ok-dna, run the 录制导航 task (harness/record_task.py), on its own or as a routine step.
With the live service up on the game PC instead:
    python -m harness.record_world harness/world 60 --seed 7

Writes the masked states and transitions to the world folder, plus plan.json (the targets in
order and how each ended), trace.json (every screen read in order and the inputs sent after it)
and nav_cache_start.json (the cache the navigator started from).
"""
import argparse
import json
import os
import random
import shutil
from dataclasses import asdict

from src.nav import (BookSection, CommissionTab, MainMenu, Menu, Mission, Nav, NavError, Nightbook, Page, World)
from src.nav import text_zh as T

from harness.recorder import RecordingBackend

ENTRIES = {20: 6, 30: 4, 40: 5, 50: 7, 55: 6, 60: 19, 65: 10, 70: 16, 75: 21, 80: 4}

# the quests menu is left out: it shows story progress; the forge lists owned items and material counts
POOL = [World(), MainMenu(), Menu('背包'), Menu('地图'),
        BookSection('今日行程'), BookSection('梦魔残声'), BookSection('歧路足音'),
        Page('迷津'), Page('boss_map')] \
    + [CommissionTab(t) for t in T.TABS] \
    + [Mission('扼守/无尽', lv=60), Mission('驱离', lv=70)] \
    + [Nightbook(lv, row) for lv, n in ENTRIES.items() for row in range(n)]

# 开始界面上顺手拨一下自动轮次，把开关和按钮也录进去；不开局的话游戏不会保存这个设置
AUTO_CHOICES = (None, None, 0, 1, 3)


def record(device, world, count, seed=1, cache=None, log=print):
    os.makedirs(world, exist_ok=True)
    nav_cache = os.path.join(world, 'nav_cache.json')
    if cache and os.path.exists(cache):
        shutil.copy(cache, os.path.join(world, 'nav_cache_start.json'))
        shutil.copy(cache, nav_cache)
    backend = RecordingBackend(device, world)
    nav = Nav(backend, cache_path=nav_cache, log=log)
    rng = random.Random(seed)
    plan, previous = [], None
    try:
        for k in range(count):
            target = rng.choice([t for t in POOL if t != previous])
            previous = target
            entry = {'target': type(target).__name__, 'fields': asdict(target)}
            try:
                nav.go(target)
                entry['outcome'], entry['detail'] = 'ok', ''
                auto = rng.choice(AUTO_CHOICES) if isinstance(target, (Mission, Nightbook)) else None
                if auto is not None:
                    entry['auto'] = auto
                    nav.set_auto_rounds(auto)
            except NavError as e:
                entry['outcome'], entry['detail'] = type(e).__name__, str(e)
            plan.append(entry)
            log('%3d %-60s %s%s' % (k, target, entry['outcome'], ' auto=%s' % entry['auto'] if 'auto' in entry else ''))
    finally:
        backend.save(os.path.join(world, 'trace.json'))
        with open(os.path.join(world, 'plan.json'), 'w', encoding='utf-8') as f:
            json.dump({'start': backend.start, 'plan': plan}, f, ensure_ascii=False, indent=1)
        log('states %d, transitions %d' % (len(backend.world.states), len(backend.world.transitions)))
    return plan


def main():
    from harness.live.backend import LiveBackend
    ap = argparse.ArgumentParser()
    ap.add_argument('world')
    ap.add_argument('count', type=int)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--cache', default=os.path.join('configs', 'nav_cache.json'))
    args = ap.parse_args()
    record(LiveBackend(), args.world, args.count, args.seed, args.cache, log=lambda m: print(m, flush=True))


if __name__ == '__main__':
    main()
