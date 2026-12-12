"""Navigator checks without the game: the recorded world's screens and the screen fixtures.

    python -m unittest harness/test_world.py
"""
import glob
import json
import os
import re
import unittest

import cv2
import numpy as np

from src.nav import screens as S
from src.device import Screen

from harness import privacy
from harness.world import World, signature

HERE = os.path.dirname(os.path.abspath(__file__))
# DNA_WORLD points at another recording, e.g. a fresh one to compare with the current one
WORLD = os.environ.get('DNA_WORLD') or os.path.join(HERE, 'world')
FIXTURES = os.path.join(HERE, 'fixtures')

# fixture -> (screen, expected info); the fixtures come from capture_fixtures.py
EXPECTED = {
    'world': ('world', {}),
    'main_menu': ('main_menu', {}),
    'menu_bag': ('menu', {'name': '背包'}),
    'menu_map': ('menu', {'name': '地图'}),
    'menu_forge': ('menu', {'name': '铸造'}),
    'book_today': ('book', {'section': '今日行程'}),
    'book_boss': ('book', {'section': '梦魔残声'}),
    'book_maze': ('book', {'section': '歧路足音'}),
    'page_maze': ('page', {'name': '迷津'}),
    'page_boss': ('page', {'name': 'boss_map'}),
    'commission_tasks': ('commission', {'tab': '委托'}),
    'commission_letters': ('commission', {'tab': '委托密函'}),
    'commission_bounty': ('commission', {'tab': '悬赏委托'}),
    'nightbook_lv30_top': ('commission', {'tab': '夜航手册'}),
    'nightbook_lv65_top': ('commission', {'tab': '夜航手册'}),
    'nightbook_lv65_bottom': ('commission', {'tab': '夜航手册'}),
    'start_nightbook_lv30': ('start', {'via': '夜航手册', 'lv': 30, 'auto_on': True, 'auto_rounds': 1}),
    'start_before_run': ('start', {'via': '夜航手册', 'lv': 30, 'auto_on': True}),
    'start_mission_lv60': ('start', {'via': '委托', 'lv': 60, 'auto_on': False}),
    'start_letter': ('start', {'via': '委托密函', 'mode': '驱逐', 'auto_on': False}),
    'manual_popup_before_run': ('manual_popup', {'before_run': True}),
    'manual_popup_between_rounds': ('manual_popup', {'before_run': False}),
    'loading': ('unknown', {}),
    'dungeon_to_objective': ('dungeon', {'to_objective': True}),
    'dungeon_fighting': ('dungeon', {'to_objective': False}),
    'dungeon_menu_nothing_earned': ('dungeon_menu', {'nothing_earned': True}),
    'exit_confirm': ('exit_confirm', {}),
    'round_dialog_auto': ('round_dialog', {'auto': (1, 1)}),
    'round_dialog_auto_done': ('round_dialog', {'auto': None}),
    'result': ('result', {}),
}
SELECTED_LEVEL = {'nightbook_lv30_top': 30, 'nightbook_lv65_top': 65, 'nightbook_lv65_bottom': 65}


def load_fixture(name):
    img = cv2.imdecode(np.fromfile(os.path.join(FIXTURES, name + '.jpg'), dtype=np.uint8), cv2.IMREAD_COLOR)
    with open(os.path.join(FIXTURES, name + '.json'), encoding='utf-8') as f:
        return Screen(img, json.load(f)['items'])


@unittest.skipUnless(os.path.isdir(FIXTURES), 'no screen fixtures')
class TestFixtures(unittest.TestCase):
    def test_every_fixture_classifies(self):
        atlas = S.load_atlas()
        for name, (screen, expected) in EXPECTED.items():
            with self.subTest(fixture=name):
                scr = load_fixture(name)
                found, info = S.classify(scr, atlas)
                self.assertEqual(found, screen)
                for key, value in expected.items():
                    self.assertEqual(info.get(key), value, key)
                if name in SELECTED_LEVEL:
                    self.assertEqual(S.selected_level(scr, info['levels']), SELECTED_LEVEL[name])


@unittest.skipUnless(os.path.exists(os.path.join(WORLD, 'world.json')), 'no recorded world')
class TestRecordedWorld(unittest.TestCase):
    def setUp(self):
        self.world = World.load(WORLD)

    def test_states_still_classify_the_same(self):
        atlas = S.load_atlas()
        for sid, state in self.world.states.items():
            with self.subTest(state=sid):
                scr = Screen(self.world.image(sid), self.world.items(sid))
                screen, info = S.classify(scr, atlas)
                self.assertEqual(signature(scr, screen, info), state['signature'])


# numbers the game shows to everyone: reward amounts, forge costs, maze progress
PUBLIC_NUMBERS = {'30000', '0/36000', '280000'}
# OCR now and then reads the nightbook's +300% drop bonus with digits for the percent sign
DROP_BONUS = re.compile(r'\+300\d{1,2}')


def saved_images():
    return glob.glob(os.path.join(FIXTURES, '*.jpg')) + glob.glob(os.path.join(WORLD, 'states', '*.jpg'))


def saved_texts():
    for path in glob.glob(os.path.join(FIXTURES, '*.json')) + glob.glob(os.path.join(WORLD, 'states', '*.json')):
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        yield path, data['items'] if isinstance(data, dict) else data
    if os.path.exists(os.path.join(WORLD, 'world.json')):
        for sid, state in World.load(WORLD).states.items():
            for items in state.get('regions', {}).values():
                yield sid, items
    if os.path.exists(os.path.join(WORLD, 'trace.json')):
        with open(os.path.join(WORLD, 'trace.json'), encoding='utf-8') as f:
            for k, step in enumerate(json.load(f)):
                for items in step.get('regions', {}).values():
                    yield 'trace step %d' % k, items


class TestPrivacy(unittest.TestCase):
    def test_uid_is_blacked_out_everywhere(self):
        x0, y0, x1, y1 = privacy.UID
        for path in saved_images():
            with self.subTest(image=os.path.basename(path)):
                img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
                h, w = img.shape
                self.assertLess(img[int(y0 * h) + 2:int(y1 * h) - 2, int(x0 * w) + 2:int(x1 * w) - 2].max(), 40)

    def test_no_long_numbers_in_saved_text(self):
        # the nightbook level labels often come out run together, like 2005550
        x0, y0, x1, y1 = S.LEVEL_COLUMN
        for path, items in saved_texts():
            for i in items:
                number = i['t'].replace(',', '')
                if x0 <= i['x'] <= x1 and y0 <= i['y'] <= y1:
                    continue
                if re.search(r'\d{5,}', number) and number not in PUBLIC_NUMBERS and not DROP_BONUS.fullmatch(number):
                    self.fail('%s: %r' % (os.path.basename(path), i['t']))


if __name__ == '__main__':
    unittest.main()
