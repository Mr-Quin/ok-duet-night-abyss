# 预设：块报出结果，按数据里写的去处走到下一个块；自动夜航手册的进关卡、没密函、领奖
import unittest

from src.nav import Letter, Mission, NavError, Nightbook, NoLetters, NoSuchEntry, NotOffered
from src.nav import text_zh as T
from src.preset import nightbook as B
from src.preset import catalog
from src.preset.engine import Engine
from src.preset.graph import Preset, PresetError, read
from src.run.loop import GaveUpTooOften, RunLost, UnsupportedMission
from src.step.params import Param, Signature
from src.step.result import ENDLESS as ENDLESS_FACT, LETTERS_LEFT, Failed


def kinds(**outcomes):
    """每个块按顺序报出给定的结果，记下跑过哪些块和拿到的参数。"""
    seen = []

    def make(name, results):
        results = list(results)

        def block(run, **args):
            seen.append((name, args))
            return results.pop(0) if len(results) > 1 else results[0]
        return block
    return {name: make(name, results) for name, results in outcomes.items()}, seen


class Stub:
    why = ''

    def __init__(self):
        self.facts = {}

    def note(self, failed=False):
        return '失败前' if failed else '经过'


class TestGraph(unittest.TestCase):

    def test_follows_outcomes_until_an_end(self):
        k, seen = kinds(a=['再来', '好了'], b=['回去'])
        raw = {'start': 'A', 'blocks': {'A': {'do': 'a', 'on': {'再来': 'B', '好了': '完成'}},
                                        'B': {'do': 'b', 'on': {'回去': 'A'}}}}
        self.assertEqual(Preset(raw, k).run(Stub(), {}).outcome, '跑了')
        self.assertEqual([n for n, _ in seen], ['a', 'b', 'a'])

    def test_arguments_can_come_from_settings(self):
        k, seen = kinds(a=['好了'])
        raw = {'start': 'A', 'blocks': {'A': {'do': 'a', 'with': {'次数': '$刷几次', '固定': 3},
                                              'on': {'好了': '跳过'}}}}
        self.assertEqual(Preset(raw, k).run(Stub(), {'刷几次': 5}).outcome, '跳过')
        self.assertEqual(seen, [('a', {'次数': 5, '固定': 3})])

    def test_the_result_carries_what_the_blocks_saw_and_did(self):
        k, _ = kinds(a=['好了'])
        run = Stub()
        run.facts['密函还有'] = '是'
        result = Preset({'start': 'A', 'blocks': {'A': {'do': 'a', 'on': {'好了': '完成'}}}}, k).run(run, {})
        self.assertEqual((result.facts, result.note), ({'密函还有': '是'}, '经过'))

    def test_failing_carries_the_reason_the_block_left(self):
        run = Stub()
        run.why = '密函用完了'
        run.facts['密函还有'] = '否'
        k, _ = kinds(a=['不行'])
        raw = {'start': 'A', 'blocks': {'A': {'do': 'a', 'on': {'不行': '失败'}}}}
        with self.assertRaisesRegex(Failed, '密函用完了') as raised:
            Preset(raw, k).run(run, {})
        self.assertEqual((raised.exception.facts, raised.exception.note), ({'密函还有': '否'}, '失败前'))

    def test_an_outcome_with_nowhere_to_go_is_an_error(self):
        k, _ = kinds(a=['怪事'])
        with self.assertRaisesRegex(PresetError, '怪事'):
            Preset({'start': 'A', 'blocks': {'A': {'do': 'a', 'on': {}}}}, k).run(Stub(), {})

    def test_blocks_that_never_end_are_stopped(self):
        k, _ = kinds(a=['再来'])
        with self.assertRaises(PresetError):
            Preset({'start': 'A', 'blocks': {'A': {'do': 'a', 'on': {'再来': 'A'}}}}, k).run(Stub(), {})

    def test_mistakes_in_the_data_are_caught_on_load(self):
        k, _ = kinds(a=['好了'])
        for raw in ({'start': 'X', 'blocks': {'A': {'do': 'a'}}},
                    {'start': 'A', 'blocks': {'A': {'do': 'nope'}}},
                    {'start': 'A', 'blocks': {'A': {'do': 'a', 'on': {'好了': 'B'}}}},
                    {'start': '完成', 'blocks': {'完成': {'do': 'a'}}}):
            with self.subTest(raw=raw), self.assertRaises(PresetError):
                Preset(raw, k)


    def test_with_a_signature_settings_and_references_are_checked_on_load(self):
        k, _ = kinds(a=['好了'])
        sig = Signature([Param('打完领奖', True), Param('来源', '夜航手册', options=('夜航手册',))])
        block = {'do': 'a', 'with': {'领': '$打完领奖'}, 'on': {'好了': '完成'}}
        Preset({'start': 'A', 'settings': {'来源': '夜航手册'}, 'blocks': {'A': block}}, k, sig)
        for raw, text in (({'start': 'A', 'blocks': {'A': dict(block, **{'with': {'领': '$打完领将'}})}}, '打完领将'),
                          ({'start': 'A', 'settings': {'刷几次': 1}, 'blocks': {'A': block}}, '刷几次'),
                          ({'start': 'A', 'settings': {'来源': '密函'}, 'blocks': {'A': block}}, '来源')):
            with self.subTest(raw=raw), self.assertRaisesRegex(PresetError, text):
                Preset(raw, k, sig)


