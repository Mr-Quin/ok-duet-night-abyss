# 流程的步骤编辑框：用任务自己的控件改一步的设置，块用表单改；保存后重开还在，任务自己的设置不变
import json
import unittest
from unittest import mock

from PySide6.QtWidgets import QWidget
from ok.test.TaskTestCase import TaskTestCase

from src.config import config
from src.routine.editor_dialog import RoutineEditor
from src.tasks.fullauto import RoutineTask as R
from src.tasks.fullauto.AutoDailyClaimTask import AutoDailyClaimTask
from src.tasks.fullauto.AutoNightbookTask import AutoNightbookTask


class TestRoutineEditor(TaskTestCase):
    task_class = R.RoutineTask
    config = config

    def setUp(self):
        executor = self.task.executor
        self.book = AutoNightbookTask(executor, None)
        self.book.config = {**self.book.default_config, '刷几次': 0}
        self.daily = AutoDailyClaimTask(executor, None)
        self.daily.config = dict(self.daily.default_config)
        patcher = mock.patch.object(executor, 'onetime_tasks', [self.daily, self.book, self.task])
        patcher.start()
        self.addCleanup(patcher.stop)
        # 换成普通 dict，免得测试改写真实的 configs/RoutineTask.json
        saved = self.task.config
        self.task.config = {'步骤': R.DEFAULT_STEPS}
        self.addCleanup(setattr, self.task, 'config', saved)
        self.parent = QWidget()

    def editor(self):
        return RoutineEditor(self.task, self.parent)

    def control(self, editor, key):
        container = editor.settings_area.widget()
        return next(w for w in container.findChildren(QWidget) if getattr(w, 'key', None) == key)

    def test_build_two_steps_save_and_reopen(self):
        editor = self.editor()
        self.assertEqual(editor.list.count(), 1)
        editor.task_box.setCurrentIndex(editor.task_box.findData('preset:自动夜航手册'))
        editor.add_step()
        editor.move(-1)
        self.control(editor, '刷几次').spin_box.setValue(1)
        self.assertEqual(editor.list.item(0).text(), '1. 预设：自动夜航手册（夜航手册 Lv.30 第 1 行，每局 3 轮，打 1 局）')
        self.assertTrue(editor.validate())

        saved = json.loads(self.task.config['步骤'])
        self.assertEqual(saved['steps'], [{'preset': '自动夜航手册', 'overrides': {'刷几次': 1}},
                                          {'task': 'AutoDailyClaimTask', 'overrides': {}}])
        self.assertEqual(self.book.config['刷几次'], 0)

        reopened = self.editor()
        self.assertEqual([reopened.list.item(i).text() for i in range(reopened.list.count())],
                         ['1. 预设：自动夜航手册（夜航手册 Lv.30 第 1 行，每局 3 轮，打 1 局）', '2. 日常领奖（领历练、协会、吟游诗集、声名）'])
        self.assertEqual(self.control(reopened, '刷几次').spin_box.value(), 1)

    def test_touched_value_is_kept_even_when_it_matches_the_task(self):
        editor = self.editor()
        editor.task_box.setCurrentIndex(editor.task_box.findData('preset:自动夜航手册'))
        editor.add_step()
        spin = self.control(editor, '刷几次').spin_box
        spin.setValue(2)
        spin.setValue(0)
        self.assertTrue(editor.validate())
        self.assertEqual(json.loads(self.task.config['步骤'])['steps'][1]['overrides'], {'刷几次': 0})

    def test_reset_clears_the_step_changes(self):
        editor = self.editor()
        editor.task_box.setCurrentIndex(editor.task_box.findData('preset:自动夜航手册'))
        editor.add_step()
        self.control(editor, '刷几次').spin_box.setValue(3)
        editor.reset_step()
        self.assertEqual(editor.list.item(1).text(), '2. 预设：自动夜航手册（夜航手册 Lv.30 第 1 行，每局 3 轮，一直打）')
        self.assertEqual(self.control(editor, '刷几次').spin_box.value(), 0)

    def test_remove_and_empty_routine_is_refused(self):
        editor = self.editor()
        editor.remove_step()
        self.assertEqual(editor.list.count(), 0)
        self.assertFalse(editor.validate())
        self.assertIn('至少要有一步', editor.error.text())
        self.assertEqual(self.task.config['步骤'], R.DEFAULT_STEPS)

    def test_unreadable_steps_start_empty_with_a_message(self):
        self.task.config['步骤'] = '{'
        editor = self.editor()
        self.assertEqual(editor.list.count(), 0)
        self.assertIn('读不出来', editor.error.text())

    def add(self, editor, kind):
        editor.task_box.setCurrentIndex(editor.task_box.findData(kind))
        editor.add_step()
        return editor.form

    def labels(self, editor):
        return [editor.list.item(i).text() for i in range(editor.list.count())]

    def saved(self):
        return json.loads(self.task.config['步骤'])['steps']

    def test_build_a_letter_loop_save_and_reopen(self):
        editor = self.editor()
        editor.list.setCurrentRow(0)
        self.add(editor, 'check')
        loop = self.add(editor, 'loop')
        loop.hours.setValue(10)
        loop.conds.add_row()
        fact, value, _ = loop.conds.rows[0]
        fact.setCurrentText('密函还有')
        value.setCurrentText('否')
        self.add(editor, 'preset:自动夜航手册')
        self.add(editor, 'wait').minutes.setValue(3)
        expected = ['1. 日常领奖（领历练、协会、吟游诗集、声名）', '2. 检查委托密函', '3. 循环（最多 10 小时，或密函用完了）', '    3.1. 预设：自动夜航手册（夜航手册 Lv.30 第 1 行，每局 3 轮，一直打）', '    3.2. 等待 3 分钟']
        self.assertEqual(self.labels(editor), expected)
        self.assertTrue(editor.validate(), editor.error.text())
        self.assertEqual(self.saved(), [
            {'task': 'AutoDailyClaimTask', 'overrides': {}},
            {'check': '委托密函'},
            {'loop': {'hours': 10, 'until': [['密函还有', '否']]},
             'steps': [{'preset': '自动夜航手册', 'overrides': {}}, {'wait': {'minutes': 3}}]},
        ])
        self.assertEqual(self.labels(self.editor()), expected)

    def test_the_nightbook_task_is_no_longer_offered_as_a_task(self):
        editor = self.editor()
        self.assertEqual(editor.task_box.findData('AutoNightbookTask'), -1)

    def test_a_saved_nightbook_task_step_opens_as_a_preset_and_saves_as_one(self):
        self.task.config['步骤'] = json.dumps({'version': 1, 'steps': [
            {'task': 'AutoNightbookTask', 'overrides': {'刷几次': 2}}]})
        editor = self.editor()
        self.assertEqual(self.labels(editor), ['1. 预设：自动夜航手册（夜航手册 Lv.30 第 1 行，每局 3 轮，打 2 局）'])
        self.assertTrue(editor.validate(), editor.error.text())
        self.assertEqual(self.saved(), [{'preset': '自动夜航手册', 'overrides': {'刷几次': 2}}])

    def test_add_a_preset_step_save_and_reopen(self):
        editor = self.editor()
        editor.list.setCurrentRow(0)
        self.add(editor, 'preset:自动夜航手册')
        self.control(editor, '刷几次').spin_box.setValue(1)
        expected = ['1. 日常领奖（领历练、协会、吟游诗集、声名）', '2. 预设：自动夜航手册（夜航手册 Lv.30 第 1 行，每局 3 轮，打 1 局）']
        self.assertEqual(self.labels(editor), expected)
        self.assertTrue(editor.validate(), editor.error.text())
        self.assertEqual(self.saved()[1], {'preset': '自动夜航手册', 'overrides': {'刷几次': 1}})
        reopened = self.editor()
        self.assertEqual(self.labels(reopened), expected)
        reopened.list.setCurrentRow(1)
        reopened.reset_step()
        self.assertEqual(self.labels(reopened)[1], '2. 预设：自动夜航手册（夜航手册 Lv.30 第 1 行，每局 3 轮，一直打）')

    def test_move_a_step_into_and_out_of_a_loop(self):
        editor = self.editor()
        editor.list.setCurrentRow(0)
        self.add(editor, 'loop')
        self.add(editor, 'check')
        editor.list.setCurrentRow(0)
        editor.move(1)
        self.assertEqual(self.labels(editor), ['1. 循环（最多 4 小时）', '    1.1. 检查委托密函', '2. 日常领奖（领历练、协会、吟游诗集、声名）'])
        editor.move_in()
        self.assertEqual(self.labels(editor), ['1. 循环（最多 4 小时）', '    1.1. 检查委托密函', '    1.2. 日常领奖（领历练、协会、吟游诗集、声名）'])
        self.assertEqual(editor.list.currentRow(), 2)
        editor.move_out()
        self.assertEqual(self.labels(editor), ['1. 循环（最多 4 小时）', '    1.1. 检查委托密函', '2. 日常领奖（领历练、协会、吟游诗集、声名）'])

    def test_wait_for_a_condition_and_an_if(self):
        editor = self.editor()
        editor.list.setCurrentRow(0)
        wait = self.add(editor, 'wait')
        wait.mode.setCurrentIndex(1)
        wait.most.setValue(70)
        facts = wait.conds.rows[0][0]
        self.assertEqual([facts.itemText(i) for i in range(facts.count())], ['有无尽委托', '密函还有', '主菜单有红点'])
        when = self.add(editor, 'if')
        when.then.setCurrentText('结束流程')
        fact, value, _ = when.conds.rows[0]
        fact.setCurrentText('上一步结果')
        value.setCurrentText('跳过')
        self.assertEqual(self.labels(editor)[1:], ['2. 等到有无尽委托（每次轮换后检查，最多等 70 分钟）',
                                                   '3. 如果上一步跳过了，则结束流程'])
        self.assertTrue(editor.validate(), editor.error.text())
        self.assertEqual(self.saved()[1:], [
            {'wait': {'until': [['有无尽委托', '是']], 'every': 0, 'most': 70}},
            {'if': [['上一步结果', '跳过']], 'then': '结束流程'},
        ])

    def test_pick_which_check(self):
        editor = self.editor()
        editor.list.setCurrentRow(0)
        form = self.add(editor, 'check')
        self.assertEqual([form.what.itemText(i) for i in range(form.what.count())], ['委托密函', '主菜单红点'])
        form.what.setCurrentText('主菜单红点')
        self.assertEqual(self.labels(editor)[1], '2. 检查主菜单红点')
        self.assertTrue(editor.validate(), editor.error.text())
        self.assertEqual(self.saved()[1], {'check': '主菜单红点'})
        self.assertEqual(self.labels(self.editor())[1], '2. 检查主菜单红点')

    def test_tell_a_check_which_column_and_mode(self):
        editor = self.editor()
        editor.list.setCurrentRow(0)
        form = self.add(editor, 'check')
        self.assertEqual([form.args['密函'].itemText(i) for i in range(form.args['密函'].count())],
                         ['角色', '武器', '魔之楔', '任意'])
        self.assertEqual(form.args['密函'].currentText(), '任意')
        form.args['密函委托'].setCurrentText('扼守')
        self.assertEqual(self.labels(editor)[1], '2. 检查委托密函（密函委托：扼守）')
        self.assertTrue(editor.validate(), editor.error.text())
        self.assertEqual(self.saved()[1], {'check': '委托密函', 'with': {'密函委托': '扼守'}})
        reopened = self.editor()
        reopened.list.setCurrentRow(1)
        self.assertEqual(reopened.form.args['密函委托'].currentText(), '扼守')
        reopened.form.args['密函委托'].setCurrentText('任意')
        self.assertEqual(self.labels(reopened)[1], '2. 检查委托密函')
        self.assertTrue(reopened.validate(), reopened.error.text())
        self.assertEqual(self.saved()[1], {'check': '委托密函'})

    def test_a_check_without_settings_hides_them(self):
        editor = self.editor()
        editor.list.setCurrentRow(0)
        form = self.add(editor, 'check')
        form.args['密函委托'].setCurrentText('扼守')
        form.what.setCurrentText('主菜单红点')
        self.assertTrue(form.args['密函委托'].isHidden())
        self.assertTrue(editor.validate(), editor.error.text())
        self.assertEqual(self.saved()[1], {'check': '主菜单红点'})

    def test_a_wait_tells_its_check_which_column(self):
        editor = self.editor()
        editor.list.setCurrentRow(0)
        wait = self.add(editor, 'wait')
        wait.mode.setCurrentIndex(1)
        wait.most.setValue(70)
        wait.args['密函'].setCurrentText('武器')
        self.assertEqual(self.labels(editor)[1], '2. 等到有无尽委托（密函：武器；每次轮换后检查，最多等 70 分钟）')
        self.assertTrue(editor.validate(), editor.error.text())
        self.assertEqual(self.saved()[1], {'wait': {'until': [['有无尽委托', '是']], 'every': 0, 'most': 70,
                                                     'with': {'密函': '武器'}}})
        fact, _, _ = wait.conds.rows[0]
        fact.setCurrentText('主菜单有红点')
        wait.every.setValue(5)
        self.assertTrue(editor.validate(), editor.error.text())
        self.assertEqual(self.saved()[1], {'wait': {'until': [['主菜单有红点', '是']], 'every': 5, 'most': 70}})

    def build_if_with_daily(self, editor):
        editor.list.setCurrentRow(0)
        self.add(editor, 'check').what.setCurrentText('主菜单红点')
        when = self.add(editor, 'if')
        fact, value, _ = when.conds.rows[0]
        fact.setCurrentText('主菜单有红点')
        value.setCurrentText('是')
        when.then.setCurrentText('执行里面的步骤')
        editor.list.setCurrentRow(2)
        self.add(editor, 'AutoDailyClaimTask')

    def test_an_if_with_steps_inside(self):
        editor = self.editor()
        self.build_if_with_daily(editor)
        expected = ['1. 日常领奖（领历练、协会、吟游诗集、声名）', '2. 检查主菜单红点', '3. 如果主菜单有红点，则：',
                    '    3.1. 日常领奖（领历练、协会、吟游诗集、声名）']
        self.assertEqual(self.labels(editor), expected)
        self.assertTrue(editor.validate(), editor.error.text())
        self.assertEqual(self.saved()[2], {'if': [['主菜单有红点', '是']],
                                           'steps': [{'task': 'AutoDailyClaimTask', 'overrides': {}}]})
        self.assertEqual(self.labels(self.editor()), expected)

    def test_an_if_that_still_holds_steps_cannot_end_the_routine(self):
        editor = self.editor()
        self.build_if_with_daily(editor)
        editor.list.setCurrentRow(2)
        editor.form.then.setCurrentText('结束流程')
        self.assertFalse(editor.validate())
        self.assertIn('里还有步骤', editor.error.text())

    def test_move_a_step_into_an_if(self):
        editor = self.editor()
        self.build_if_with_daily(editor)
        editor.list.setCurrentRow(0)
        editor.move(1)
        editor.move(1)
        editor.move_in()
        self.assertEqual(self.labels(editor)[1:], ['2. 如果主菜单有红点，则：', '    2.1. 日常领奖（领历练、协会、吟游诗集、声名）',
                                                   '    2.2. 日常领奖（领历练、协会、吟游诗集、声名）'])

    def test_a_loop_without_a_limit_is_refused(self):
        editor = self.editor()
        editor.list.setCurrentRow(0)
        self.add(editor, 'loop').hours.setValue(0)
        self.add(editor, 'check')
        self.assertFalse(editor.validate())
        self.assertIn('次数、小时或结束时间', editor.error.text())
        self.assertEqual(self.task.config['步骤'], R.DEFAULT_STEPS)

    def test_remove_a_condition(self):
        editor = self.editor()
        editor.list.setCurrentRow(0)
        loop = self.add(editor, 'loop')
        loop.conds.add_row()
        loop.conds.remove_row(0)
        self.assertEqual(loop.conds.rows, [])
        self.assertEqual(editor.list.item(1).text(), '2. 循环（最多 4 小时）')


if __name__ == '__main__':
    unittest.main()
