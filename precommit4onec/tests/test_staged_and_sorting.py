"""Empty staged selections and non-destructive Configuration.xml sorting."""
import codecs
import json
import subprocess
import unittest
import xml.etree.ElementTree as ET
import test_bsl_scope as scope

SORT = 'СортировкаСостава'


class StagedAndSortingTests(unittest.TestCase):
    def setUp(self):
        self.f = scope.ScopeTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)

    def git(self, *args):
        return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', '-c', 'user.name=Tests',
                                        '-c', 'user.email=tests@example.invalid', '-C', str(self.f.repo), *args])

    def run_rules(self, rules=None, args=(), defaults=False):
        if defaults:
            self.f.cfg = json.loads((scope.ROOT/'v8config.json').read_text(encoding='utf-8-sig'))
        elif rules is not None:
            self.f.settings['ГлобальныеСценарии'] = [name+'.os' for name in rules]
            self.f.settings['ОтключенныеСценарии'] = []
        (self.f.repo/'v8config.json').write_text(json.dumps(self.f.cfg,ensure_ascii=False),encoding='utf-8')
        r = subprocess.run([scope.OSCRIPT,'-encoding=utf-8',str(scope.ROOT/'src/main.os'),
                            'exec-rules',str(self.f.repo),*args],capture_output=True,encoding='utf-8',timeout=45)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        return r.stdout

    def test_empty_staged_alias_reports_action_and_preserves_files_and_report(self):
        file = self.f.put('cf/CommonModules/Мечел_Test/Ext/Module.bsl','Процедура Test()\nА = 1;   \nКонецПроцедуры',True)
        self.git('init','-q')
        before = file.read_bytes()
        report = self.f.repo/'precommit4onec-report.html'
        report.write_bytes(b'existing report')
        log = self.run_rules(['УдалениеЛишнихКонцевыхПробелов'],args=['-staged-only'])
        self.assertIn('Нечего обрабатывать',log)
        self.assertIn('Добавьте нужные файлы в стейдж (git add)',log)
        self.assertEqual(file.read_bytes(),before)
        self.assertEqual(report.read_bytes(),b'existing report')

    def test_only_staged_deletions_report_no_processable_files(self):
        file = self.f.put('cf/CommonModules/Мечел_Test/Ext/Module.bsl','Процедура Test()\nКонецПроцедуры')
        self.git('init','-q'); self.git('add','src'); self.git('commit','-qm','initial')
        self.git('rm','-q',str(file))
        log = self.run_rules(['УдалениеЛишнихКонцевыхПробелов'],args=['-staged-only'])
        self.assertIn('в стейдже нет добавленных или измененных файлов',log)
        self.assertFalse(file.exists())

    def test_staged_files_outside_source_have_different_message(self):
        self.f.put('cf/CommonModules/Мечел_Test/Ext/Module.bsl','Процедура Test()\nКонецПроцедуры')
        (self.f.repo/'README.txt').write_text('test',encoding='utf-8')
        self.git('init','-q'); self.git('add','README.txt')
        log = self.run_rules(['УдалениеЛишнихКонцевыхПробелов'],args=['-staged-only'])
        self.assertIn('Проверьте параметр -source-dir',log)
        self.assertNotIn('Добавьте нужные файлы',log)

    def test_staged_unicode_and_spaces_are_processed_without_changing_index(self):
        file = self.f.put('cf/CommonModules/Мечел_Пробел и кириллица/Ext/Module.bsl','Процедура Test()\nА = 1;   \nКонецПроцедуры',True)
        self.git('init','-q'); self.git('add','src')
        original = file.read_bytes()
        self.run_rules(['УдалениеЛишнихКонцевыхПробелов'],args=['-staged-only'])
        self.assertNotIn(b'1;   ',file.read_bytes())
        self.assertEqual(self.git('show',':'+file.relative_to(self.f.repo).as_posix()),original)

    def test_folder_mode_works_even_without_staged_files(self):
        file = self.f.put('cf/CommonModules/Мечел_Test/Ext/Module.bsl','Процедура Test()\nА = 1;   \nКонецПроцедуры')
        self.git('init','-q')
        log = self.run_rules(['УдалениеЛишнихКонцевыхПробелов'])
        self.assertNotIn(b'1;   ',file.read_bytes())
        self.assertNotIn('Добавьте нужные файлы',log)

    def test_commit_range_processes_modified_files_and_skips_deleted(self):
        file = self.f.put('cf/CommonModules/Мечел_Test/Ext/Module.bsl','Процедура Test()\nА = 1;\nКонецПроцедуры')
        removed = self.f.put('cf/CommonModules/Мечел_Удаленный/Ext/Module.bsl','Процедура Test()\nКонецПроцедуры')
        self.git('init','-q'); self.git('add','src'); self.git('commit','-qm','initial')
        first = self.git('rev-parse','HEAD').decode().strip()
        file.write_bytes(file.read_bytes().replace(b'1;',b'1;   '))
        self.git('rm','-q',str(removed)); self.git('add','src'); self.git('commit','-qm','changed')
        second = self.git('rev-parse','HEAD').decode().strip()
        self.run_rules(['УдалениеЛишнихКонцевыхПробелов'],args=[first,second])
        self.assertNotIn(b'1;   ',file.read_bytes())
        self.assertFalse(removed.exists())

    def test_configuration_sort_is_enabled_for_all_types_and_preserves_comments(self):
        source = ('<MetaDataObject xmlns="http://v8.1c.ru/8.3/MDClasses"><Configuration uuid="test">'
                  '<Properties><Name>Мечел_Test</Name></Properties><ChildObjects>\r\n'
                  '<Language>Мечел_Z</Language><Language>Мечел_A</Language><Subsystem>Мечел_Z</Subsystem><Subsystem>Мечел_A</Subsystem>\r\n'
                  '<Catalog>Мечел_Z</Catalog><!-- keep --><Catalog>Мечел_A</Catalog>\r\n'
                  '<Document>Мечел_Z</Document><Document>Мечел_A</Document>\r\n'
                  '</ChildObjects></Configuration></MetaDataObject>')
        file = self.f.put('cf/Configuration.xml',source,True)
        self.run_rules(defaults=True)
        expected = source.replace('<Catalog>Мечел_Z</Catalog><!-- keep --><Catalog>Мечел_A</Catalog>',
                                  '<Catalog>Мечел_A</Catalog><!-- keep --><Catalog>Мечел_Z</Catalog>')
        expected = expected.replace('<Document>Мечел_Z</Document><Document>Мечел_A</Document>',
                                    '<Document>Мечел_A</Document><Document>Мечел_Z</Document>')
        for tag in ['Language','Subsystem']:
            expected = expected.replace(f'<{tag}>Мечел_Z</{tag}><{tag}>Мечел_A</{tag}>',
                                        f'<{tag}>Мечел_A</{tag}><{tag}>Мечел_Z</{tag}>')
        self.assertEqual(file.read_bytes(),codecs.BOM_UTF8+expected.encode())
        self.run_rules(defaults=True)
        self.assertEqual(file.read_bytes(),codecs.BOM_UTF8+expected.encode())

    def test_sort_alone_preserves_duplicates_unknown_references_and_properties(self):
        source = ('<MetaDataObject><Configuration><Properties><Name>Мечел_Test</Name></Properties>'
                  '<ChildObjects><Catalog>Мечел_Z</Catalog><Catalog>Мечел_A</Catalog>'
                  '<Catalog>Мечел_A</Catalog><Catalog>broken-reference</Catalog>'
                  '<Catalog custom="keep">Мечел_Extra</Catalog></ChildObjects></Configuration></MetaDataObject>')
        file = self.f.put('cf/Configuration.xml',source,True)
        self.run_rules([SORT])
        tree = ET.fromstring(file.read_bytes())
        names = [n.text for n in tree.findall('.//Catalog')]
        self.assertEqual(names,['Мечел_A','Мечел_A','Мечел_Z','broken-reference','Мечел_Extra'])
        self.assertIn(b'custom="keep"',file.read_bytes())

    def test_staged_configuration_is_sorted_only_in_worktree(self):
        source = '<Configuration><ChildObjects><Catalog>Мечел_Z</Catalog><Catalog>Мечел_A</Catalog></ChildObjects></Configuration>'
        file = self.f.put('cf/Configuration.xml',source,True)
        self.git('init','-q'); self.git('add','src')
        before = file.read_bytes()
        self.run_rules([SORT],args=['-staged-only'])
        self.assertIn(b'<ChildObjects>',file.read_bytes())
        self.assertNotEqual(file.read_bytes(),before)
        self.assertEqual(self.git('show',':src/cf/Configuration.xml'),before)

    def test_other_metadata_compositions_are_never_sorted_even_with_explicit_rule(self):
        files = []
        for path,root,content in [
            ('cf/Subsystems/Мечел_Test.xml','Subsystem','<Content><Item>Catalog.Мечел_Z</Item><Item>Catalog.Мечел_A</Item></Content>'),
            ('cfe/Mechel/Subsystems/Мечел_Test.xml','Subsystem','<Content><Item>Catalog.Мечел_Z</Item><Item>Catalog.Мечел_A</Item></Content>'),
            ('cf/ExchangePlans/Мечел_Test.xml','ExchangePlan','<Content><Item>Catalog.Мечел_Z</Item><Item>Catalog.Мечел_A</Item></Content>'),
        ]:
            file = self.f.put(path,f'<MetaDataObject><{root}>{content}</{root}></MetaDataObject>',True)
            files.append((file,file.read_bytes()))
        self.run_rules([SORT])
        for file,before in files:
            self.assertEqual(file.read_bytes(),before,str(file))

    def test_configuration_of_extension_is_sorted(self):
        source = '<Configuration><ChildObjects><Catalog>Мечел_Z</Catalog><Catalog>Мечел_A</Catalog></ChildObjects></Configuration>'
        file = self.f.put('cfe/Mechel/Configuration.xml',source,True)
        self.run_rules([SORT])
        self.assertLess(file.read_bytes().index('Мечел_A'.encode()),file.read_bytes().index('Мечел_Z'.encode()))

    def test_precommit_sorts_and_stages_configuration(self):
        source = '<Configuration><ChildObjects><Catalog>Мечел_Z</Catalog><Catalog>Мечел_A</Catalog></ChildObjects></Configuration>'
        file = self.f.put('cf/Configuration.xml',source,True)
        self.git('init','-q'); self.git('add','src')
        result = self.f.run_rules([SORT],command='precommit')
        self.f.ok(result)
        expected = source.replace('Мечел_Z</Catalog><Catalog>Мечел_A','Мечел_A</Catalog><Catalog>Мечел_Z')
        self.assertEqual(file.read_bytes(),codecs.BOM_UTF8+expected.encode())
        self.assertEqual(self.git('show',':src/cf/Configuration.xml'),file.read_bytes())


if __name__ == '__main__':
    unittest.main(verbosity=2)
