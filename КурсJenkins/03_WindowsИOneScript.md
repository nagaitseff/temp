# Урок 3. Вызов OneScript на Windows

Jenkins передает данные дочернему процессу через окружение, а процесс сообщает об успехе кодом выхода. В рабочем пайплайне тот же подход используется для восстановления базы и сборки 1С. Jenkins выбирает этап и передает настройки. Операцию выполняет `.os`.

В новой джобе вставьте Jenkinsfile целиком. Замените `windows` на метку своего Windows-агента, а путь к `oscript.exe` — на установленный у вас. `dir` задает рабочий каталог для вложенных шагов. Учебный `.os` сохраняется в рабочем каталоге самой джобы.

```groovy
pipeline {
    agent { label 'windows' }
    options {
        skipDefaultCheckout()
    }
    parameters {
        booleanParam(name: 'FAIL_DEMO', defaultValue: false, description: 'Проверить обработку сбоя')
    }
    stages {
        stage('Запуск OneScript') {
            steps {
                dir('lesson3') {
                    writeFile file: 'check.os', encoding: 'UTF-8', text: '''
Если ПолучитьПеременнуюСреды("FAIL_DEMO") = "1" Тогда
    Сообщить("Учебный отказ OneScript");
    ЗавершитьРаботу(7);
КонецЕсли;
Сообщить("OneScript получил параметры");
'''
                    withEnv(['FAIL_DEMO=' + (params.FAIL_DEMO ? '1' : '0')]) {
                        bat encoding: 'UTF-8', script: '''@echo off
chcp 65001 >nul
"C:\\OneScript_2\\bin\\oscript.exe" -encoding=utf-8 "check.os"
exit /b %ERRORLEVEL%
'''
                    }
                }
            }
        }
    }
}
```

При снятом флажке ищите `OneScript получил параметры` и `SUCCESS`. При включенном ожидайте `Учебный отказ OneScript` и `FAILURE`. По умолчанию `bat` считает ненулевой код ошибкой. Параметр `returnStatus: true` возвращает код в Groovy для явной обработки. [Шаг bat](https://www.jenkins.io/doc/pipeline/steps/workflow-durable-task-step/#bat-windows-batch-script)

**Задание.** Перенесите вызов `bat` внутрь `script`, включите `returnStatus: true` и напишите проверку, которая при коде `7` завершит сборку сообщением `OneScript отклонил учебную задачу`. Сохраните обработку остальных ненулевых кодов.

## Объясните по Фейнману

Объясните, как Jenkins передает значение скрипту и как узнает, что процесс завершился с ошибкой.

## Самопроверка

Получите код через `def code = bat(returnStatus: true, ...)`. Для `code == 7` вызовите `error('OneScript отклонил учебную задачу')`. Для остальных ненулевых кодов вызовите `error` и укажите полученный код.

[Предыдущий урок](02_РешенияНаGroovy.md) · [К оглавлению](README.md) · [Следующий урок](04_GitИУсловия.md)
