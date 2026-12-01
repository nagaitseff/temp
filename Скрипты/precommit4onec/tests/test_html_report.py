"""Non-blocking style checks and a durable, escaped HTML task report."""
import subprocess
import shutil
import json
import re
import unittest
import test_bsl_scope as scope

REPORT = 'precommit4onec-report.html'
LENGTH = 'ПроверкаДлиныСтрок'
BREAKS = 'ПроверкаПереносаВыражений'
WRAP = 'АвтоматическийПереносСтрок'
DUP = 'ПроверкаДублейПроцедурИФункций'


class HTMLReportTests(unittest.TestCase):
    def setUp(self):
        self.f = scope.ScopeTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        for rule in [LENGTH, BREAKS]:
            self.f.settings['НастройкиСценариев'][rule].pop('ПрерыватьКоммит', None)

    def put(self, text, path='cf/CommonModules/Мечел_Report/Ext/Module.bsl'):
        return self.f.put(path, text, bom=True)

    def run_rules(self, rules, ok=True, command='exec-rules'):
        result = self.f.run_rules(rules, command=command)
        self.assertEqual(result.returncode == 0, ok, result.stdout+result.stderr)
        return result.stdout

    def git(self, *args):
        return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', '-C', str(self.f.repo), *args])

    def report(self):
        return (self.f.repo/REPORT).read_text(encoding='utf-8-sig')

    def test_long_line_warns_without_failing_and_creates_html(self):
        self.put('Процедура Test()\n//'+'x'*140+'\nКонецПроцедуры')
        log = self.run_rules([WRAP, LENGTH])
        self.assertIn('ПРЕДУПРЕЖДЕНИЕ', log)
        self.assertIn('коммит не блокируется', log)
        self.assertIn(str(self.f.repo/REPORT), log)
        html = self.report()
        self.assertIn('Коммит не блокируется', html)
        self.assertIn('entry warning', html)
        self.assertIn('Что сделать', html)
        self.assertIn(':2: длина 142', html)

    def test_bad_existing_expression_wrap_is_warning_by_default(self):
        self.put('Процедура Test()\nA = B *\nC;\nКонецПроцедуры')
        self.run_rules([BREAKS])
        self.assertIn('entry warning', self.report())
        self.assertIn('арифметический оператор', self.report())

    def test_opt_in_strict_mode_still_blocks(self):
        self.f.settings['НастройкиСценариев'][LENGTH]['ПрерыватьКоммит'] = True
        self.put('Процедура Test()\n//'+'x'*140+'\nКонецПроцедуры')
        self.run_rules([LENGTH], ok=False)
        self.assertIn('entry error', self.report())
        self.assertIn('Есть блокирующие ошибки', self.report())

    def test_real_errors_keep_blocking_even_with_style_warning(self):
        self.put('Процедура Test()\n//'+'x'*140+'\nКонецПроцедуры\nПроцедура Test()\nКонецПроцедуры')
        self.run_rules([LENGTH, DUP], ok=False)
        html = self.report()
        self.assertIn('entry error', html)
        self.assertIn('entry warning', html)
        self.assertLess(html.index('<article class="entry error'), html.index('<article class="entry warning'))

    def test_precommit_stages_warning_report_and_does_not_block(self):
        file = self.put('Процедура Test()\n//'+'x'*140+'\nКонецПроцедуры')
        self.git('init', '-q')
        self.git('add', 'src')
        self.run_rules([WRAP, LENGTH], command='precommit')
        self.assertEqual(self.git('show', ':'+REPORT), (self.f.repo/REPORT).read_bytes())
        self.assertEqual(self.git('show', ':'+file.relative_to(self.f.repo).as_posix()), file.read_bytes())

    def test_failed_precommit_does_not_stage_report(self):
        self.put('Процедура Test()\nКонецПроцедуры\nПроцедура Test()\nКонецПроцедуры')
        self.git('init', '-q')
        self.git('add', 'src')
        self.run_rules([DUP], ok=False, command='precommit')
        self.assertTrue((self.f.repo/REPORT).exists())
        self.assertNotIn(REPORT.encode(), self.git('diff', '--cached', '--name-only', '-z'))

    def test_exec_rules_never_auto_stages_report(self):
        self.put('Процедура Test()\n//'+'x'*140+'\nКонецПроцедуры')
        self.git('init', '-q')
        self.git('add', 'src')
        self.run_rules([LENGTH])
        self.assertTrue((self.f.repo/REPORT).exists())
        self.assertNotIn(REPORT.encode(), self.git('diff', '--cached', '--name-only', '-z'))

    def test_report_can_be_excluded_from_auto_staging(self):
        self.f.settings['Отчет']['ДобавлятьВИндекс'] = False
        self.put('Процедура Test()\n//'+'x'*140+'\nКонецПроцедуры')
        self.git('init', '-q')
        self.git('add', 'src')
        self.run_rules([LENGTH], command='precommit')
        self.assertTrue((self.f.repo/REPORT).exists())
        self.assertNotIn(REPORT.encode(), self.git('diff', '--cached', '--name-only', '-z'))

    def test_clean_run_does_not_create_report(self):
        self.put('Процедура Test()\nКонецПроцедуры')
        self.run_rules([LENGTH])
        self.assertFalse((self.f.repo/REPORT).exists())

    def test_old_report_is_refreshed_and_deleted_clean_report_stays_deleted(self):
        file = self.put('Процедура Test()\n//'+'x'*140+'\nКонецПроцедуры')
        self.run_rules([LENGTH])
        self.assertIn('entry warning', self.report())
        file.write_text('Процедура Test()\nКонецПроцедуры', encoding='utf-8-sig')
        self.run_rules([LENGTH])
        self.assertIn('Замечаний больше нет', self.report())
        self.assertNotIn('<article class="entry warning', self.report())
        (self.f.repo/REPORT).unlink()
        self.run_rules([LENGTH])
        self.assertFalse((self.f.repo/REPORT).exists())

    def test_generated_html_is_escaped_and_offline(self):
        payload='<script>alert("user-code")</script> & <img src="https://example.invalid/a">'
        self.put('Процедура Test()\n//'+payload*3+'\nКонецПроцедуры')
        self.run_rules([LENGTH])
        html=self.report()
        self.assertIn('&lt;script&gt;alert(&quot;user-code&quot;)', html)
        self.assertNotIn(payload, html)
        self.assertIn("default-src 'none'", html)
        self.assertIn('data-filter="warning"', html)

    def test_foreign_report_file_is_not_overwritten_or_blocking(self):
        file = self.f.repo/REPORT
        file.write_text('user-owned file', encoding='utf-8')
        self.put('Процедура Test()\n//'+'x'*140+'\nКонецПроцедуры')
        log = self.run_rules([LENGTH])
        self.assertEqual(file.read_text(), 'user-owned file')
        self.assertIn('перезапись отменена', log)

    def test_report_cannot_write_outside_repository(self):
        self.f.settings['Отчет']['ПутьКФайлу'] = '../outside.html'
        self.put('Процедура Test()\n//'+'x'*140+'\nКонецПроцедуры')
        log = self.run_rules([LENGTH])
        self.assertIn('HTML-файлом внутри репозитория', log)

    def test_report_can_be_disabled(self):
        self.f.settings['Отчет']['Включен'] = False
        self.put('Процедура Test()\n//'+'x'*140+'\nКонецПроцедуры')
        self.run_rules([LENGTH])
        self.assertFalse((self.f.repo/REPORT).exists())

    def test_report_contains_fixed_and_remaining_items(self):
        self.put('Процедура Test()\nМетод('+', '.join('ДлинныйПараметр'+str(i) for i in range(18))+');\n//'+'x'*140+'\nКонецПроцедуры')
        self.run_rules([WRAP, LENGTH])
        self.assertIn('entry fixed', self.report())
        self.assertIn('entry warning', self.report())
        self.assertIn('Значения литералов', self.report())

    def test_unrelated_commit_preserves_previous_warning(self):
        old = self.put('Процедура Test()\n//'+'x'*140+'\nКонецПроцедуры')
        self.git('init', '-q')
        self.git('add', 'src')
        self.run_rules([LENGTH], command='precommit')
        self.git('-c', 'user.name=Tests', '-c', 'user.email=tests@example.invalid', 'commit', '-qm', 'first')
        self.put('Процедура Other()\nКонецПроцедуры', 'cf/CommonModules/Мечел_Other/Ext/Module.bsl')
        self.git('add', 'src')
        self.run_rules([LENGTH], command='precommit')
        self.assertIn(str(old), self.report())
        self.assertIn('Из предыдущей проверки', self.report())
        self.assertIn('entry warning', self.report())

    def test_checking_other_rule_does_not_erase_length_task(self):
        self.put('Процедура Test()\n//'+'x'*140+'\nКонецПроцедуры')
        self.run_rules([LENGTH])
        self.run_rules([BREAKS])
        self.assertIn('Из предыдущей проверки', self.report())
        self.assertIn(':2: длина 142', self.report())

    def test_task_paths_follow_cloned_repository(self):
        old = self.put('Процедура Test()\n//'+'x'*140+'\nКонецПроцедуры')
        self.run_rules([LENGTH])
        clone = self.f.repo/'clone'
        shutil.copytree(self.f.repo/'src', clone/'src')
        shutil.copyfile(self.f.repo/REPORT, clone/REPORT)
        (clone/'v8config.json').write_text(json.dumps(self.f.cfg, ensure_ascii=False), encoding='utf-8')
        result = subprocess.run([scope.OSCRIPT, '-encoding=utf-8', str(scope.ROOT/'src/main.os'),
                                 'exec-rules', str(clone), '-rules', BREAKS],
                                capture_output=True, encoding='utf-8', timeout=45)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        html=(clone/REPORT).read_text(encoding='utf-8')
        self.assertIn(str(clone/'src'/old.relative_to(self.f.repo/'src')), html)
        self.assertNotIn(str(old), html)
        self.assertIn('Из предыдущей проверки', html)

    def test_deleted_source_drops_previous_task(self):
        file = self.put('Процедура Test()\n//'+'x'*140+'\nКонецПроцедуры')
        self.run_rules([LENGTH])
        file.unlink()
        self.run_rules([LENGTH])
        self.assertIn('Замечаний больше нет', self.report())

    def test_deleted_clean_report_is_not_recreated_in_precommit(self):
        file = self.put('Процедура Test()\n//'+'x'*140+'\nКонецПроцедуры')
        self.git('init', '-q')
        self.git('add', 'src')
        self.run_rules([LENGTH], command='precommit')
        self.git('-c', 'user.name=Tests', '-c', 'user.email=tests@example.invalid', 'commit', '-qm', 'first')
        file.write_text('Процедура Test()\nКонецПроцедуры', encoding='utf-8-sig')
        (self.f.repo/REPORT).unlink()
        self.git('add', '-A')
        self.run_rules([LENGTH], command='precommit')
        self.assertFalse((self.f.repo/REPORT).exists())
        self.assertIn(b'D\x00'+REPORT.encode(), self.git('diff', '--cached', '--name-status', '-z'))

    def test_escaping_does_not_change_machine_readable_file_path(self):
        file = self.put('Процедура Test()\n//'+'x'*140+'\nКонецПроцедуры', 'cf/CommonModules/Мечел_A&B/Ext/Module.bsl')
        self.run_rules([LENGTH])
        html = self.report()
        self.assertIn('Мечел_A&amp;B', html)
        state = json.loads(re.search(r'<script type="application/json" id="precommit4onec-state">(.*?)</script>', html, re.S)[1])
        self.assertEqual(state['Замечания'][0]['Файл'], file.relative_to(self.f.repo).as_posix())

    def test_normal_indented_literal_is_not_reported_as_excluded_query(self):
        self.put('Процедура Test()\n\tСообщить("'+'x'*150+'");\nКонецПроцедуры')
        log = self.run_rules([LENGTH])
        self.assertNotIn('При измерении исключён текст запроса', log)
        self.assertNotIn('При измерении исключён текст запроса', self.report())


if __name__ == '__main__':
    unittest.main(verbosity=2)
