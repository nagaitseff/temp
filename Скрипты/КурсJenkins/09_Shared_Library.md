# Урок 9. Создаем Jenkins Shared Library

[Маршрут курса](README.md) · [Предыдущий урок](08_Groovy.md) · [Следующий урок](10_ПроектированиеИОтладка.md)

У двух джоб повторяются проверка параметров и строка журнала. Сделаем один Git-репозиторий с этими правилами. Jenkins будет загружать его при запуске, а мы сможем обновить правило в одном месте и проверить обе джобы.

## Три каталога

| Каталог | Что положить | Пример обращения |
|---|---|---|
| `vars` | Вход в библиотеку для Jenkinsfile. Здесь удобно получать параметры работы, вызывать шаги Jenkins и связывать их с логикой. Имя файла становится именем в Pipeline. | `vars/trainingCi.groovy` → `trainingCi.plan(...)` |
| `src` | Классы Groovy с предметной логикой. Путь соответствует имени пакета, как в Java. | `src/org/example/ci/RunPlan.groovy` → `import org.example.ci.RunPlan` |
| `resources` | Шаблоны, JSON и другие файлы, которые должны идти вместе с версией библиотеки. Для примера используйте внешнюю библиотеку из Git. | `libraryResource('ci/defaults.json')` |

Правила обучения можно хранить в `resources`, потому что они меняются вместе с кодом урока. В ERP пути и список баз меняет оператор. Они лежат в сетевом JSON, который агент копирует на время сборки. Секреты от обоих вариантов хранятся в Jenkins Credentials. [Расширение Jenkins через Shared Libraries](https://www.jenkins.io/doc/book/pipeline/shared-libraries/)

## Соберите учебный репозиторий

```text
training-ci/
├── resources/ci/defaults.json
├── src/org/example/ci/RunPlan.groovy
└── vars/trainingCi.groovy
```

**`resources/ci/defaults.json`**

```json
{
  "defaultBranch": "develop"
}
```

**`src/org/example/ci/RunPlan.groovy`**

```groovy library
package org.example.ci

class RunPlan {
    static Map create(String rawBranch, boolean publish, String defaultBranch) {
        String branch = rawBranch?.trim() ?: defaultBranch
        if (!(branch ==~ /[A-Za-z0-9][A-Za-z0-9._\/-]{0,79}/)) {
            throw new IllegalArgumentException('Укажите учебную ветку без пробелов')
        }
        return [version: 1, branch: branch, publish: publish]
    }
}
```

Это ограничение поля учебного проекта. Для реального Git добавьте проверку правил именования веток своего репозитория и проверку существования ветки.

**`vars/trainingCi.groovy`**

```groovy library
import org.example.ci.RunPlan

def plan(String rawBranch, boolean publish) {
    def settings = readJSON text: libraryResource('ci/defaults.json'), returnPojo: true
    return RunPlan.create(rawBranch, publish, settings.defaultBranch)
}

def note(String message) {
    echo "[TRAINING] [${env.JOB_NAME} #${env.BUILD_NUMBER}] ${message}"
}
```

Класс `RunPlan` вычисляет словарь и легко проверяется локально. `trainingCi` знает о Jenkins и добавляет чтение ресурса и журнал. При переносе расчета в новую систему пригодится тот же класс.

## Подключите библиотеку к двум джобам

1. Сохраните файлы в корне учебного Git-репозитория, сделайте коммит и создайте тег `v1`.
2. Зарегистрируйте библиотеку с именем `training-ci` в конфигурации учебной папки либо попросите администратора зарегистрировать ее для стенда. Если доступны Modern SCM и Git, выберите Git и адрес репозитория. Укажите версию по умолчанию `v1` и разрешите выбирать версию из Jenkinsfile, если политика стенда это позволяет. Для частного Git выберите идентификатор учетных данных.
3. Для `readJSON` нужен Pipeline Utility Steps. Откройте **Pipeline Syntax**, чтобы проверить доступность шага. Для учебного примера достаточно обычной библиотеки с правилами sandbox. Право записи в доверенную глобальную библиотеку дает доступ к выполнению кода с полномочиями Jenkins, поэтому оно должно контролироваться администраторами. [Варианты регистрации библиотеки](https://www.jenkins.io/doc/book/pipeline/shared-libraries/)
4. Создайте две учебные джобы и вставьте один Jenkinsfile в обе. Если смена версии запрещена, уберите `@v1` из аннотации и используйте согласованную версию по умолчанию.

```groovy jenkins
@Library('training-ci@v1') _

pipeline {
    agent any
    options { skipDefaultCheckout() }
    parameters {
        string(name: 'BRANCH', defaultValue: '', description: 'Учебное имя ветки')
        booleanParam(name: 'PUBLISH', defaultValue: false, description: 'Подготовить публикацию')
    }
    stages {
        stage('План') {
            steps {
                script {
                    def result = trainingCi.plan(params.BRANCH, params.PUBLISH)
                    trainingCi.note("Ветка ${result.branch}. Публикация ${result.publish}.")
                }
            }
        }
    }
}
```

Ожидаемый результат с пустой веткой — `develop` и `false`. С веткой `release/example` получите ее имя. С `bad branch` этап остановится. Оба Jenkinsfile продолжают вызывать один метод.

Отдельный файл `vars/trainingCi.txt` с кратким описанием методов помогает тем, кто открывает справочник глобальных переменных Jenkins. В библиотеку также можно добавить собственный шаг, например `vars/lessonNote.groovy` с методом `def call(String text) { echo text }`. Тогда из `steps` его вызывают как `lessonNote('Готово')`. [Глобальные переменные и собственные шаги](https://www.jenkins.io/doc/book/pipeline/shared-libraries/#defining-custom-steps)

## Выпустите вторую версию

В ветке библиотеки обновите `defaultBranch` на `main`, выпустите тег `v2` и подключите его только в одной учебной джобе. Запустите обе с пустым `BRANCH`, сравните журнал, затем верните тестовую джобу на `v1`. При изменении интерфейса метода заранее решите, как переходят существующие Jenkinsfile. Совместимый вариант — сначала добавить новый параметр с ожидаемым значением по умолчанию.

У библиотеки есть два типа проверки. Для `RunPlan` подойдут локальные `assert`. Сценарий загрузки ресурса, работу `readJSON`, правильность агента и полномочия проверяет сборка в учебном Jenkins. Держите состояние запуска в простых параметрах, локальных значениях и артефактах. Поля глобальной переменной из `vars` для хранения результата между этапами или сборками создают сложности при возобновлении. [Советы по тестированию библиотек](https://www.jenkins.io/doc/book/pipeline/shared-libraries/#pretesting-library-changes)

Откройте рабочий `mechelCi` и найдите `loadSettings()`, `oneScript()` и `archiveDraft()`. Первый метод читает общий JSON и готовит копию настроек для запуска. Второй запускает нужный файл на агенте. Третий вызывает тот же запуск со скриптом бэкапа и передает секрет из Jenkins. [Примеры вызовов mechelCi](../НоваяАвтоматизация/Пайплайны/1c-utils/README.md)

Потренируйтесь на ресурсах учебной библиотеки. Добавьте в ее JSON поле `reportEnabled` и прочитайте его в обеих джобах. Пусть одна пишет отчет при `true`, а другая только показывает состояние флажка. Затем перенесите файл настройки в другой каталог и проверьте, что для этого достаточно изменить путь чтения в одном месте.

## Объясните по Фейнману

1. Где Jenkins возьмет `trainingCi`, где найдется `RunPlan` и кто прочитает JSON?
2. Почему одна джоба выводит `main`, а другая `develop` при одинаковой форме?
3. Что лучше передать методом, если два пайплайна используют разное имя артефакта? Что вы положите в Credentials, если публикация требует токен?

<details>
<summary>Ответы для самопроверки</summary>

`trainingCi` загружается из `vars` подключенной версии Git. Класс берется из `src` по имени пакета. Ресурс читает `libraryResource`, а текст преобразует `readJSON`. Версии `v1` и `v2` содержат разные значения по умолчанию. Имя артефакта можно передать аргументом или взять из настроек, а токен — из Credentials в области шага публикации.

</details>

[Дальше — проектирование, отладка и выпуск](10_ПроектированиеИОтладка.md)