class TestCatalog(unittest.TestCase):

    def test_every_preset_file_loads_with_the_blocks_of_its_task(self):
        found = catalog.presets()
        self.assertIn('自动夜航手册', found)
        self.assertEqual(found['自动夜航手册'].host, 'AutoNightbookTask')

    def test_presets_take_the_parameters_their_kind_declares(self):
        for name, preset in catalog.presets().items():
            with self.subTest(preset=name):
                self.assertEqual(preset.kind, '夜航手册')
                self.assertIs(preset.signature, B.SIGNATURE)

    def test_the_nightbook_parameters_keep_their_defaults(self):
        self.assertEqual(B.SIGNATURE.defaults(), {
            '来源': '夜航手册', '等级': 'Lv.30', '敌人属性': '不改', '第几个': 1, '密函': T.LETTER_COLUMNS[0], '密函委托': '任意',
            '每局轮次': 3, '刷几次': 0, '打完领奖': True})

    def test_the_nightbook_preset_only_plays_and_claims(self):
        self.assertEqual(set(catalog.presets()['自动夜航手册'].blocks), {'跑局', '没有密函', '领奖'})

    def test_the_coin_preset_runs_commission_defence_on_the_nightbook_blocks(self):
        found = catalog.presets()
        coins = found['自动皎皎币']
        self.assertEqual(coins.host, 'AutoNightbookTask')
        self.assertEqual(coins.blocks, found['自动夜航手册'].blocks)
        self.assertEqual(coins.settings, {'来源': '委托 扼守', '等级': 'Lv.70'})

    def test_a_preset_can_reuse_another_and_pin_settings(self):
        base = {'name': '底', 'kind': 'K', 'start': 'A', 'settings': {'来源': '夜航手册', '刷几次': 3},
                'blocks': {'A': {'do': 'a', 'on': {'好了': '完成'}}}}
        files = {'base.json': base,
                 'top.json': {'name': '顶', 'base': 'base.json', 'settings': {'等级': 'Lv.65', '刷几次': 1}}}
        raw = read('top.json', opener=files.__getitem__)
        self.assertEqual(raw['name'], '顶')
        self.assertEqual(raw['blocks'], base['blocks'])
        self.assertEqual(raw['settings'], {'来源': '夜航手册', '等级': 'Lv.65', '刷几次': 1})
        self.assertNotIn('base', raw)


