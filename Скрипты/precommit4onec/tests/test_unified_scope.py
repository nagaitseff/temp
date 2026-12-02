"""All rules share file ownership; XML has an explicit whole-file exception."""
import codecs
import subprocess
import unittest
import xml.etree.ElementTree as ET
import test_bsl_scope as scope

COMMENT = 'ДобавлениеПробелаВНачалеКомментария'


class UnifiedScopeTests(unittest.TestCase):
    def setUp(self):
        self.f = scope.ScopeTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.f.settings['ОтключенныеСценарии'] = []

    def put(self, text, path='cf/CommonModules/Мечел_Our/Ext/Module.bsl', bom=True):
        return self.f.put(path, text, bom=bom)

    def run_rules(self, rules, ok=True, command='exec-rules'):
        result = self.f.run_rules(rules, command=command)
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result

    def git(self, *args):
        result = subprocess.run(['git', '-c', 'core.fsmonitor=false', '-c', 'user.name=Test',
                                 '-c', 'user.email=test@example.invalid', '-C', str(self.f.repo), *args],
                                capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors='replace'))

    def test_every_builtin_leaves_vendor_and_protected_bsl_unchanged(self):
        text = ('процедура Old()Экспорт\n//без пробела\nПерейти ~Метка;\n'
                '#Иначе\nконецпроцедуры')
        vendor = self.put(text, 'cf/CommonModules/Vendor/Ext/Module.bsl')
        controlled = self.put('&ИзменениеИКонтроль("Old")\n' + text, 'cfe/Ext/CommonModules/Vendor/Ext/Module.bsl')
        base = self.put(text, 'cfe/Ext/Documents/Vendor/Forms/Мечел_Form/BaseForm/Module.bsl')
        before = {p: p.read_bytes() for p in [vendor, controlled, base]}
        rules = [p.stem for p in (scope.ROOT/'src/СценарииОбработки').glob('*.os') if p.stem != 'ШаблонСценария']
        self.run_rules(rules)
        self.assertEqual(before, {p: p.read_bytes() for p in before})

    def test_template_xml_is_skipped_by_every_builtin_in_all_scopes(self):
        source = ('<MetaDataObject><Name>Мечел_Test</Name>\r\n'
                  '<FullTextSearch>Use</FullTextSearch><Customizable>true</Customizable>\r\n'
                  '</MetaDataObject>   \r\n')
        files = [self.put(source, path) for path in [
            'cf/Documents/Мечел_Own/Templates/Print/Ext/Template.xml',
            'cf/Documents/Vendor/Templates/Print/Ext/Template.xml',
            'cfe/Ext/Documents/Мечел_Own/Templates/Print/Ext/TEMPLATE.XML',
            'cfe/Ext/Documents/Vendor/Templates/Print/Ext/template.xml',
        ]]
        files.append(self.put('<Мечел_Broken', 'cf/CommonForms/Мечел_Form/Ext/Template.xml'))
        before = {p:p.read_bytes() for p in files}
        rules = [p.stem for p in (scope.ROOT/'src/СценарииОбработки').glob('*.os') if p.stem != 'ШаблонСценария']
        self.run_rules(rules)
        self.assertEqual(before, {p:p.read_bytes() for p in files})

    def test_staged_template_xml_is_unchanged_while_other_xml_is_processed(self):
        source = '<MetaDataObject><Name>Мечел_Test</Name><FullTextSearch>Use</FullTextSearch></MetaDataObject>'
        template = self.put(source, 'cf/Documents/Мечел_Test/Template.xml')
        metadata = self.put(source, 'cf/Documents/Мечел_Test.xml')
        prefixed_name = self.put(source, 'cf/Documents/Мечел_Template.xml')
        original = template.read_bytes()
        self.git('init', '-q')
        self.git('add', 'src')
        self.run_rules(['ОтключениеПолнотекстовогоПоиска'], command='precommit')
        self.assertEqual(template.read_bytes(),original)
        staged = subprocess.check_output(['git','-c','core.fsmonitor=false','-C',str(self.f.repo),'show',':src/cf/Documents/Мечел_Test/Template.xml'])
        self.assertEqual(staged,original)
        self.assertIn(b'DontUse',metadata.read_bytes())
        self.assertIn(b'DontUse',prefixed_name.read_bytes())

    def test_vendor_xml_can_opt_in_by_content_without_disabling_scope(self):
        source = '<MetaDataObject><Name>Vendor</Name><Attribute name="юк_New"/><FullTextSearch>Use</FullTextSearch></MetaDataObject>'
        file = self.put(source, 'cf/Catalogs/Vendor.xml')
        self.run_rules(['ОтключениеПолнотекстовогоПоиска'])
        self.assertIn(b'<FullTextSearch>DontUse</FullTextSearch>', file.read_bytes())

    def test_comments_namespaces_and_missing_underscore_do_not_select_vendor_xml(self):
        source = '<MetaDataObject xmlns:q="urn:Мечел_Test"><!-- Мечел_Our --><Name>NotМечелTest</Name><FullTextSearch>Use</FullTextSearch></MetaDataObject>'
        file = self.put(source, 'cf/Catalogs/Vendor.xml')
        before = file.read_bytes()
        self.f.settings['НастройкиСценариев']['ОтключениеПолнотекстовогоПоиска']['РазрешитьПолнуюОбработку'] = True
        self.run_rules(['ОтключениеПолнотекстовогоПоиска'])
        self.assertEqual(before, file.read_bytes(), 'Legacy full-processing flag must not bypass ownership')

    def test_embedded_xml_prefix_selects_xml_but_never_vendor_bsl(self):
        xml = self.put('<MetaDataObject><Name>ФормаМечел_Test</Name><FullTextSearch>Use</FullTextSearch></MetaDataObject>', 'cf/Catalogs/Vendor.xml')
        vendor = self.put('процедура ФормаМечел_Test()Экспорт\nА=1;   \nконецпроцедуры', 'cf/CommonModules/ФормаМечел_Module/Ext/Module.bsl')
        mixed = self.put('процедура ФормаМечел_Test()Экспорт\nА=1;   \nконецпроцедуры\nпроцедура Мечел_Own()Экспорт\nА=1;   \nконецпроцедуры', 'cf/CommonModules/Vendor/Ext/Module.bsl')
        before = vendor.read_bytes()
        vendor_part = mixed.read_bytes().split('процедура Мечел_Own'.encode())[0]
        self.run_rules(['ОтключениеПолнотекстовогоПоиска','ДобавлениеПробеловПередКлючевымиСловами','УдалениеЛишнихКонцевыхПробелов'])
        self.assertIn(b'DontUse',xml.read_bytes())
        self.assertEqual(vendor.read_bytes(),before)
        self.assertTrue(mixed.read_bytes().startswith(vendor_part))
        self.assertIn('Мечел_Own() Экспорт'.encode(),mixed.read_bytes())

    def test_decoded_xml_values_and_cdata_select_own_content(self):
        for name in ['<Name>&#1052;ечел_Test</Name>', '<Name><![CDATA[Мечел_Test]]></Name>']:
            with self.subTest(name=name):
                file = self.put('<MetaDataObject>' + name + '<FullTextSearch>Use</FullTextSearch></MetaDataObject>', 'cf/Catalogs/Vendor.xml')
                self.run_rules(['ОтключениеПолнотекстовогоПоиска'])
                self.assertIn(b'DontUse', file.read_bytes())

    def test_unprefixed_extension_xml_is_skipped(self):
        source = '<MetaDataObject><Name>Vendor</Name><FullTextSearch>Use</FullTextSearch></MetaDataObject>'
        file = self.put(source, 'cfe/Ext/Catalogs/Vendor.xml')
        before = file.read_bytes()
        self.run_rules(['ОтключениеПолнотекстовогоПоиска'])
        self.assertEqual(before, file.read_bytes())

    def test_unowned_form_with_vendor_id_conflict_is_skipped(self):
        source = '<Form xmlns="http://v8.1c.ru/8.3/xcf/logform"><ChildItems><InputField name="A" id="17"/><InputField name="B" id="17"/></ChildItems></Form>'
        file = self.put(source, 'cf/Documents/Vendor/Forms/Form/Ext/Form.xml')
        before = file.read_bytes()
        self.run_rules(['КорректировкаXMLФорм'])
        self.assertEqual(before, file.read_bytes())

    def test_owned_configuration_deduplication_and_sorting(self):
        source = '<MetaDataObject><Configuration>\n\t<ChildObjects>\n\t\t<Catalog>Мечел_Z</Catalog>\n\t\t<Catalog>Мечел_A</Catalog>\n\t\t<Catalog>Мечел_A</Catalog>\n\t</ChildObjects>\n</Configuration></MetaDataObject>'
        file = self.put(source, 'cf/Configuration.xml')
        self.run_rules(['УдалениеДублейМетаданных', 'СортировкаСостава'])
        names = [n.text for n in ET.fromstring(file.read_bytes()).findall('.//Catalog')]
        self.assertEqual(names, ['Мечел_A', 'Мечел_Z'])

    def test_repeated_metadata_references_are_removed_in_both_formats(self):
        cases = {
            'cf/Configuration.xml': (
                '<Configuration><ChildObjects><Catalog>Мечел_A</Catalog>'
                '<Document>Мечел_A</Document><!-- keep --><Catalog>Мечел_A</Catalog>'
                '<Catalog>Мечел_B</Catalog></ChildObjects></Configuration>',
                '<Catalog>Мечел_A</Catalog>',
            ),
            'cf/Configuration.mdo': (
                '<mdclass:Configuration xmlns:mdclass="http://g5.v8.1c.ru/v8/dt/metadata/mdclass">'
                '<catalogs>Catalog.Мечел_A</catalogs>\r\n<documents>Document.Мечел_A</documents>'
                '<!-- keep --><catalogs>Catalog.Мечел_A</catalogs><catalogs>Catalog.Мечел_B</catalogs>'
                '</mdclass:Configuration>',
                '<catalogs>Catalog.Мечел_A</catalogs>',
            ),
        }
        for path, (source, duplicate) in cases.items():
            with self.subTest(path=path):
                file = self.put(source, path)
                self.run_rules(['УдалениеДублейМетаданных'])
                head, tail = source.rsplit(duplicate, 1)
                expected = codecs.BOM_UTF8 + (head + tail).encode()
                self.assertEqual(file.read_bytes(), expected)
                self.run_rules(['УдалениеДублейМетаданных'])
                self.assertEqual(file.read_bytes(), expected)

    def test_role_sorting_with_owned_reference(self):
        def obj(name):
            return f'\n  <object>\n    <name>Catalog.{name}</name>\n    <right>\n      <name>Read</name>\n      <value>true</value>\n    </right>\n  </object>'
        file = self.put('<Rights>' + obj('Мечел_Z') + obj('Мечел_A') + '\n</Rights>', 'cf/Roles/Vendor/Ext/Rights.xml')
        self.run_rules(['СортировкаПравРолей'])
        names = [n.text for n in ET.fromstring(file.read_bytes()).findall('./object/name')]
        self.assertEqual(names, ['Catalog.Мечел_A', 'Catalog.Мечел_Z'])

    def test_metadata_file_consistency_rule_runs_on_selected_xml(self):
        self.put('<MetaDataObject><Configuration><ChildObjects>\n  <Catalog>Мечел_A</Catalog>\n</ChildObjects></Configuration></MetaDataObject>', 'cf/Configuration.xml')
        obj = self.put('<MetaDataObject><Catalog><Name>Мечел_A</Name></Catalog></MetaDataObject>', 'cf/Catalogs/Мечел_A.xml')
        self.run_rules(['СинхронизацияОбъектовМетаданныхИФайлов'])
        obj.unlink()
        result = self.run_rules(['СинхронизацияОбъектовМетаданныхИФайлов'], ok=False)
        self.assertIn('Мечел_A', result.stdout)

    def test_xml_full_processing_preserves_nested_base_form_bytes(self):
        base = '<BaseForm>\r\n <Customizable>true</Customizable>\r\n <BaseForm><Customizable>true</Customizable></BaseForm>\r\n</BaseForm>'
        source = '<Form>\r\n<Customizable>true</Customizable>\r\n' + base + '\r\n</Form>'
        file = self.put(source, 'cf/Documents/Vendor/Forms/Мечел_Form/Ext/Form.xml')
        self.git('init', '-q')
        self.git('add', 'src')
        self.run_rules(['ОтключениеРазрешенияИзменятьФорму'], command='precommit')
        self.assertIn(base.encode(), file.read_bytes())
        self.assertIn(b'<Form>\r\n<Customizable>false</Customizable>', file.read_bytes())

    def test_staged_binary_deletions_skip_every_rule_and_keep_output(self):
        files = []
        outputs = []
        for name in ['Vendor', 'Мечел_Own']:
            binary = self.put('fixture', f'cf/Documents/{name}/Forms/Form/Ext/Form.bin')
            output = self.put('// output', f'cf/Documents/{name}/Forms/Form/Ext/Form/Module.bsl')
            epf = self.put('fixture', name + '.epf')
            epf_output = self.put('// output', f'epf/{name}/Module.bsl')
            nested = self.put('fixture', f'Nested/{name}.epf')
            nested_output = self.put('// output', f'epf/Nested/{name}/Module.bsl')
            files.extend([binary, epf, nested])
            outputs.append((name, output, epf_output, nested_output))
        self.git('init', '-q')
        self.git('add', 'src')
        self.git('commit', '-qm', 'fixtures')
        for file in files:
            file.unlink()
        self.git('add', '-u')
        rules = [p.stem for p in (scope.ROOT/'src/СценарииОбработки').glob('*.os') if p.stem != 'ШаблонСценария']
        self.run_rules(rules, command='precommit')
        for name, output, epf_output, nested_output in outputs:
            self.assertTrue(output.exists())
            self.assertTrue(epf_output.exists())
            self.assertTrue(nested_output.exists())

    def test_staged_bsl_and_xml_deletions_succeed_without_processing(self):
        files = [self.put('Некорректный код', 'cf/CommonModules/Мечел_Deleted/Ext/Module.bsl'),
                 self.put('Некорректный XML', 'cf/Catalogs/Мечел_Deleted.xml')]
        self.git('init', '-q')
        self.git('config', 'core.quotePath', 'true')
        self.git('add', 'src')
        self.git('commit', '-qm', 'fixtures')
        for file in files:
            file.unlink()
        self.git('add', '-u')
        rules = [p.stem for p in (scope.ROOT/'src/СценарииОбработки').glob('*.os') if p.stem != 'ШаблонСценария']
        self.run_rules(rules, command='precommit')
        self.assertTrue(all(not file.exists() for file in files))
        staged = subprocess.check_output(['git', '-C', str(self.f.repo), 'diff', '--cached', '--name-status', '-z'])
        self.assertEqual(staged.count(b'D\x00'), 2)

    def test_mixed_staged_deletions_additions_and_modifications(self):
        deleted = self.put('Некорректный код', 'cf/CommonModules/Мечел_Deleted/Ext/Module.bsl')
        modified = self.put('Процедура Old()\n//старый\nКонецПроцедуры', 'cf/CommonModules/Мечел_Modified/Ext/Module.bsl')
        self.git('init', '-q')
        self.git('add', 'src')
        self.git('commit', '-qm', 'fixtures')
        deleted.unlink()
        modified.write_bytes(modified.read_bytes().replace('//старый'.encode(), '//измененный'.encode()))
        added = self.put('Процедура New()\n//новый\nКонецПроцедуры', 'cf/CommonModules/Мечел_Added/Ext/Module.bsl')
        self.git('add', '-A', 'src')
        self.run_rules([COMMENT, 'ПроверкаДлиныСтрок'], command='precommit')
        self.assertFalse(deleted.exists())
        for file, expected in [(modified, '// измененный'), (added, '// новый')]:
            self.assertIn(expected.encode(), file.read_bytes())
            rel = file.relative_to(self.f.repo).as_posix()
            self.assertEqual(subprocess.check_output(['git', '-C', str(self.f.repo), 'show', ':' + rel]), file.read_bytes())

    def test_staged_deletion_is_skipped_even_if_file_is_recreated_in_worktree(self):
        file = self.put('Процедура Old()\nКонецПроцедуры')
        self.git('init', '-q')
        self.git('add', 'src')
        self.git('commit', '-qm', 'fixtures')
        file.unlink()
        self.git('add', '-u')
        recreated = 'Процедура Old()\n//не форматировать\nКонецПроцедуры'.encode()
        file.write_bytes(recreated)
        self.run_rules([COMMENT], command='precommit')
        self.assertEqual(file.read_bytes(), recreated)
        staged = subprocess.check_output(['git', '-C', str(self.f.repo), 'diff', '--cached', '--name-status', '-z'])
        self.assertEqual(staged.count(b'D\x00'), 1)

    def test_precommit_handles_quoted_cyrillic_paths_with_spaces(self):
        file = self.put('Процедура Old()\n//наш\nКонецПроцедуры', 'cf/CommonModules/Мечел_Модуль/Ext/Folder with spaces/Module.bsl')
        self.git('init', '-q')
        self.git('config', 'core.quotePath', 'true')
        self.git('add', 'src')
        self.run_rules([COMMENT], command='precommit')
        self.assertIn('// наш'.encode(), file.read_bytes())
        rel = file.relative_to(self.f.repo).as_posix()
        staged = subprocess.check_output(['git', '-C', str(self.f.repo), 'show', ':' + rel])
        self.assertEqual(staged, file.read_bytes())

    def test_bsl_in_own_binary_container_and_own_form_is_fully_owned(self):
        source = 'процедура Old()Экспорт\n//комментарий\nконецпроцедуры'
        files = [self.put(source, 'epf/Мечел_Report/Modules/Module.bsl'),
                 self.put(source, 'cf/Documents/Vendor/Forms/мп_Form/Ext/Module.bsl')]
        vendor = self.put(source, 'epf/Vendor/Modules/Module.bsl')
        before = vendor.read_bytes()
        self.run_rules(['ИсправлениеНеКаноническогоНаписания', COMMENT])
        for file in files:
            self.assertIn('Процедура Old()'.encode(), file.read_bytes())
            self.assertIn('// комментарий'.encode(), file.read_bytes())
        self.assertEqual(before, vendor.read_bytes())

    def test_comment_spacing_and_idempotency_preserve_encoding(self):
        source = 'Процедура Old()\r\n\t//текст\r\nA = 1; //текст\r\n// Уже верно\r\n//\tтаб\r\n//\r\nКонецПроцедуры'
        file = self.put(source)
        expected = source.replace('//текст', '// текст')
        self.run_rules([COMMENT])
        self.assertEqual(file.read_bytes(), codecs.BOM_UTF8 + expected.encode())
        self.run_rules([COMMENT])
        self.assertEqual(file.read_bytes(), codecs.BOM_UTF8 + expected.encode())

    def test_comment_lexer_preserves_urls_quotes_and_multiline_strings(self):
        source = ('Процедура Old()\nA = "https://example.org"; //текст\n'
                  'B = """//внутри"""; //текст\n'
                  'C = "строка\n|//внутри\n|конец"; //текст\nКонецПроцедуры')
        file = self.put(source, bom=False)
        self.run_rules([COMMENT])
        self.assertEqual(file.read_bytes(), source.replace('//текст', '// текст').encode())

    def test_comment_markers_and_separators_are_preserved(self):
        comments = ['//@unit-test: test', '//©//©//', '//(c) copyright', '//(с) автор',
                    '//BSLLS:Rule-off', '//precommit4onec:std444-ignore причина',
                    '//// комментарий', '//-----', '//===', '//{{MRG', '//}}',
                    '//++наше', '//-наше', '//noinspection rule', '//NOSONAR', '///описание']
        source = 'Процедура Old()\n' + '\n'.join(comments) + '\nКонецПроцедуры'
        file = self.put(source)
        before = file.read_bytes()
        self.run_rules([COMMENT])
        self.assertEqual(before, file.read_bytes())

    def test_custom_comment_markers_are_additive(self):
        self.f.settings['НастройкиСценариев'][COMMENT]['ДополнительныеМаркерыИсключений'] = ['//НАШ:']
        source = 'Процедура Old()\n//наш:маркер\n//@unit-test: test\n//текст\nКонецПроцедуры'
        file = self.put(source)
        self.run_rules([COMMENT])
        self.assertEqual(file.read_bytes(), codecs.BOM_UTF8 + source.replace('//текст', '// текст').encode())

    def test_invalid_comment_settings_fail_before_writing(self):
        file = self.put('Процедура Old()\n//текст\nКонецПроцедуры')
        before = file.read_bytes()
        self.f.settings['НастройкиСценариев'][COMMENT]['ДополнительныеМаркерыИсключений'] = ['//']
        self.run_rules([COMMENT], ok=False)
        self.assertEqual(before, file.read_bytes())

    def test_comment_rule_respects_vendor_methods_and_control_annotations(self):
        vendor = 'Процедура Vendor()\n//вендор\nКонецПроцедуры\n'
        own = 'Процедура юк_Own()\n//наш\nКонецПроцедуры'
        file = self.put(vendor + own, 'cf/CommonModules/Vendor/Ext/Module.bsl')
        protected = '&ИзменениеИКонтроль("Old")\nПроцедура Old()\n//защищенный\nКонецПроцедуры\n'
        ext = self.put(protected + 'Процедура New()\n//новый\nКонецПроцедуры', 'cfe/Ext/CommonModules/Module/Ext/Module.bsl')
        self.run_rules([COMMENT])
        self.assertEqual(file.read_bytes(), codecs.BOM_UTF8 + (vendor + own.replace('//наш', '// наш')).encode())
        self.assertTrue(ext.read_bytes().startswith(codecs.BOM_UTF8 + protected.encode()))
        self.assertIn('// новый'.encode(), ext.read_bytes())

    def test_length_is_checked_after_inserting_comment_space(self):
        self.put('Процедура Old()\n//' + 'x'*118 + '\nКонецПроцедуры')
        result = self.run_rules(['ПроверкаДлиныСтрок', COMMENT], ok=False)
        self.assertIn('длина 121', result.stdout)


if __name__ == '__main__':
    unittest.main(verbosity=2)
