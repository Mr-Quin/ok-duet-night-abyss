"""Replay a recorded world as a backend, so the navigator can run without the game.

SimBackend treats the world as a graph, so the navigator can be sent to targets in an
order that was never recorded. Inputs are buffered until the navigator next looks at the
screen; they then pick a recorded transition, and inputs never recorded from that screen
raise Unexplored, meaning the recording does not cover that path.
"""
import cv2

from src.device import Device, Screen

from harness.world import World


class Unexplored(AssertionError):
    def __init__(self, world, state, actions):
        info = world.states.get(state, {})
        super().__init__('no recorded transition from %s (%s) for %s' % (state, info.get('signature'), actions))


class Recorded(Device):
    """Inputs go into a buffer that the recorded world is checked or advanced against."""

    def click(self, x, y):
        self.buffer.append(('click', x, y))

    def drag(self, x0, y0, x1, y1):
        self.buffer.append(('drag', x0, y0, x1, y1))

    def key(self, name, hold=None):
        self.buffer.append(('key', name))

    def scroll(self, x, y, notches):
        self.buffer.append(('scroll', notches))

    def sleep(self, seconds):
        pass

    def thumb(self):
        return cv2.resize(cv2.cvtColor(self.frame(), cv2.COLOR_BGR2GRAY), (32, 18)).astype('int16')


class SimBackend(Recorded):
    def __init__(self, world, start):
        self.world = world if isinstance(world, World) else World.load(world)
        self.state = start
        self.buffer = []
        self.tries = {}
        self.path = [start]

    def frame(self):
        return self.world.image(self.state)

    def ocr(self, img):
        return self.world.items(self.state)

    def _advance(self):
        actions, self.buffer = self.buffer, []
        # with nothing sent, the screen may still move on by itself (a loading screen ending)
        outcomes = self.world.outcomes(self.state, actions)
        if not outcomes:
            if actions:
                raise Unexplored(self.world, self.state, actions)
            return
        # repeating an input that has several recorded outcomes tries them in turn, the way
        # retrying an ignored key in the game eventually gets through
        key = (self.state, repr(actions))
        tries = self.tries.get(key, 0)
        self.tries[key] = tries + 1
        nxt = outcomes[tries % len(outcomes)]
        if nxt != self.state:
            self.state = nxt
            self.path.append(nxt)

    def ocr_region(self, scr, x0, y0, x1, y1, scale=2.0):
        return self.world.region(self.state, (x0, y0, x1, y1))

    def read(self):
        self._advance()
        return Screen(self.world.image(self.state), self.world.items(self.state))

    def settle(self, before, *args, **kwargs):
        self._advance()
        return True

    def screens(self):
        return [self.world.states[s]['screen'] for s in self.path]
