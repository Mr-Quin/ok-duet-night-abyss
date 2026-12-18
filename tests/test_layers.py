# 我们自己的几层只通过 src.device 接触自动化框架，也不依赖 src.tasks 里的旧任务类
import ast
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OURS = ('src/device', 'src/nav', 'src/preset', 'src/routine', 'src/run', 'src/step', 'src/walk')
FORBIDDEN = ('ok', 'src.tasks')
ADAPTERS = {'src/device/okscript.py'}

# 还没搬完的依赖。搬走一项就从这里删掉一项；不在这里的新依赖会让测试失败
DEBT = {
    ('src/routine/editor_dialog.py', 'ok.ui.qt.tasks.ConfigItemFactory'),
}


def imported_modules(path):
    with open(path, encoding='utf-8') as f:
        tree = ast.parse(f.read(), path)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield node.module


def imports_under(layer):
    for dirpath, _, files in os.walk(os.path.join(ROOT, layer)):
        for name in files:
            if name.endswith('.py'):
                path = os.path.join(dirpath, name)
                rel = os.path.relpath(path, ROOT).replace(os.sep, '/')
                yield from ((rel, mod) for mod in imported_modules(path))


def violations():
    found = set()
    for layer in OURS:
        for dirpath, _, files in os.walk(os.path.join(ROOT, layer)):
            for name in files:
                if not name.endswith('.py'):
                    continue
                rel = os.path.relpath(os.path.join(dirpath, name), ROOT).replace(os.sep, '/')
                if rel in ADAPTERS:
                    continue
                for mod in imported_modules(os.path.join(ROOT, rel)):
                    if any(mod == f or mod.startswith(f + '.') for f in FORBIDDEN):
                        found.add((rel, mod))
    return found


class LayerTest(unittest.TestCase):
    def test_layers_exist(self):
        for layer in OURS:
            self.assertTrue(os.path.isdir(os.path.join(ROOT, layer)), layer)

    def test_no_new_framework_dependencies(self):
        self.assertEqual(set(), violations() - DEBT)

    def test_presets_do_not_reach_up_into_the_routine(self):
        found = {(rel, mod) for rel, mod in imports_under('src/preset')
                 if mod == 'src.routine' or mod.startswith('src.routine.')}
        self.assertEqual(set(), found)

    def test_debt_list_is_current(self):
        self.assertEqual(set(), DEBT - violations(), "这些依赖已经搬走了，从 DEBT 里删掉")


if __name__ == '__main__':
    unittest.main()