class TestCall(unittest.TestCase):
    """像调函数一样跑预设：设置分层、参数检查、准备在第一个块之前。"""

    SIG = Signature([Param('刷几次', 0), Param('来源', '夜航手册', options=('夜航手册', '委托密函'))])

    def preset(self, settings=None, facts=None):
        self.order, self.started = [], []
        k, _ = kinds(a=['好了'])

        def block(run, **args):
            self.order.append('block')
            return '好了'

        def start(engine, settings):
            self.order.append('start')
            self.started.append(settings)
            return Stub()
        raw = {'name': '测试', 'start': 'A', 'settings': settings or {},
               'blocks': {'A': {'do': 'a', 'on': {'好了': '完成'}}}}
        return Preset(raw, {'a': block}, self.SIG, start=start, facts=facts)

    def engine(self):
        return Engine(nav=None, loop=None, claim=None, checkpoint=None, prepare=lambda: self.order.append('prepare'))

    def test_settings_layer_base_under_the_preset_under_the_arguments(self):
        preset = self.preset({'刷几次': 3, '来源': '委托密函'})
        preset.call({'来源': '夜航手册'}, self.engine(), base={'刷几次': 1, '来源': '委托密函', '超时时间': 90})
        self.assertEqual(self.started, [{'刷几次': 3, '来源': '夜航手册', '超时时间': 90}])

    def test_the_result_is_what_the_blocks_reported(self):
        result = self.preset().call({}, self.engine())
        self.assertEqual((result.outcome, result.note), ('跑了', '经过'))

    def test_prepare_runs_before_the_first_block(self):
        self.preset().call({}, self.engine())
        self.assertEqual(self.order, ['prepare', 'start', 'block'])

    def test_a_bad_argument_value_names_the_key(self):
        for args in ({'刷几次': '1'}, {'来源': '密函'}):
            with self.subTest(args=args), self.assertRaisesRegex(PresetError, next(iter(args))):
                self.preset().call(args, self.engine())
        self.assertEqual(self.order, [])

    def test_an_argument_the_preset_does_not_know_names_the_key(self):
        with self.assertRaisesRegex(PresetError, '没有这个'):
            self.preset().call({'没有这个': 1}, self.engine(), base={'超时时间': 90})

    def test_an_argument_only_the_base_knows_is_passed_on(self):
        self.preset().call({'超时时间': 120}, self.engine(), base={'超时时间': 90})
        self.assertEqual(self.started[0]['超时时间'], 120)

    def test_facts_for_asks_the_kind_with_the_overrides_on_top(self):
        preset = self.preset({'来源': '夜航手册'}, facts=lambda s: ('x',) if s['来源'] == '委托密函' else ())
        self.assertEqual(preset.facts_for({'来源': '委托密函'}), ('x',))
        self.assertEqual(preset.facts_for({}), ())
        self.assertEqual(self.preset().facts_for({}), ())


class Loop:
    def __init__(self, result, runs=()):
        self.result = result
        self.runs = list(runs)

    def run(self):
        if isinstance(self.result, Exception):
            raise self.result


class Nav:
    def __init__(self):
        self.went = []

    def go(self, target):
        self.went.append(type(target).__name__)


class Book:
    """跑自动夜航手册预设；results 是每次进关卡刷完的结果，None 是正常打完。"""
    def __init__(self, target, *results, settings=None):
        self.results = list(results)
        self.settings = dict({'打完领奖': True}, **(settings or {}))
        self.loops, self.claims, self.facts, self.checkpoints = [], 0, {}, []
        self.tallies = []
        self.nav = Nav()
        self.run = B.Run(B.Job(target), self.nav, self.loop, self.claim,
                         lambda slug, text: self.checkpoints.append(text))
        self.facts = self.run.facts

    def loop(self, job, between_runs):
        self.loops.append(between_runs)
        return Loop(self.results.pop(0), self.tallies.pop(0) if self.tallies else ())

    def claim(self):
        self.claims += 1

    def play(self):
        return catalog.presets()['自动夜航手册'].run(self.run, self.settings)


ENDLESS = Letter(T.ENDLESS)


def not_offered(offered=None):
    return NotOffered(None, T.ENDLESS, {'角色': ['驱逐']} if offered is None else offered)


