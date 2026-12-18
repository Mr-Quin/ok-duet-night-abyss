import unittest

from src.step.params import Param, ParamError, Signature

SIG = Signature([
    Param('来源', '夜航手册', about='从哪里进', options=('夜航手册', '委托 扼守')),
    Param('刷几次', 0, about='0 为不限'),
    Param('打完领奖', True),
    Param('倍率', 1.0),
])


class TestSignature(unittest.TestCase):

    def test_good_values_pass_and_ints_widen_to_floats(self):
        self.assertEqual(SIG.check({'来源': '委托 扼守', '刷几次': 2, '倍率': 2}),
                         {'来源': '委托 扼守', '刷几次': 2, '倍率': 2.0})

    def test_each_kind_of_mistake_says_what_is_wrong(self):
        for args, text in (({'刷几次X': 1}, '没有设置'),
                           ({'来源': '密函'}, '不在可选项里'),
                           ({'刷几次': '1'}, '应为 int'),
                           ({'刷几次': True}, '应为 int'),
                           ({'打完领奖': 1}, '应为 bool')):
            with self.subTest(args=args), self.assertRaisesRegex(ParamError, text) as raised:
                SIG.check(args)
            self.assertEqual(raised.exception.key, next(iter(args)))

    def test_ranges_come_from_the_param(self):
        sig = Signature([Param('每局轮次', 3, low=1, high=10)])
        with self.assertRaisesRegex(ParamError, '超出 1 到 10'):
            sig.check({'每局轮次': 11})

    def test_it_reads_like_ok_script_config(self):
        self.assertEqual(SIG.defaults(), {'来源': '夜航手册', '刷几次': 0, '打完领奖': True, '倍率': 1.0})
        self.assertEqual(SIG.types(), {'来源': {'type': 'drop_down', 'options': ['夜航手册', '委托 扼守']}})
        self.assertEqual(SIG.descriptions(), {'来源': '从哪里进', '刷几次': '0 为不限'})

    def test_it_can_be_read_back_from_ok_script_config(self):
        sig = Signature.from_config({'来源': '夜航手册', '每局轮次': 3},
                                    {'来源': {'type': 'drop_down', 'options': ['夜航手册']},
                                     '每局轮次': {'min': 1, 'max': 10}},
                                    {'来源': '从哪里进'})
        self.assertEqual(sig.params['来源'], Param('来源', '夜航手册', about='从哪里进', options=('夜航手册',)))
        self.assertEqual(sig.params['每局轮次'], Param('每局轮次', 3, low=1, high=10))
