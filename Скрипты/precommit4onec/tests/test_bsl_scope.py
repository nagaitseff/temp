"""Integration tests against the actual OneScript CLI; only isolated fixtures are changed."""
import codecs
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
OSCRIPT = os.environ.get("OSCRIPT", r"C:\OneScript_2\bin\oscript.exe")
RULES = ["ДобавлениеПробеловПередКлючевымиСловами", "ИсправлениеНеКаноническогоНаписания",
         "УдалениеЛишнихКонцевыхПробелов", "УдалениеЛишнихПустыхСтрок"]


def method(name, newline="\r\n"):
    return newline.join([f"процедура {name}()Экспорт", "    А = 1;   ", "", "", "конецпроцедуры"])


class ScopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="bsl-scope-", dir=Path(__file__).parent)
        self.repo = Path(self.tmp.name).resolve()
        assert self.repo.parent == Path(__file__).resolve().parent
        self.addCleanup(self.tmp.cleanup)
        self.cfg = json.loads((ROOT / "v8config.json").read_text(encoding="utf-8-sig"))
        self.settings = self.cfg["Precommt4onecСценарии"]
        # Existing diagnostic regressions intentionally exercise the opt-in strict mode.
        self.settings['НастройкиСценариев']['ПроверкаДлиныСтрок']['ПрерыватьКоммит'] = True
        self.settings['НастройкиСценариев']['ПроверкаПереносаВыражений']['ПрерыватьКоммит'] = True
        self.settings["ГлобальныеСценарии"] = [r + ".os" for r in RULES]

    def put(self, path, text, bom=False):
        file = self.repo / "src" / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes((codecs.BOM_UTF8 if bom else b"") + text.encode("utf-8"))
        return file

    def run_rules(self, rules=None, command="exec-rules"):
        if rules is not None:
            self.settings["ГлобальныеСценарии"] = [r + ".os" for r in rules]
        (self.repo / "v8config.json").write_text(json.dumps(self.cfg, ensure_ascii=False), encoding="utf-8")
        result = subprocess.run([OSCRIPT, "-encoding=utf-8", str(ROOT / "src/main.os"), command,
                                 str(self.repo)], capture_output=True, encoding="utf-8", timeout=45)
        return result

    def ok(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_ownership_and_byte_preservation(self):
        vendor = method("Вендор") + "\r\n// вендор   \n"
        own = method("мЕчЕл_Наш")
        suffix = "\r\n// хвост вендора   "
        mixed = self.put("cf/CommonModules/Вендор/Ext/Module.bsl", vendor + own + suffix, bom=True)
        untouched = self.put("cf/Documents/Вендор/Ext/ObjectModule.bsl", vendor, bom=True)
        ours = self.put("cf/CommonModules/МП_Наш/Ext/Module.bsl", method("БезПрефикса"))
        extension = self.put("cfe/Любое/CommonModules/Вендор/Ext/Module.bsl", method("БезПрефикса"), bom=True)
        protected = '&НаСервере\r\n&ИзменениеИКонтроль("Метод")\r\n' + method("Защищенный") + "\r\n"
        ext_protected = self.put("cfe/Другое/CommonModules/Модуль/Ext/Module.bsl", protected + method("Обычный"))
        nested = self.put("cf/Documents/Вендор/Forms/Мечел_Форма/Ext/Form/Module.bsl", method("Вендор"))
        original_untouched = untouched.read_bytes()
        self.ok(self.run_rules())
        data = mixed.read_bytes()
        self.assertTrue(data.startswith(codecs.BOM_UTF8 + vendor.encode("utf-8")))
        self.assertTrue(data.endswith(suffix.encode("utf-8")))
        self.assertIn("Процедура мЕчЕл_Наш() Экспорт\r\n".encode(), data)
        self.assertNotIn(b"1;   ", data[len(codecs.BOM_UTF8 + vendor.encode()):-len(suffix.encode())])
        self.assertEqual(untouched.read_bytes(), original_untouched)
        self.assertIn('Процедура Вендор() Экспорт'.encode(), nested.read_bytes())
        self.assertIn("Процедура БезПрефикса() Экспорт".encode(), ours.read_bytes())
        self.assertTrue(extension.read_bytes().startswith(codecs.BOM_UTF8))
        self.assertIn("Процедура БезПрефикса() Экспорт".encode(), extension.read_bytes())
        self.assertTrue(ext_protected.read_bytes().startswith(protected.encode()))
        self.assertIn("Процедура Обычный() Экспорт".encode(), ext_protected.read_bytes())
        before = {p: p.read_bytes() for p in self.repo.rglob("*.bsl")}
        self.ok(self.run_rules())
        self.assertEqual(before, {p: p.read_bytes() for p in before}, "Second run must be idempotent")

    def test_explicit_owned_library(self):
        self.settings["ОбластьОбработки"]["СобственныеОбъекты"] = ["CommonModules/НашаБиблиотека"]
        file = self.put("cf/CommonModules/НашаБиблиотека/Ext/Module.bsl", method("Любой"))
        self.ok(self.run_rules())
        self.assertIn("Процедура Любой() Экспорт".encode(), file.read_bytes())

    def test_strings_comments_annotations_and_async(self):
        vendor = '// &ИзменениеИКонтроль("ложная аннотация")\n' + method("Вендор", "\n") + "\n"
        own = ('&НаСервере\nАсинх процедура юк_Асинх()Экспорт\n'
               '    Текст = "строка\n|КонецПроцедуры\n|Процедура Ложная()\n|";   \n'
               '    Текст2 = """КонецПроцедуры""";\nконецпроцедуры')
        file = self.put("cf/CommonModules/Вендор/Ext/Module.bsl", vendor + own)
        self.ok(self.run_rules())
        data = file.read_bytes()
        self.assertTrue(data.startswith(vendor.encode()))
        self.assertIn("Асинх Процедура юк_Асинх() Экспорт".encode(), data)
        self.assertFalse(data.endswith(b"\n"))

    def test_checks_combine_own_methods(self):
        file = self.put("cf/CommonModules/Вендор/Ext/Module.bsl",
                        method("Мечел_Дубль", "\n") + "\n" + method("Мечел_Дубль", "\n"))
        original = file.read_bytes()
        result = self.run_rules(["ПроверкаДублейПроцедурИФункций"])
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("неуникальные", result.stdout)
        self.assertEqual(file.read_bytes(), original)

    def test_checks_ignore_vendor_and_protected_code(self):
        vendor = method("Дубль", "\n") + "\n" + method("Дубль", "\n") + "\n#Область Незакрытая\n"
        self.put("cf/CommonModules/Вендор/Ext/Module.bsl", vendor + method("Мечел_Наш", "\n"))
        protected = '&ИзменениеИКонтроль("Защищен")\n' + method("Дубль", "\n") + "\n"
        self.put("cfe/Расш/CommonModules/Модуль/Ext/Module.bsl", protected + method("Дубль", "\n"))
        self.ok(self.run_rules(["ПроверкаДублейПроцедурИФункций", "ПроверкаКорректностиОбластей",
                                "ПроверкаКорректностиИнструкцийПрепроцессора"]))

    def test_malformed_method_fails_without_writing(self):
        file = self.put("cf/CommonModules/Мечел_Наш/Ext/Module.bsl", "процедура Наш()\n    А = 1;   ")
        original = file.read_bytes()
        result = self.run_rules()
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertEqual(file.read_bytes(), original)
        self.assertEqual(result.stdout.count('[РазборBSL]'), 1, result.stdout)
        self.ok(self.run_rules(["КорректировкаXMLФорм"]))

    def test_multiline_header_and_change_and_validate_query(self):
        protected = ('&ИзменениеИКонтроль("Old")\r\nПроцедура Old()\r\n'
                     '    Запрос = "ВЫБРАТЬ 1\r\n#Удаление\r\n    |ИЗ А";\r\n#КонецУдаления\r\n'
                     '#Вставка\r\n    |ИЗ Б";\r\n#КонецВставки\r\nКонецПроцедуры\r\n')
        file = self.put("cfe/Расш/CommonModules/Модуль/Ext/Module.bsl",
                        protected + "Функция Новая\r\n    (Параметр) Экспорт\r\n"
                                    "    Возврат Параметр;   \r\nКонецФункции\r\n")
        english = (protected.replace("ИзменениеИКонтроль", "ChangeAndValidate")
                   .replace("#Удаление", "#Delete").replace("#КонецУдаления", "#EndDelete")
                   .replace("#Вставка", "#Insert").replace("#КонецВставки", "#EndInsert"))
        english_file = self.put("cfe/Расш/CommonModules/English/Ext/Module.bsl", english)
        self.ok(self.run_rules(["УдалениеЛишнихКонцевыхПробелов", "КорректировкаXMLФорм"]))
        self.assertTrue(file.read_bytes().startswith(protected.encode()))
        self.assertIn("Возврат Параметр;\r\n".encode(), file.read_bytes())
        self.assertEqual(english_file.read_bytes(), english.encode())

    def test_edit_directives_are_method_local_and_regions_can_nest_outside(self):
        prefix = "#Область Внешняя\r\n#Область Внутренняя\r\n"
        method_text = "Процедура Новая()\r\nКонецПроцедуры\r\n"
        suffix = "#КонецОбласти\r\n#КонецОбласти\r\n"
        path = "cfe/Расш/CommonModules/Модуль/Ext/Module.bsl"
        rule = ["ПроверкаКорректностиОбластей"]
        file = self.put(path, prefix + method_text + suffix)
        self.ok(self.run_rules(rule))
        for directives in ("#Вставка\r\n#КонецВставки\r\n", "#Delete\r\n#EndDelete\r\n"):
            source = prefix + directives + method_text + suffix
            self.put(path, source)
            result = self.run_rules(rule)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("вне процедуры или функции BSL", result.stdout)
            self.assertEqual(file.read_bytes(), source.encode())

    def test_invalid_prefix_fails_closed(self):
        self.settings["ОбластьОбработки"]["ПрефиксыСобственныхОбъектов"] = [""]
        file = self.put("cf/CommonModules/Вендор/Ext/Module.bsl", method("Вендор"))
        original = file.read_bytes()
        result = self.run_rules()
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertEqual(file.read_bytes(), original)

    def test_no_scope_uses_safe_defaults(self):
        del self.settings["ОбластьОбработки"]
        file = self.put("cf/CommonModules/Вендор/Ext/Module.bsl", method("Вендор", "\n"))
        original = file.read_bytes()
        self.ok(self.run_rules(["УдалениеЛишнихКонцевыхПробелов"]))
        self.assertEqual(file.read_bytes(), original)

    def test_base_configuration_is_not_an_extension(self):
        self.put("cf/Configuration.xml", "<Properties><ConfigurationExtensionCompatibilityMode>Version8_3_27</ConfigurationExtensionCompatibilityMode></Properties>")
        file = self.put("cf/CommonModules/Вендор/Ext/Module.bsl", method("Вендор"))
        original = file.read_bytes()
        self.ok(self.run_rules())
        self.assertEqual(file.read_bytes(), original)

    def test_standalone_extension_and_multiline_annotation(self):
        self.put("standalone/Configuration.xml", "<Properties><ConfigurationExtensionPurpose>Customization</ConfigurationExtensionPurpose></Properties>")
        protected = '&ИзменениеИКонтроль(\r\n    "Защищен"\r\n)\r\n' + method("Защищен") + "\r\n"
        file = self.put("standalone/CommonModules/Вендор/Ext/Module.bsl", protected + method("Любой"))
        self.ok(self.run_rules())
        self.assertTrue(file.read_bytes().startswith(protected.encode()))
        self.assertIn("Процедура Любой() Экспорт".encode(), file.read_bytes())

    def test_single_line_method_and_region_keyword(self):
        file = self.put("cf/CommonModules/Вендор/Ext/Module.bsl",
                        "Процедура Мечел_Наш()\n#Область КонецПроцедуры\n#КонецОбласти\nКонецПроцедуры\n"
                        "процедура юк_Наш() А = 1; конецпроцедуры")
        self.ok(self.run_rules())
        self.assertIn("Процедура юк_Наш() А = 1; КонецПроцедуры".encode(), file.read_bytes())

    def test_xml_unchanged_with_working_config(self):
        self.settings["ГлобальныеСценарии"] = json.loads((ROOT / "v8config.json").read_text(encoding="utf-8-sig"))["Precommt4onecСценарии"]["ГлобальныеСценарии"]
        xml = self.put("cf/Configuration.xml", "<Configuration>  </Configuration>\r\n")
        original = xml.read_bytes()
        self.put("cf/CommonModules/Мечел_Наш/Ext/Module.bsl", method("Наш"))
        self.ok(self.run_rules())
        self.assertEqual(xml.read_bytes(), original)

    def test_precommit_failure_does_not_stage_changes(self):
        file = self.put("cf/CommonModules/Мечел_Наш/Ext/Module.bsl",
                        method("Дубль", "\n") + "\n" + method("Дубль", "\n"))
        for args in (["init", "--quiet"], ["config", "core.quotePath", "false"], ["add", "src"]):
            subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True)
        rel = file.relative_to(self.repo).as_posix()
        original_index = subprocess.check_output(["git", "-C", str(self.repo), "show", ":" + rel])
        result = self.run_rules(["ПроверкаДублейПроцедурИФункций"], command="precommit")
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertEqual(subprocess.check_output(["git", "-C", str(self.repo), "show", ":" + rel]), original_index)

    def test_precommit_success_stages_only_allowed_edits(self):
        vendor = method("Вендор") + "\r\n"
        file = self.put("cf/CommonModules/Вендор/Ext/Module.bsl", vendor + method("мп_Наш"))
        for args in (["init", "--quiet"], ["config", "core.quotePath", "false"], ["config", "core.autocrlf", "false"], ["add", "src"]):
            subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True)
        self.ok(self.run_rules(command="precommit"))
        rel = file.relative_to(self.repo).as_posix()
        staged = subprocess.check_output(["git", "-C", str(self.repo), "show", ":" + rel])
        self.assertEqual(staged, file.read_bytes())
        self.assertTrue(staged.startswith(vendor.encode()))
        self.assertIn("Процедура мп_Наш() Экспорт".encode(), staged)

    def test_syntax_checks_ignore_literals_and_comments(self):
        source = ('Процедура Мечел_Наш()\n'
                  '    Текст = "строка\n'
                  'Процедура Мечел_Наш()\n'
                  '#Если НесуществующийТокен\n'
                  '#Область Незакрытая\n'
                  '|";\n'
                  '// Процедура Мечел_Наш()\n'
                  'КонецПроцедуры')
        self.put("cf/CommonModules/Вендор/Ext/Module.bsl", source)
        self.ok(self.run_rules(["ПроверкаДублейПроцедурИФункций", "ПроверкаКорректностиОбластей",
                                "ПроверкаКорректностиИнструкцийПрепроцессора"]))

    def test_context_is_released_after_rule_exception(self):
        source = method("Вендор", "\n") + "\n" + method("Мечел_Наш", "\n")
        file = self.put("cf/CommonModules/Вендор/Ext/Module.bsl", source)
        next_file = self.put("cf/CommonModules/Другой/Ext/Module.bsl", method("Мечел_Следующий", "\n"))
        rules = self.repo / "rules"
        rules.mkdir()
        (rules / "Ошибка.os").write_text(
            'Функция ИмяСценария() Экспорт\nВозврат "Ошибка";\nКонецФункции\n'
            'Функция ОбработатьФайл(Файл, Каталог, Параметры) Экспорт\n'
            'ФайловыеОперации.ЗаписатьТекстФайла(Файл.ПолноеИмя, "CORRUPT");\n'
            'ВызватьИсключение "Ошибка теста";\nКонецФункции', encoding="utf-8")
        self.settings["ИспользоватьСценарииРепозитория"] = True
        self.settings["КаталогЛокальныхСценариев"] = "rules"
        result = self.run_rules(["УдалениеЛишнихКонцевыхПробелов"])
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertNotIn(b"CORRUPT", file.read_bytes())
        self.assertTrue(file.read_bytes().startswith((method("Вендор", "\n") + "\n").encode()))
        self.assertNotIn(b"1;   ", next_file.read_bytes(), "A failed rule must release context before the next file")

    def test_own_goto_is_rejected_but_vendor_goto_is_ignored(self):
        bad = "Процедура {}()\n    Перейти ~Метка;\n~Метка:\nКонецПроцедуры\n"
        self.put("cf/CommonModules/Вендор/Ext/Module.bsl", bad.format("Вендор") + method("Мечел_Наш", "\n"))
        self.ok(self.run_rules(["ЗапретИспользованияПерейти"]))
        self.put("cf/CommonModules/Вендор/Ext/Module.bsl", bad.format("Мечел_Наш"))
        result = self.run_rules(["ЗапретИспользованияПерейти"])
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("Перейти", result.stdout)

    def test_own_preprocessor_error_is_rejected(self):
        self.put("cf/CommonModules/Вендор/Ext/Module.bsl",
                 "Процедура Мечел_Наш()\n#Если Сервер Тогда\nКонецПроцедуры")
        result = self.run_rules(["ПроверкаКорректностиИнструкцийПрепроцессора"])
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("парность", result.stdout)

    def test_orphan_control_annotation_fails_without_changes(self):
        file = self.put("cfe/Расш/CommonModules/Модуль/Ext/Module.bsl",
                        '&ИзменениеИКонтроль("Метод")\nА = 1;   ')
        original = file.read_bytes()
        result = self.run_rules()
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertEqual(file.read_bytes(), original)

    def test_comments_between_literal_lines_preserve_native_value_and_methods(self):
        literal = ('"Начало\n\t// Комментарий с непарной кавычкой " и КонецФункции\n'
                   '\t|// Это текст строки ""в кавычках""\n\t// Еще комментарий "\n\t|Продолжение"')
        source = ('Функция Мечел_Текст() Экспорт\n\tА='+literal+';   \n\tВозврат А;\nКонецФункции\n'
                  'Сообщить(Мечел_Текст());')
        file = self.put('cf/CommonModules/Мечел_Test/Ext/Module.bsl',source,True)
        def execute():
            result = subprocess.run([OSCRIPT,'-encoding=utf-8',str(file)],capture_output=True,encoding='utf-8',timeout=30)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            return result.stdout
        before = execute()
        self.ok(self.run_rules(['ПробелыВВыражениях','УдалениеЛишнихКонцевыхПробелов','ПроверкаДлиныСтрок']))
        self.assertEqual(execute(),before)
        self.assertIn(literal.encode(),file.read_bytes())
        self.assertIn('А = "Начало'.encode(),file.read_bytes())

    def test_unclosed_literal_reports_method_and_start_lines(self):
        self.put('cf/CommonModules/Мечел_Test/Ext/Module.bsl','Функция Мечел_Тест()\nА = "Незавершенная\n|Строка')
        result = self.run_rules()
        self.assertNotEqual(result.returncode,0,result.stdout)
        self.assertIn('Мечел_Тест; объявление в строке 1',result.stdout)
        self.assertIn('литерал, начатый в строке 2',result.stdout)

    def test_user_cost_module_with_comment_inside_multiline_query(self):
        original = ROOT.parent.parent/'Ошибки/РасчетСебестоимостиПостатейныеЗатраты/Ext/Module.bsl'
        if not original.exists():
            self.skipTest('User cost module sample unavailable')
        file = self.put('cf/CommonModules/РасчетСебестоимостиПостатейныеЗатраты/Ext/Module.bsl','')
        file.write_bytes(original.read_bytes())
        before = file.read_bytes()
        self.ok(self.run_rules(['УдалениеЛишнихКонцевыхПробелов']))
        self.assertEqual(file.read_bytes(),before)

    def test_english_declarations_and_annotations(self):
        protected = '&ChangeAndValidate("Vendor")\nProcedure Protected()\n    A = 1;   \nEndProcedure\n'
        file = self.put("cfe/Расш/CommonModules/Module/Ext/Module.bsl",
                        protected + 'Async Function OurFunction()\n    Return 1;   \nEndFunction')
        self.ok(self.run_rules(["УдалениеЛишнихКонцевыхПробелов"]))
        self.assertTrue(file.read_bytes().startswith(protected.encode()))
        self.assertTrue(file.read_bytes().endswith(b"    Return 1;\nEndFunction"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
