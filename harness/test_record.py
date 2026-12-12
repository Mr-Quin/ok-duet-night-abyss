"""Record from the recorded world itself, so record() runs without the game.

    python -m unittest harness.test_record
"""
import json
import os
import shutil
import tempfile
import unittest

from harness.record_world import record
from harness.sim import SimBackend, Unexplored
from harness.world import World

HERE = os.path.dirname(os.path.abspath(__file__))
WORLD = os.environ.get('DNA_WORLD') or os.path.join(HERE, 'world')


@unittest.skipUnless(os.path.exists(os.path.join(WORLD, 'world.json')), 'no recorded world')
class TestRecord(unittest.TestCase):
    def setUp(self):
        self.world = World.load(WORLD)
        self.home = next(sid for sid, s in self.world.states.items() if s['screen'] == 'world')
        self.out = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.out, ignore_errors=True)

    def test_a_recording_is_saved_even_when_it_stops_early(self):
        # 录到一半走不下去时，已经录下的也要存好
        lines = []
        try:
            record(SimBackend(self.world, self.home), self.out, 8, seed=3,
                   cache=os.path.join(WORLD, 'nav_cache_start.json'), log=lines.append)
        except Unexplored:
            pass
        copy = World.load(self.out)
        self.assertTrue(copy.states)
        known = {s['signature'] for s in self.world.states.values()}
        for state in copy.states.values():
            self.assertIn(state['signature'], known)
        with open(os.path.join(self.out, 'plan.json'), encoding='utf-8') as f:
            plan = json.load(f)
        self.assertIn(plan['start'], copy.states)
        self.assertTrue(os.path.exists(os.path.join(self.out, 'trace.json')))
        self.assertTrue(lines[-1].startswith('states '))


if __name__ == '__main__':
    unittest.main()