class TestNightbook(unittest.TestCase):

    def test_the_outcome_adds_up_the_runs(self):
        book = Book(ENDLESS, None)
        book.tallies = [[('放弃', 0), ('打完', 20)]]
        self.assertEqual(book.play().note, '打完 1 局（20 轮），放弃 1 局')

    def test_the_outcome_of_a_run_that_never_got_in(self):
        book = Book(ENDLESS, NoLetters(None))
        self.assertEqual(book.play().note, '没有开打')

    def test_a_failed_outcome_leaves_the_lost_run_to_the_error(self):
        book = Book(Nightbook(65, 0), RunLost('第 2 局失败'))
        book.tallies = [[('打完', 50), ('失败', 33)]]
        with self.assertRaises(Failed) as raised:
            book.play()
        self.assertEqual(raised.exception.note, '打完 1 局（50 轮）')

    def test_a_failed_outcome_with_nothing_before_the_loss_says_nothing(self):
        book = Book(Nightbook(65, 0), RunLost('第 1 局失败'))
        book.tallies = [[('失败', 33)]]
        with self.assertRaises(Failed) as raised:
            book.play()
        self.assertEqual(raised.exception.note, '')

    def test_a_failure_before_any_run_says_nothing(self):
        book = Book(Nightbook(65, 0), NavError('没找到关卡'))
        with self.assertRaises(Failed) as raised:
            book.play()
        self.assertEqual(raised.exception.note, '')

    def test_plays_then_claims(self):
        book = Book(Nightbook(60, 0), None)
        self.assertEqual(book.play().outcome, '跑了')
        self.assertEqual((book.loops, book.claims), ([book.claim], 1))

    def test_no_claiming_when_turned_off(self):
        book = Book(Nightbook(60, 0), None, settings={'打完领奖': False})
        book.play()
        self.assertEqual((book.loops, book.claims), ([None], 0))

    def test_a_letter_run_tells_the_routine_letters_were_there(self):
        book = Book(ENDLESS, None)
        book.play()
        self.assertEqual(book.facts, {'有无尽委托': '是', '密函还有': '是'})

    def test_no_commission_skips_without_waiting(self):
        book = Book(ENDLESS, not_offered())
        result = book.play()
        self.assertEqual((result.outcome, result.facts), ('跳过', {'有无尽委托': '否', '密函还有': '是'}))
        self.assertEqual(book.nav.went, [])
        self.assertEqual(len(book.checkpoints), 1)
        self.assertIn('每小时轮换', book.checkpoints[0])
        self.assertEqual(book.claims, 0)

    def test_no_commission_in_one_column_still_says_none_was_found(self):
        book = Book(Letter('扼守/无尽', column='武器'), NotOffered('武器', '扼守/无尽', ['驱离']))
        self.assertEqual(book.play().facts, {'有无尽委托': '否', '密函还有': '是'})

    def test_no_column_with_letters(self):
        book = Book(ENDLESS, not_offered({}))
        self.assertEqual(book.play().facts, {'有无尽委托': '否', '密函还有': '否'})

    def test_running_out_of_letters_skips(self):
        book = Book(ENDLESS, NoLetters(None))
        result = book.play()
        self.assertEqual((result.outcome, result.facts), ('跳过', {'密函还有': '否'}))
        self.assertEqual(book.checkpoints, ['委托密函各栏的密函都用完了，已跳过'])
        self.assertEqual(book.claims, 0)

    def test_running_out_in_one_column_names_it(self):
        book = Book(Letter(T.ENDLESS, column='角色'), NoLetters('角色'))
        book.play()
        self.assertEqual(book.checkpoints, ['委托密函「角色」栏的密函用完了，已跳过'])

    def test_other_stops_fail_with_a_reason_naming_the_target(self):
        cases = ((NoSuchEntry(60, 4, ['甲', '乙']), Nightbook(60, 4), '夜航手册 Lv.60 现在只有 2 行，没有第 5 行'),
                 (UnsupportedMission('勘察/无尽'), Nightbook(30, 0), '夜航手册 Lv.30 第 1 行是「勘察/无尽」'),
                 (GaveUpTooOften('连续放弃 3 局，先停止'), Mission(B.MODE, lv=60), '委托「扼守/无尽」Lv.60：连续放弃 3 局，先停止'),
                 (NavError('没找到委托'), Nightbook(30, 0), '自动导航失败：没找到委托'))
        for error, target, why in cases:
            with self.subTest(why=why), self.assertRaisesRegex(Failed, why):
                Book(target, error).play()


