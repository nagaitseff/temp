"""Check launcher preparation and result handling with OneScript, without starting 1C."""

import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "SmokeTests.os"

HARNESS = '''
Процедура Проверить(Условие, Сообщение)
 Если Не Условие Тогда
  ВызватьИсключение Сообщение;
 КонецЕсли;
КонецПроцедуры

Процедура ОжидатьОшибкаРезультата(Запуск)
 ОшибкаОжидаема = Ложь;
 Попытка
  ПроверитьРезультатЗапуска(Запуск);
 Исключение
  ОшибкаОжидаема = Истина;
 КонецПопытки;
 Проверить(ОшибкаОжидаема, "Missing or failing results must not pass");
КонецПроцедуры

Параметры = ПарсингПереданныхПараметров();
Проверить(Параметры["Сервер"] = "SERVER", "Server parsing changed");
Проверить(Параметры["ИмяБазы"] = "DB", "Database parsing changed");
Проверить(Параметры["ПортБазы"] = "6541", "Port parsing changed");
ПутьПрофиля = Параметры["--config"];
Запуск = ПодготовитьЗапуск(ПутьПрофиля);
ПреобразовательJSON = Новый ПарсерJSON;
Настройки = ПреобразовательJSON.ПрочитатьJSON(ПрочитатьТекст(Запуск.ФайлНастроек), Истина, Ложь, Истина);
Проверить(Настройки.ПодключатьВнешниеКомпоненты = Ложь, "Diagnostic component flag lost");
Проверить(Настройки.logging.level = "debug", "Debug logging required");
Проверить(Настройки.logging.console = Ложь, "Console must not require a component");
Проверить(Настройки.closeAfterTests И Не Настройки.showReport, "CI completion options");
Проверить((Новый Файл(Настройки.reportPath)).Существует(), "Allure directory not created");
КаталогПрофиля = (Новый Файл(ПутьПрофиля)).Путь;
Проверить(Лев(Настройки.reportPath, СтрДлина(КаталогПрофиля)) = КаталогПрофиля,
 "Paths must be relative to profile, not process CWD");
Проверить(Настройки.exitCode = Запуск.КодВозврата, "Wrong result path");
ОжидатьОшибкаРезультата(Запуск);
ЗаписатьТекст(Запуск.КодВозврата, "1");
ОжидатьОшибкаРезультата(Запуск);
ЗаписатьТекст(Запуск.КодВозврата, "");
ОжидатьОшибкаРезультата(Запуск);
ЗаписатьТекст(Запуск.КодВозврата, "0");
ПроверитьРезультатЗапуска(Запуск);
ВторойЗапуск = ПодготовитьЗапуск(ПутьПрофиля);
Проверить(ВторойЗапуск.КодВозврата <> Запуск.КодВозврата, "Stale result reuse");
ОжидатьОшибкаРезультата(ВторойЗапуск);
Сообщить("PASS: arguments, absolute paths, unique runs, success/failure/missing results");
'''


class SmokeLaunchTest(unittest.TestCase):
    def setUp(self):
        source = SCRIPT.read_text(encoding="utf-8-sig")
        # The uncalled initialization function refers to the deployment-specific
        # mechel library and runner. Only JSON and command-line libraries execute here.
        source = re.sub(r"^#Использовать (mechel|fs|asserts|v8runner)\s*$", "", source, flags=re.M)
        source = source.replace("#Область СтандартныеПроцедурыИФункции",
                                "Перем ОбщийМодуль, РазрядностьПлатформы;\n#Область СтандартныеПроцедурыИФункции", 1)
        self.source = source.replace("\nИнициализация();", "\n")

    def run_script(self, config, harness):
        with tempfile.TemporaryDirectory(prefix="smoke-launch-") as directory:
            directory = Path(directory)
            config_dir = directory / "config with spaces"
            config_dir.mkdir()
            process_dir = directory / "different process cwd"
            process_dir.mkdir()
            profile = config_dir / "smoke.json"
            profile.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
            original = profile.read_bytes()
            script = directory / "check.os"
            script.write_text(self.source + harness, encoding="utf-8-sig")
            result = subprocess.run(
                ["oscript", str(script), "SERVER", "DB", "6541", "--config", str(profile)],
                cwd=process_dir, capture_output=True,
            )
            output = (result.stdout + result.stderr).decode("utf-8", errors="replace")
            self.assertEqual(result.returncode, 0, output)
            self.assertEqual(profile.read_bytes(), original, "Source profile must remain unchanged")

    def test_preparation_and_results(self):
        self.run_script({"reportPath": "./allure/smoke", "projectPath": "./", "reportFormat": "allure",
                         "ПодключатьВнешниеКомпоненты": False}, HARNESS)

    def test_invalid_root_and_missing_config(self):
        self.run_script([], '''
Параметры = ПарсингПереданныхПараметров();
Для Каждого Путь Из СтрРазделить(Параметры["--config"] + ";missing.json", ";") Цикл
 ОшибкаОжидаема = Ложь;
 Попытка
  ПодготовитьЗапуск(Путь);
 Исключение
  ОшибкаОжидаема = Истина;
 КонецПопытки;
 Если Не ОшибкаОжидаема Тогда
  ВызватьИсключение "Invalid or missing profiles must fail before 1C starts";
 КонецЕсли;
КонецЦикла;
''')


if __name__ == "__main__":
    unittest.main()
