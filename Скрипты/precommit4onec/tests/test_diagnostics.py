"""Regression of the user's log: legacy config, vendor code and actionable output."""
import json
import shutil
import subprocess
import unittest
import test_bsl_scope as scope


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.f = scope.ScopeTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)

    def put(self, text, path='cf/CommonModules/Vendor/Ext/Module.bsl'):
        return self.f.put(path, text, bom=True)

    def run_rules(self, rules, ok=True):
        result = self.f.run_rules(rules)
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result.stdout

    def vendor_and_own(self):
        lines = ['Процедура Vendor()'] + ['']*367
        lines[349] = '//' + 'v'*121
        lines[365] = '//' + 'v'*121
        lines.append('КонецПроцедуры\n')
        vendor = '\n'.join(lines)
        return vendor, 'Процедура Мечел_Own()\nА = 1;   \nКонецПроцедуры'

    def test_missing_scope_never_checks_vendor_lines_350_and_366(self):
        del self.f.settings['ОбластьОбработки']
        vendor, own = self.vendor_and_own()
        file = self.put(vendor + own)
        log = self.run_rules(['ПроверкаДлиныСтрок', 'УдалениеЛишнихКонцевыхПробелов'])
        self.assertTrue(file.read_bytes().endswith(own.replace('1;   ', '1;').encode()))
        self.assertTrue(file.read_bytes().startswith(b'\xef\xbb\xbf' + vendor.encode()))
        self.assertIn('блок ОбластьОбработки отсутствует', log)
        self.assertIn('только методы с префиксами: Мечел_Own', log)
        self.assertNotIn('длина 123', log)
        self.assertEqual(log.count('Область BSL: ' + str(file)), 1)

    def test_missing_scope_in_selected_global_config_is_safe(self):
        del self.f.settings['ОбластьОбработки']
        self.f.settings['ГлобальныеСценарии'] = ['ПроверкаДлиныСтрок.os']
        package = self.f.repo/'package'
        shutil.copytree(scope.ROOT/'src', package/'src')
        global_cfg = package/'v8config.json'
        global_cfg.write_text(json.dumps(self.f.cfg, ensure_ascii=False), encoding='utf-8')
        vendor, own = self.vendor_and_own()
        file = self.put(vendor + own)
        before = file.read_bytes()
        result = subprocess.run([scope.OSCRIPT, '-encoding=utf-8', str(package/'src/main.os'),
                                 'exec-rules', str(self.f.repo)],
                                capture_output=True, encoding='utf-8', timeout=45)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(before, file.read_bytes())
        self.assertIn('Используем глобальные настройки', result.stdout)
        self.assertIn('Файл настроек: ' + str(global_cfg), result.stdout)

    def test_empty_scope_is_filled_and_explicit_custom_prefixes_are_respected(self):
        vendor = 'Процедура Vendor()\n//'+ 'v'*130 + '\nКонецПроцедуры\n'
        file = self.put(vendor + 'Процедура Наш_Test()\nА = 1;   \nКонецПроцедуры')
        self.f.settings['ОбластьОбработки'] = {'ПрефиксыСобственныхОбъектов': ['Наш_']}
        self.run_rules(['УдалениеЛишнихКонцевыхПробелов', 'ПроверкаДлиныСтрок'])
        self.assertTrue(file.read_bytes().startswith(b'\xef\xbb\xbf' + vendor.encode()))
        self.assertIn(b'1;\n', file.read_bytes())

    def test_missing_scope_still_excludes_controlled_extension_method(self):
        del self.f.settings['ОбластьОбработки']
        protected = '&ИзменениеИКонтроль("Old")\nПроцедура Old()\n//' + 'x'*130 + '\nКонецПроцедуры\n'
        file = self.put(protected + 'Процедура New()\nА = 1;   \nКонецПроцедуры', 'cfe/Mechel/CommonModules/Module/Ext/Module.bsl')
        self.run_rules(['УдалениеЛишнихКонцевыхПробелов', 'ПроверкаДлиныСтрок'])
        self.assertTrue(file.read_bytes().startswith(b'\xef\xbb\xbf' + protected.encode()))
        self.assertIn(b'1;\n', file.read_bytes())

    def test_cf_never_inherits_extension_marker(self):
        self.put('<Properties><ConfigurationExtensionPurpose>Customization</ConfigurationExtensionPurpose></Properties>', 'cf/Configuration.xml')
        vendor, own = self.vendor_and_own()
        self.put(vendor + own)
        self.run_rules(['ПроверкаДлиныСтрок'])

    def test_cf_source_root_with_trailing_separator_is_not_extension(self):
        self.f.settings['ГлобальныеСценарии'] = ['ПроверкаДлиныСтрок.os']
        (self.f.repo/'v8config.json').write_text(json.dumps(self.f.cfg, ensure_ascii=False), encoding='utf-8')
        self.put('<Properties><ConfigurationExtensionPurpose>Customization</ConfigurationExtensionPurpose></Properties>', 'cf/Configuration.xml')
        vendor, own = self.vendor_and_own()
        self.put(vendor + own)
        result = subprocess.run([scope.OSCRIPT, '-encoding=utf-8', str(scope.ROOT/'src/main.os'),
                                 'exec-rules', str(self.f.repo), '-source-dir', 'src/cf/'],
                                capture_output=True, encoding='utf-8', timeout=45)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_length_output_contains_context_action_and_no_stack_repetition(self):
        file = self.put('Процедура Мечел_Own()\n//' + 'x'*121 + '\nКонецПроцедуры')
        log = self.run_rules(['ПроверкаДлиныСтрок'], ok=False)
        self.assertIn(str(file) + ':2: длина 123', log)
        self.assertIn('превышение на 3 симв.', log)
        self.assertIn('Метод: Мечел_Own', log)
        self.assertIn('Код: //' + 'x'*121, log)
        self.assertIn('сократите строку минимум на 3 симв.', log)
        self.assertIn('Что сделать:', log)
        self.assertIn('precommit4onec:std444-ignore', log)
        self.assertEqual(log.count('[ПроверкаДлиныСтрок]'), 1)
        self.assertNotIn('{Модуль ', log)
        self.assertNotIn('возникли исключения', log)

    def test_extension_detection_never_reads_above_source_root(self):
        self.f.settings['ГлобальныеСценарии'] = ['ПроверкаДлиныСтрок.os']
        (self.f.repo/'v8config.json').write_text(json.dumps(self.f.cfg, ensure_ascii=False), encoding='utf-8')
        (self.f.repo/'Configuration.xml').write_text('<Properties><ConfigurationExtensionPurpose>Customization</ConfigurationExtensionPurpose></Properties>', encoding='utf-8')
        vendor, own = self.vendor_and_own()
        self.put(vendor + own, 'Standalone/CommonModules/Vendor/Ext/Module.bsl')
        result = subprocess.run([scope.OSCRIPT, '-encoding=utf-8', str(scope.ROOT/'src/main.os'),
                                 'exec-rules', str(self.f.repo), '-source-dir', 'src/Standalone/'],
                                capture_output=True, encoding='utf-8', timeout=45)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('только методы с префиксами: Мечел_Own', result.stdout)

    def test_duplicate_output_preserves_case_and_exact_original_line_numbers(self):
        source = ('Процедура Vendor()\nКонецПроцедуры\n\n'
                  'Асинх Функция Мечел_Test()\nКонецФункции\n\n\n'
                  'Функция мечел_test()\nКонецФункции')
        file = self.put(source)
        log = self.run_rules(['ПроверкаДублейПроцедурИФункций'], ok=False)
        self.assertIn(str(file) + ':4: объявление Мечел_Test', log)
        self.assertIn(str(file) + ':8: объявление Мечел_Test', log)
        self.assertIn('объявлений: 2', log)
        self.assertIn('ветвях #Если', log)
        self.assertEqual(log.count('Найдены неуникальные имена методов'), 1)
        self.assertEqual(log.count('[ПроверкаДублейПроцедурИФункций]'), 1)
        self.assertNotIn('{Модуль ', log)

    def test_multiple_errors_are_reported_once_and_execution_remains_failed(self):
        self.put('Процедура Мечел_A()\n//' + 'x'*121 + '\nКонецПроцедуры\nПроцедура Мечел_A()\nКонецПроцедуры')
        log = self.run_rules(['ПроверкаДлиныСтрок', 'ПроверкаДублейПроцедурИФункций'], ok=False)
        self.assertEqual(log.count('[ПроверкаДлиныСтрок]'), 1)
        self.assertEqual(log.count('[ПроверкаДублейПроцедурИФункций]'), 1)
        self.assertIn('Сообщений об ошибках: 2', log)

    def test_precommit_prints_next_action_without_staging_failed_changes(self):
        file = self.put('Процедура Мечел_A()\n//' + 'x'*121 + '\nКонецПроцедуры')
        for args in [['init', '-q'], ['add', 'src']]:
            subprocess.run(['git', '-C', str(self.f.repo), *args], check=True, capture_output=True)
        result = self.f.run_rules(['ПроверкаДлиныСтрок'], command='precommit')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Коммит остановлен', result.stdout)
        self.assertIn('git add', result.stdout)
        self.assertEqual(result.stdout.count('[ПроверкаДлиныСтрок]'), 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