class TestStartAndFacts(unittest.TestCase):

    def test_start_builds_the_run_from_the_engine(self):
        calls, said = [], []
        engine = Engine(nav='nav', loop=lambda job, between, settings: calls.append((job, between, settings)),
                        claim='claim', checkpoint='checkpoint', log=said.append)
        settings = {'来源': '夜航手册', '等级': 'Lv.65', '刷几次': 1}
        run = B.start(engine, settings)
        self.assertEqual((run.job, run.nav, run.claim, run.checkpoint),
                         (B.job_from(settings), 'nav', 'claim', 'checkpoint'))
        run.loop(run.job, 'between')
        self.assertEqual(calls, [(run.job, 'between', settings)])
        self.assertEqual(said, ['导航到 夜航手册 Lv.65 第 1 行'])

    def test_only_letter_targets_write_facts(self):
        self.assertEqual(B.facts({'来源': '委托密函'}), (ENDLESS_FACT, LETTERS_LEFT))
        self.assertEqual(B.facts({'来源': '夜航手册'}), ())
        self.assertEqual(B.facts({'来源': '委托 扼守'}), ())
        self.assertEqual(B.facts({}), ())

    def test_the_catalog_hands_them_to_every_preset(self):
        found = catalog.presets()
        self.assertEqual(found['自动夜航手册'].facts_for({'来源': '委托密函'}), (ENDLESS_FACT, LETTERS_LEFT))
        self.assertEqual(found['自动夜航手册'].facts_for({}), ())
        self.assertEqual(found['自动皎皎币'].facts_for({}), ())


class TestSummary(unittest.TestCase):

    def test_a_nightbook_row(self):
        self.assertEqual(B.summarize({'来源': '夜航手册', '等级': 'Lv.65', '第几个': 1, '每局轮次': 50, '刷几次': 1}),
                         '夜航手册 Lv.65 第 1 行，每局 50 轮，打 1 局')

    def test_a_letter(self):
        settings = {'来源': '委托密函', '密函': '任意', '密函委托': '任意', '每局轮次': 20, '刷几次': 1}
        self.assertEqual(B.summarize(settings), '委托密函「任意」栏的无尽委托，每局 20 轮，打 1 局')

    def test_no_limit_on_runs(self):
        self.assertEqual(B.summarize({'来源': '委托 扼守', '等级': 'Lv.70', '每局轮次': 3, '刷几次': 0}),
                         '委托「扼守/无尽」Lv.70，每局 3 轮，一直打')


    def test_an_element(self):
        settings = {'来源': '委托 探险', '等级': 'Lv.70', '敌人属性': '雷', '每局轮次': 20, '刷几次': 1}
        self.assertEqual(B.summarize(settings), '委托「探险/无尽」Lv.70，敌人属性雷，每局 20 轮，打 1 局')


class TestJobFromSettings(unittest.TestCase):

    def test_each_source(self):
        self.assertEqual(B.job_from({'来源': '夜航手册', '等级': 'Lv.30', '第几个': 2}).target, Nightbook(30, 1))
        self.assertEqual(B.job_from({'来源': '委托 扼守', '等级': 'Lv.60'}).target, Mission(B.MODE, lv=60))
        self.assertEqual(B.job_from({'来源': '委托密函', '密函': '任意', '密函委托': '探险'}).target,
                         Letter('探险/无尽', column=None))

    def test_exploration_from_the_commission_page_with_an_element(self):
        job = B.job_from({'来源': '委托 探险', '等级': 'Lv.70', '敌人属性': '雷'})
        self.assertEqual((job.target, job.element), (Mission('探险/无尽', lv=70), '雷'))

    def test_keeping_the_element_or_coming_another_way_picks_none(self):
        self.assertIsNone(B.job_from({'来源': '委托 扼守', '等级': 'Lv.60', '敌人属性': '不改'}).element)
        self.assertIsNone(B.job_from({'来源': '委托 扼守', '等级': 'Lv.60'}).element)
        self.assertIsNone(B.job_from({'来源': '夜航手册', '敌人属性': '雷'}).element)
        self.assertIsNone(B.job_from({'来源': '委托密函', '敌人属性': '雷'}).element)

    def test_rounds_and_runs(self):
        job = B.job_from({'每局轮次': 0, '刷几次': 4})
        self.assertEqual((job.rounds, job.runs), (1, 4))

    def test_rounds_stop_at_what_the_slider_allows(self):
        self.assertEqual(B.job_from({'每局轮次': 150}).rounds, 99)


if __name__ == '__main__':
    unittest.main()
