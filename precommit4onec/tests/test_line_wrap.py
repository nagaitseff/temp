"""Queries remain byte-identical; native OneScript verifies wrapped expressions."""
import codecs
import subprocess
import unittest
import test_bsl_scope as scope

WRAP = 'АвтоматическийПереносСтрок'
LENGTH = 'ПроверкаДлиныСтрок'
BREAKS = 'ПроверкаПереносаВыражений'
SPACING = 'ПробелыВВыражениях'


class LineWrapTests(unittest.TestCase):
    def setUp(self):
        self.f = scope.ScopeTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)

    def put(self, text, path='cf/CommonModules/Мечел_Wrap/Ext/Module.bsl', bom=True):
        return self.f.put(path, text, bom=bom)

    def run_rules(self, rules=None, ok=True):
        result = self.f.run_rules(rules or [WRAP, LENGTH, BREAKS])
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result.stdout

    def execute(self, path):
        result = subprocess.run([scope.OSCRIPT, '-encoding=utf-8', str(path)],
                                capture_output=True, encoding='utf-8', timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def assert_width(self, file, maximum=120, tab=4):
        for line in file.read_text(encoding='utf-8-sig').splitlines():
            self.assertLessEqual(len(line.replace('\t', ' '*tab)), maximum, line)

    def test_expression_spacing_skips_all_non_bsl_files_before_parsing(self):
        source = '<Form name="Мечел_Form"><Value>А+Б,В</Value></Form>   \r\n'
        files = [self.put(source, path) for path in [
            'cf/CommonForms/Мечел_Form/Ext/Form.xml',
            'cf/Catalogs/Vendor.XML',
            'cfe/Ext/CommonForms/Мечел_Form/Form.form',
            'cf/Catalogs/Мечел_Test.mdo',
            'cf/CommonModules/Мечел_Test/Module.os',
        ]]
        files.append(self.put('<Мечел_Broken', 'cf/Catalogs/Мечел_Broken.xml'))
        before = {p:p.read_bytes() for p in files}
        self.run_rules([SPACING])
        self.assertEqual(before, {p:p.read_bytes() for p in files})

    def test_expression_spacing_precommit_changes_bsl_and_preserves_xml_in_index(self):
        source = '<Form name="Мечел_Form"><Value>А+Б,В</Value></Form>\r\n'
        xml = self.put(source, 'cf/CommonForms/Мечел_Form/Ext/Form.xml')
        bsl = self.put('Процедура Test()\nА=Б+В;\nКонецПроцедуры')
        def git(*args):
            return subprocess.check_output(['git','-c','core.fsmonitor=false','-C',str(self.f.repo),*args])
        git('init','-q')
        git('add','src')
        original = xml.read_bytes()
        result = self.f.run_rules([SPACING],command='precommit')
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual(xml.read_bytes(),original)
        self.assertEqual(git('show',':src/cf/CommonForms/Мечел_Form/Ext/Form.xml'),original)
        self.assertIn('А = Б + В;'.encode(),bsl.read_bytes())
        self.assertIn('А = Б + В;'.encode(),git('show',':'+bsl.relative_to(self.f.repo).as_posix()))

    def test_multiline_query_is_not_checked_or_modified(self):
        source = ('Процедура Test()\nЗапрос.Текст =\n"ВЫБРАТЬ\n|'+ 'Таблица.Поле, '*20 + '\n|ИЗ Справочник.Номенклатура КАК Таблица";\nКонецПроцедуры')
        file = self.put(source)
        before = file.read_bytes()
        self.run_rules()
        self.assertEqual(before, file.read_bytes())

    def test_single_line_select_and_english_query_are_exempt(self):
        for word in ['ВЫБРАТЬ', 'SELECT']:
            with self.subTest(word=word):
                source = 'Процедура Test()\nТекст = "' + word + ' ' + 'Column, '*30 + '1";\nКонецПроцедуры'
                file = self.put(source)
                before = file.read_bytes()
                self.run_rules()
                self.assertEqual(before, file.read_bytes())

    def test_query_fragments_and_constructor_context_are_recognized(self):
        fragment = 'ГДЕ '+ 'Таблица.Реквизит = &Параметр И '*8 + 'Истина'
        statements = [f'Запрос.Текст = База + "{fragment}";',
                      f'ТекстЗапроса = База + "{fragment}";',
                      f'Query.Text = Base + "{fragment}";',
                      f'Запрос = Новый Запрос(База + "{fragment}");']
        for statement in statements:
            with self.subTest(statement=statement[:30]):
                file = self.put('Процедура Test()\n'+statement+'\nКонецПроцедуры')
                before = file.read_bytes()
                self.run_rules()
                self.assertEqual(before, file.read_bytes())

    def test_select_assignment_marks_concatenated_fragments(self):
        source = 'Процедура Test()\nТекст = "ВЫБРАТЬ 1" + Поля\n    + "ИЗ '+ 'Таблица '*35 +'";\nКонецПроцедуры'
        file = self.put(source)
        before = file.read_bytes()
        self.run_rules()
        self.assertEqual(before, file.read_bytes())

    def test_query_with_leading_sql_comment_is_exempt(self):
        source = 'Процедура Test()\nТекст = "// комментарий\n|ВЫБРАТЬ '+ 'Поле, '*30 +'1";\nКонецПроцедуры'
        file = self.put(source)
        before = file.read_bytes()
        self.run_rules()
        self.assertEqual(before, file.read_bytes())

    def test_strict_query_length_can_be_restored(self):
        self.f.settings['НастройкиСценариев'][LENGTH]['ПропускатьТекстыЗапросов'] = False
        self.put('Процедура Test()\nТекст = "ВЫБРАТЬ '+ 'Поле, '*30 +'1";\nКонецПроцедуры')
        self.run_rules([LENGTH], ok=False)

    def test_query_exclusion_does_not_hide_long_outer_bsl(self):
        args = ', '.join('ОченьДлинныйВнешнийПараметр'+str(i) for i in range(8))
        self.put('Процедура Test()\nРезультат = Метод("ВЫБРАТЬ '+ 'Поле, '*30 +'1", '+args+');\nКонецПроцедуры')
        log = self.run_rules([LENGTH], ok=False)
        self.assertIn('замечание относится к внешнему BSL-коду', log)

    def test_non_query_literals_are_not_silently_exempted(self):
        file = self.put('Процедура Test()\nСообщить("'+'x'*150+'");\nКонецПроцедуры')
        before = file.read_bytes()
        self.run_rules(ok=False)
        self.assertEqual(before, file.read_bytes())

    def test_header_arguments_and_arithmetic_preserve_native_execution(self):
        params = ['ПервыйАргумент', 'ВторойАргумент', 'ТретийАргумент', 'ЧетвертыйАргумент', 'ПятыйАргумент', 'ШестойАргумент', 'СедьмойАргумент']
        source = ('Функция РасчетСуммы('+', '.join(params)+')\n'
                  '\tВозврат '+' + '.join(params)+';\nКонецФункции\n'
                  'Сообщить(РасчетСуммы(1, 2, 3, 4, 5, 6, 7));')
        file = self.put(source)
        expected = self.execute(file)
        self.run_rules()
        self.assert_width(file)
        self.assertEqual(self.execute(file), expected)
        self.assertIn(b'\n\t\t+', file.read_bytes())

    def test_long_argument_list_and_escaped_strings_keep_values(self):
        first = 'a,b + x '*6
        second = 'Текст ""в кавычках"" '*3
        source = ('Функция Соединить(А, Б, В)\nВозврат А + Б + В;\nКонецФункции\n'
                  f'Сообщить(Соединить("{first}", "{second}", "конец"));')
        file = self.put(source)
        expected = self.execute(file)
        self.run_rules()
        self.assert_width(file)
        self.assertEqual(self.execute(file), expected)
        self.assertIn(('"'+second+'"').encode(), file.read_bytes())

    def test_logical_conditions_preserve_native_result(self):
        clauses = [f'(ОченьДлинноеИмяПроверяемойПеременной = {i})' for i in range(1, 8)]
        source = ('ОченьДлинноеИмяПроверяемойПеременной = 4;\nЕсли '+' ИЛИ '.join(clauses)
                  +' Тогда\nСообщить("Истина");\nКонецЕсли;')
        file = self.put(source)
        expected = self.execute(file)
        self.run_rules()
        self.assert_width(file)
        self.assertEqual(self.execute(file), expected)
        self.assertIn('\n\tИЛИ '.encode(), file.read_bytes())

    def test_literal_can_move_as_a_whole_without_inserting_pipe(self):
        literal = 'a'*95
        source = 'Процедура Test()\nОченьДлинныйПрикладнойМодуль.Метод("'+literal+'");\nКонецПроцедуры'
        file = self.put(source)
        self.run_rules()
        self.assert_width(file)
        self.assertIn(('"'+literal+'"').encode(), file.read_bytes())
        self.assertNotIn(b'|', file.read_bytes())

    def test_dates_unary_signs_and_interior_punctuation_remain_unchanged(self):
        args = ', '.join("'20261201'" for _ in range(12))
        file = self.put('Процедура Test()\nМетод('+args+');\nРезультат = -1 + +2;\nКонецПроцедуры')
        self.run_rules()
        self.assert_width(file)
        self.assertEqual(file.read_bytes().count(b"'20261201'"), 12)
        self.assertIn(b'-1 + +2;', file.read_bytes())

    def test_expression_spaces_preserve_native_execution(self):
        source = (
            'Перем Первая,Вторая,Третья;\n'
            'Функция Расчет(А ,Б=2,В=3)\n    Возврат А+Б*(-В);\nКонецФункции\n'
            'Первая=Расчет(+5,,-2);\n'
            'Вторая="a,b+c"+"; " // внутри комментария A+B,C\n'
            '    +Строка(Первая);\n'
            'Третья=?(Первая>=8 И(Первая<>10),100/2-1,-2);\n'
            'ТекстЗапроса="ВЫБРАТЬ A,B+10\n|ИЗ X,Y";\n'
            'Сообщить(Вторая+Строка(Третья)+ТекстЗапроса);'
        )
        file = self.put(source)
        output = self.execute(file)
        self.run_rules([SPACING])
        edited = file.read_text(encoding='utf-8-sig')
        for expected in (
            'Перем Первая, Вторая, Третья;',
            'Функция Расчет(А, Б = 2, В = 3)',
            'Возврат А + Б * (-В);',
            'Первая = Расчет(+5,, -2);',
            'Вторая = "a,b+c" + "; " // внутри комментария A+B,C\n    + Строка(Первая);',
            'Третья = ?(Первая >= 8 И (Первая <> 10), 100 / 2 - 1, -2);',
            '"ВЫБРАТЬ A,B+10\n|ИЗ X,Y"',
        ):
            self.assertIn(expected, edited)
        self.assertEqual(self.execute(file), output)
        saved = file.read_bytes()
        self.run_rules([SPACING])
        self.assertEqual(file.read_bytes(), saved)

    def test_spacing_runs_before_wrap_in_allowed_methods(self):
        protected = ('&ИзменениеИКонтроль("Old")\r\nПроцедура Old()\r\n'
                     'Результат=А+Б;\r\nКонецПроцедуры\r\n')
        value = '"'+ 'а'*55 + '"'
        active = 'Процедура Новая()\r\nРезультат='+ '+'.join([value]*4) +';\r\nКонецПроцедуры'
        file = self.put(protected + active, 'cfe/Ext/CommonModules/Module/Ext/Module.bsl')
        self.run_rules([WRAP, LENGTH, SPACING])
        text = file.read_bytes()
        self.assertTrue(text.startswith(codecs.BOM_UTF8 + protected.encode()))
        self.assertIn(b'\r\n\t+ "', text)
        self.assertNotIn(b'\n', text.replace(b'\r\n', b''))
        self.assert_width(file)

    def test_multiline_non_query_string_is_never_rewritten(self):
        literal = 'Текст = "Начало\n|Строка '+ 'длинный текст '*20 +'\n|Конец";'
        file = self.put('Процедура Test()\n'+literal+'\nКонецПроцедуры')
        before = file.read_bytes()
        self.run_rules([WRAP])
        self.assertEqual(before, file.read_bytes())

    def test_no_safe_break_keeps_original_and_reports_action(self):
        file = self.put('Процедура Test()\n//'+'x'*150+'\nКонецПроцедуры')
        before = file.read_bytes()
        log = self.run_rules(ok=False)
        self.assertEqual(before, file.read_bytes())
        self.assertIn('Что сделать:', log)

    def test_directives_and_annotations_are_not_broken(self):
        source = '#Если '+' ИЛИ '.join(['Сервер']*20)+' Тогда\n&Перед("'+'x'*150+'")\nПроцедура Test()\nКонецПроцедуры\n#КонецЕсли'
        file = self.put(source)
        before = file.read_bytes()
        self.run_rules([WRAP])
        self.assertEqual(before, file.read_bytes())

    def test_explicit_exception_prevents_autowrap(self):
        source = 'Процедура Test()\n// precommit4onec:std444-ignore согласованный формат\nМетод('+', '.join('Параметр'+str(i) for i in range(20))+');\nКонецПроцедуры'
        file = self.put(source)
        before = file.read_bytes()
        self.run_rules()
        self.assertEqual(before, file.read_bytes())

    def test_scope_and_byte_preservation_with_idempotency(self):
        longline = '\tМетод('+', '.join('ДлинныйПараметр'+str(i) for i in range(15))+');'
        vendor = 'Процедура Vendor()\r\n'+longline+'\r\nКонецПроцедуры\r\n'
        own = 'Процедура Мечел_Own()\r\n'+longline+'\r\nКонецПроцедуры'
        file = self.put(vendor+own, 'cf/CommonModules/Vendor/Ext/Module.bsl')
        protected = '&ИзменениеИКонтроль("Old")\r\nПроцедура Old()\r\n'+longline+'\r\nКонецПроцедуры\r\n'
        ext = self.put(protected+own.replace('Мечел_Own', 'New'), 'cfe/Ext/CommonModules/Module/Ext/Module.bsl', bom=False)
        self.run_rules()
        self.assertTrue(file.read_bytes().startswith(codecs.BOM_UTF8+vendor.encode()))
        self.assertTrue(ext.read_bytes().startswith(protected.encode()))
        self.assertNotIn(b'\n', file.read_bytes().replace(b'\r\n', b''))
        self.assertFalse(file.read_bytes().endswith(b'\n'))
        before = (file.read_bytes(), ext.read_bytes())
        self.run_rules()
        self.assertEqual(before, (file.read_bytes(), ext.read_bytes()))

    def test_formatter_runs_after_comment_spacing_and_before_validation(self):
        source = 'Процедура Test()\nМетод('+', '.join('Параметр'+str(i) for i in range(16))+'); //комментарий\nКонецПроцедуры'
        file = self.put(source)
        self.run_rules([LENGTH, WRAP, 'ДобавлениеПробелаВНачалеКомментария', BREAKS])
        self.assert_width(file)
        self.assertIn('// комментарий'.encode(), file.read_bytes())

    def test_shared_maximum_and_tab_width_settings(self):
        self.f.settings['НастройкиСценариев'][LENGTH]['МаксимальнаяДлина'] = 70
        self.f.settings['НастройкиСценариев'][LENGTH]['РазмерТабуляции'] = 8
        file = self.put('Процедура Test()\n\tМетод('+', '.join('Параметр'+str(i) for i in range(15))+');\nКонецПроцедуры')
        self.run_rules()
        self.assert_width(file, 70, 8)

    def test_service_comment_does_not_become_a_standalone_directive(self):
        source = 'Процедура Test()\nМетод('+', '.join('Параметр'+str(i) for i in range(18))+'); //BSLLS:SomeRule-off\nКонецПроцедуры'
        file = self.put(source)
        self.run_rules()
        lines = file.read_text(encoding='utf-8-sig').splitlines()
        marker = next(line for line in lines if '//BSLLS:' in line)
        self.assertIn('); //BSLLS:', marker)
        self.assertFalse(marker.lstrip().startswith('//'))

    def test_precommit_stages_successful_wrap(self):
        file = self.put('Процедура Test()\nМетод('+', '.join('Параметр'+str(i) for i in range(18))+');\nКонецПроцедуры')
        for args in [['init', '-q'], ['add', 'src']]:
            subprocess.run(['git', '-C', str(self.f.repo), *args], check=True, capture_output=True)
        result = self.f.run_rules([WRAP, LENGTH, BREAKS], command='precommit')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        rel = file.relative_to(self.f.repo).as_posix()
        staged = subprocess.check_output(['git', '-C', str(self.f.repo), 'show', ':'+rel])
        self.assertEqual(staged, file.read_bytes())
        self.assert_width(file)

    def test_invalid_query_skip_setting_is_not_accepted(self):
        self.f.settings['НастройкиСценариев'][LENGTH]['ПропускатьТекстыЗапросов'] = 'да'
        file = self.put('Процедура Test()\nКонецПроцедуры')
        before = file.read_bytes()
        log = self.run_rules([LENGTH], ok=False)
        self.assertEqual(before, file.read_bytes())
        self.assertIn('ПропускатьТекстыЗапросов должен быть булевым', log)

    def test_unary_operand_does_not_leave_binary_operator_at_end_of_line(self):
        name = 'ОченьДлинноеИмяПроверяемогоСлагаемого'
        source = name+' = 3;\nРезультат = '+name+' + -'+(' + -'.join([name]*7))+';\nСообщить(Результат);'
        file = self.put(source)
        expected = self.execute(file)
        self.run_rules()
        self.assert_width(file)
        self.assertEqual(self.execute(file), expected)


if __name__ == '__main__':
    unittest.main(verbosity=2)
