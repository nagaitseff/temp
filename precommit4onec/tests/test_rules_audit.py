"""Regressions found while auditing every built-in rule, including disabled ones."""
from pathlib import Path
import subprocess
import unittest
import test_bsl_scope as scope


class RulesAuditTests(unittest.TestCase):
    def setUp(self):
        self.f = scope.ScopeTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.f.settings['ОтключенныеСценарии'] = []

    def put(self, text, path='cf/CommonModules/Мечел_Our/Ext/Module.bsl'):
        return self.f.put(path, text, bom=True)

    def run_rules(self, rules, ok=True):
        result = self.f.run_rules(rules)
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result

    def test_all_builtins_load_even_if_currently_disabled(self):
        # Keep the selection nonempty so the CLI actually loads every rule.
        self.f.put('cf/Template.xml', '<Template/>')
        rules = [p.stem for p in (scope.ROOT/'src/СценарииОбработки').glob('*.os') if p.stem != 'ШаблонСценария']
        self.assertEqual(len(rules), 26)
        self.run_rules(rules)

    def test_letter_in_bsl_warns_without_changes_and_preserves_original_lines(self):
        protected = '&ИзменениеИКонтроль("Old")\r\nПроцедура Old()\r\n// защищ\u0451нный\r\nКонецПроцедуры\r\n'
        own = ('#Область Отч\u0451т\r\nПроцедура Мечел_П\u0451тр()\r\n'
               '    // \u0401лка\r\n    Имя = "квартал\u0451м";\r\nКонецПроцедуры\r\n#КонецОбласти\r\n')
        file = self.put(protected + own, 'cfe/Ext/CommonModules/Module/Ext/Module.bsl')
        before = file.read_bytes()
        result = self.run_rules(['ЗаменаБуквыСДвумяТочками'])
        self.assertEqual(file.read_bytes(), before)
        self.assertIn('Внимание:', result.stdout)
        self.assertIn('коммит не блокируется', result.stdout)
        self.assertIn(f'{file}:8:', result.stdout)
        self.assertNotIn(f'{file}:3:', result.stdout)
        report = (self.f.repo/'precommit4onec-report.html').read_text(encoding='utf-8-sig')
        self.assertIn('entry warning',report)
        self.assertIn('Что сделать',report)
        self.assertNotIn('entry fixed',report)
        result = self.run_rules(['ЗаменаБуквыСДвумяТочками'])
        self.assertEqual(file.read_bytes(),before)
        self.assertIn('Внимание:',result.stdout)

    def test_letter_in_vendor_bsl_warns_only_for_owned_methods(self):
        text = ('Процедура Вендор()\r\n// Ёлка вендора\r\nКонецПроцедуры\r\n'
                'Процедура Мечел_Наш()\r\n// учёт\r\nКонецПроцедуры\r\n')
        file = self.put(text,'cf/CommonModules/Vendor/Ext/Module.bsl')
        before = file.read_bytes()
        result = self.run_rules(['ЗаменаБуквыСДвумяТочками'])
        self.assertEqual(file.read_bytes(),before)
        self.assertIn(f'{file}:5:6:',result.stdout)
        self.assertNotIn(f'{file}:2:',result.stdout)

    def test_letter_bsl_warning_does_not_block_precommit_and_clears_when_fixed(self):
        file = self.put('Процедура Наш()\r\n// учёт Ёлка\r\nКонецПроцедуры\r\n')
        self.f.ok(subprocess.run(['git','-c','core.fsmonitor=false','init','-q',str(self.f.repo)],capture_output=True))
        for key,value in [('core.fsmonitor','false'),('core.quotePath','false'),('core.autocrlf','false')]:
            subprocess.run(['git','-C',str(self.f.repo),'config',key,value],check=True,capture_output=True,timeout=10)
        self.f.ok(subprocess.run(['git','-c','core.fsmonitor=false','-C',str(self.f.repo),'add','src'],capture_output=True))
        before = file.read_bytes()
        result = self.f.run_rules(['ЗаменаБуквыСДвумяТочками'],command='precommit')
        self.f.ok(result)
        self.assertEqual(file.read_bytes(),before)
        indexed = subprocess.check_output(['git','-c','core.fsmonitor=false','-C',str(self.f.repo),'show',':src/cf/CommonModules/Мечел_Our/Ext/Module.bsl'])
        self.assertEqual(indexed,before)
        report = self.f.repo/'precommit4onec-report.html'
        self.assertIn('entry warning',report.read_text(encoding='utf-8-sig'))
        file.write_bytes(before.replace('учёт Ёлка'.encode(),'учет Елка'.encode()))
        self.run_rules(['ЗаменаБуквыСДвумяТочками'])
        self.assertNotIn('entry warning',report.read_text(encoding='utf-8-sig'))

    def test_letter_xml_replacement_preserves_case_and_base_form(self):
        # A warning makes the HTML report persist, together with XML auto-fixes.
        self.put('Процедура Наш()\r\n// учёт\r\nКонецПроцедуры\r\n')
        snapshot = '<BaseForm><Form><Title>Учёт Ёлка</Title></Form></BaseForm>'
        source = '<Form><Name>Мечел_Форма</Name><Title>Учёт Ёлка</Title>'+snapshot+'</Form>'
        file = self.put(source,'cf/CommonForms/Vendor/Ext/Form.xml')
        before = file.read_bytes()
        result = self.run_rules(['ЗаменаБуквыСДвумяТочками'])
        expected = source.replace('<Title>Учёт Ёлка</Title>','<Title>Учет Елка</Title>',1)
        self.assertEqual(file.read_bytes(),before[:3]+expected.encode())
        self.assertIn('выполнено 2 замен',result.stdout)
        self.assertIn('entry fixed',(self.f.repo/'precommit4onec-report.html').read_text(encoding='utf-8-sig'))
        self.run_rules(['ЗаменаБуквыСДвумяТочками'])
        self.assertEqual(file.read_bytes(),before[:3]+expected.encode())

    def test_letter_only_in_base_form_does_not_produce_false_fix(self):
        source = '<Form><Name>Мечел_Форма</Name><BaseForm><Form><Title>Учёт Ёлка</Title></Form></BaseForm></Form>'
        file = self.put(source,'cfe/Our/CommonForms/Vendor/Ext/Form.xml')
        before = file.read_bytes()
        result = self.run_rules(['ЗаменаБуквыСДвумяТочками'])
        self.assertEqual(file.read_bytes(),before)
        self.assertNotIn('выполнено',result.stdout)
        self.assertFalse((self.f.repo/'precommit4onec-report.html').exists())

    def test_letter_rule_skips_vendor_xml_templates_and_non_supported_formats(self):
        cases = [
            ('cf/CommonForms/Vendor/Ext/Form.xml','<Form><Title>Учёт Ёлка</Title></Form>'),
            ('cf/CommonForms/Мечел_Our/Ext/Template.xml','<Form><Title>Учёт Ёлка</Title></Form>'),
            ('cf/CommonForms/Мечел_Our/Ext/Module.os','Учёт Ёлка'),
            ('cf/CommonForms/Мечел_Our/Ext/Form.mdo','Учёт Ёлка'),
            ('cf/CommonForms/Мечел_Our/Ext/Form.form','Учёт Ёлка'),
        ]
        files = [(self.put(text,path),text) for path,text in cases]
        self.run_rules(['ЗаменаБуквыСДвумяТочками'])
        for file,text in files:
            self.assertEqual(file.read_bytes()[3:],text.encode())
        self.assertFalse((self.f.repo/'precommit4onec-report.html').exists())

    def test_length_boundary_and_tabs(self):
        file = self.put('Процедура Test()\n//' + 'x'*118 + '\nКонецПроцедуры')
        self.run_rules(['ПроверкаДлиныСтрок'])
        file = self.put('Процедура Test()\n//' + 'x'*119 + '\nКонецПроцедуры')
        before = file.read_bytes()
        result = self.run_rules(['ПроверкаДлиныСтрок'], ok=False)
        self.assertIn(':2: длина 121', result.stdout)
        self.assertEqual(file.read_bytes(), before)
        self.put('Процедура Test()\n\t//' + 'x'*115 + '\nКонецПроцедуры')
        result = self.run_rules(['ПроверкаДлиныСтрок'], ok=False)
        self.assertIn('табуляция=4', result.stdout)

    def test_length_ignores_vendor_and_controlled_methods(self):
        text = ('Процедура Vendor()\n//' + 'v'*150 + '\nКонецПроцедуры\n'
                'Процедура Мечел_Own()\nКонецПроцедуры')
        self.put(text, 'cf/CommonModules/Vendor/Ext/Module.bsl')
        protected = '&ИзменениеИКонтроль("Old")\nПроцедура Old()\n//' + 'x'*150 + '\nКонецПроцедуры\n'
        self.put(protected + 'Процедура Own()\nКонецПроцедуры', 'cfe/Ext/CommonModules/Module/Ext/Module.bsl')
        self.run_rules(['ПроверкаДлиныСтрок'])

    def test_justified_exception_is_one_physical_line(self):
        text = 'Процедура Test()\n// precommit4onec:std444-ignore URL без допустимого переноса\nURL = "https://' + 'a'*150 + '";\nКонецПроцедуры'
        self.put(text)
        self.run_rules(['ПроверкаДлиныСтрок'])
        self.put(text.replace('КонецПроцедуры', '//' + 'x'*121 + '\nКонецПроцедуры'))
        self.run_rules(['ПроверкаДлиныСтрок'], ok=False)

    def test_string_cannot_disable_length_check(self):
        self.put('Процедура Test()\nТекст = "начало\n|// precommit4onec:std444-ignore причина\n|' + 'a'*130 + '";\nКонецПроцедуры')
        self.run_rules(['ПроверкаДлиныСтрок'], ok=False)

    def test_wrap_logic_and_arithmetic(self):
        for statement in ['Если A И\nB Тогда\nКонецЕсли;', 'A = B *\nC;']:
            with self.subTest(statement=statement):
                self.put('Процедура Test()\n' + statement + '\nКонецПроцедуры')
                self.run_rules(['ПроверкаПереносаВыражений'], ok=False)
        self.put('Процедура Test()\nЕсли A\n    И B Тогда\nКонецЕсли;\nA = B\n    * C;\nКонецПроцедуры')
        self.run_rules(['ПроверкаПереносаВыражений'])

    def test_concat_and_native_formatter_are_permitted(self):
        self.put('Процедура Test()\nТекст = Части +\n    ДругиеЧасти;\nFoo(\n    A,\n    B\n);\nТекст = "запрос\n|И\n|A *\n|";\nКонецПроцедуры')
        self.run_rules(['ПроверкаПереносаВыражений'])

    def test_auto_fixes_run_before_length_checks(self):
        file = self.put('Процедура Test()\nA = 1;' + ' '*140 + '\nКонецПроцедуры')
        self.run_rules(['ПроверкаДлиныСтрок', 'УдалениеЛишнихКонцевыхПробелов'])
        self.assertNotIn(b' '*140, file.read_bytes())

    def test_cosmetic_rules_preserve_multiline_literal_values(self):
        literal = 'Текст = "открытая строка   \n|Foo()Экспорт   \n|закрытие";'
        file = self.put('Процедура Test()\n' + literal + '\nA = 1;   \nКонецПроцедуры')
        self.run_rules(['УдалениеЛишнихКонцевыхПробелов', 'ДобавлениеПробеловПередКлючевымиСловами'])
        self.assertIn(literal.encode(), file.read_bytes())
        self.assertNotIn(b'A = 1;   ', file.read_bytes())

    def test_goto_without_indent_and_english(self):
        for command in ['Перейти ~Метка;', 'Goto ~Label;']:
            self.put('Процедура Test()\n' + command + '\nКонецПроцедуры')
            self.run_rules(['ЗапретИспользованияПерейти'], ok=False)
        self.put('Процедура Test()\n// Перейти ~Метка;\nA = "Goto ~Label;";\nКонецПроцедуры')
        self.run_rules(['ЗапретИспользованияПерейти'])

    def test_async_duplicates_and_english_regions(self):
        self.put('Асинх Процедура A()\nКонецПроцедуры\nАсинх Процедура A()\nКонецПроцедуры')
        self.run_rules(['ПроверкаДублейПроцедурИФункций'], ok=False)
        self.put('#Region Test\nПроцедура A()\nКонецПроцедуры')
        self.run_rules(['ПроверкаКорректностиОбластей'], ok=False)
        self.put('#Region Test\nПроцедура A()\nКонецПроцедуры\n#EndRegion')
        self.run_rules(['ПроверкаКорректностиОбластей'])

    def test_region_balance_and_repeated_else(self):
        self.put('#Region A\n#Region B\nПроцедура Test()\nКонецПроцедуры')
        self.run_rules(['ПроверкаКорректностиОбластей'], ok=False)
        self.put('#If Server Then\n#Else\n#Else\n#EndIf\nПроцедура Test()\nКонецПроцедуры')
        self.run_rules(['ПроверкаКорректностиИнструкцийПрепроцессора'], ok=False)

    def test_async_canonical_spelling(self):
        file = self.put('асинх Процедура A()\nРезультат = ждать МетодАсинх();\nКонецПроцедуры')
        self.run_rules(['ИсправлениеНеКаноническогоНаписания'])
        self.assertIn('Асинх Процедура'.encode(), file.read_bytes())
        self.assertIn('Ждать МетодАсинх'.encode(), file.read_bytes())

    def test_copy_and_unit_rules_skip_partial_modules(self):
        source = 'Процедура Vendor()\nКонецПроцедуры\nПроцедура Мечел_Test()\nКонецПроцедуры'
        file = self.put(source, 'cf/tests/CommonModules/Vendor/Ext/Module.bsl')
        (self.f.repo/'COPYRIGHT').write_text('// Our copyright', encoding='utf-8')
        before = file.read_bytes()
        self.run_rules(['ВставкаКопирайтов','ОбработкаЮнитТестов'])
        self.assertEqual(before, file.read_bytes())

    def test_copyright_works_once_per_whole_module(self):
        file = self.put('Процедура A()\nКонецПроцедуры\nПроцедура B()\nКонецПроцедуры')
        copyright_text = '//©//©//\n// Our copyright\n//©//©//'
        (self.f.repo/'COPYRIGHT').write_text(copyright_text, encoding='utf-8')
        self.f.settings['НастройкиСценариев']['ВставкаКопирайтов']['ИгнорироватьМодулиОбъектовПоставки'] = False
        self.run_rules(['ВставкаКопирайтов'])
        self.assertEqual(file.read_bytes().count(b'Our copyright'), 1)

    def test_unit_generation_uses_buffer_and_preserves_bom(self):
        file = self.put('// @unit-test: sample\nПроцедура Test() Экспорт\nКонецПроцедуры', 'cfe/tests/CommonModules/Мечел_Tests/Ext/Module.bsl')
        self.run_rules(['ОбработкаЮнитТестов'])
        self.assertTrue(file.read_bytes().startswith(b'\xef\xbb\xbf'))
        self.assertIn('Функция ИсполняемыеСценарии'.encode(), file.read_bytes())

    def test_disabled_dictionary_checks_only_allowed_methods(self):
        (self.f.repo/'words.txt').write_text('badword', encoding='utf-8')
        self.f.settings['НастройкиСценариев']['ПроверкаНецензурныхСлов']['ФайлСНецензурнымиСловами'] = 'words.txt'
        self.put('Процедура Vendor()\n// badword\nКонецПроцедуры\nПроцедура Мечел_Our()\nКонецПроцедуры', 'cf/CommonModules/Vendor/Ext/Module.bsl')
        self.run_rules(['ПроверкаНецензурныхСлов'])
        self.put('Процедура Мечел_Our()\n// badword\nКонецПроцедуры')
        self.run_rules(['ПроверкаНецензурныхСлов'], ok=False)

    def test_disabled_rules_skip_vendor_files_without_opt_in(self):
        cases = {
            'ОтключениеПолнотекстовогоПоиска': 'cf/Catalogs/Vendor.xml',
            'ОтключениеРазрешенияИзменятьФорму': 'cf/Documents/Vendor/Forms/Main/Ext/Form.xml',
            'СортировкаПравРолей': 'cf/Roles/Vendor/Ext/Rights.xml',
            'СортировкаСостава': 'cf/Configuration.xml',
            'УдалениеДублейМетаданных': 'cf/Configuration.xml',
            'СинхронизацияОбъектовМетаданныхИФайлов': 'cf/Configuration.xml',
            'РазборОтчетовОбработокРасширений': 'report.epf',
            'РазборОбычныхФормНаИсходники': 'cf/Documents/Vendor/Forms/Main/Ext/Form.bin',
        }
        for rule, path in cases.items():
            with self.subTest(rule=rule):
                file = self.put('<Configuration><ChildObjects/></Configuration>', path)
                before = file.read_bytes()
                self.run_rules([rule])
                self.assertEqual(file.read_bytes(), before)
                file.unlink()

    def test_owned_xml_is_processed_without_opt_in(self):
        file = self.put('<MetaDataObject><FullTextSearch>Use</FullTextSearch></MetaDataObject>', 'cf/Catalogs/Мечел_Our.xml')
        self.run_rules(['ОтключениеПолнотекстовогоПоиска'])
        self.assertIn(b'DontUse', file.read_bytes())


if __name__ == '__main__':
    unittest.main(verbosity=2)
