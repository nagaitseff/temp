# mechelCi в Jenkins

`mechelCi` — файл общей библиотеки Jenkins `1c-utils`. Он читает настройки, запускает OneScript, переносит файлы между сборками и сохраняет журналы. В Jenkinsfile остаются этапы и условия запуска.

Скрипты `.os` выполняются на Windows-агенте. Они используют пакет `mechel` для запросов к оркестратору. `Mechel.cfe` — расширение, которое устанавливается в базу. [Библиотека OneScript](../lib/mechel/README.md)

## Подключение

Поместите [mechelCi.groovy](vars/mechelCi.groovy) в папку `vars` репозитория, зарегистрированного в Jenkins под именем `1c-utils`. В начале Jenkinsfile подключите библиотеку строкой `@Library('1c-utils') _`.

Для проверки достаточно прочитать настройки. Замените метку агента, если у вас другая.

```groovy
@Library('1c-utils') _

pipeline {
    agent { label 'erp_nightly' }
    options { skipDefaultCheckout() }
    stages {
        stage('Прочитать настройки') {
            steps {
                script {
                    def settings = mechelCi.loadSettings()
                    mechelCi.info("Драфтов в настройках: " + settings.drafts.size())
                }
            }
        }
    }
    post {
        cleanup {
            script { mechelCi.removeSettingsSnapshot() }
        }
    }
}
```

Pipeline Utility Steps нужен для чтения JSON, Copy Artifact — для получения файлов другой сборки, Email Extension — для писем. Для общей очереди работ с базой нужен Lockable Resources.

## Настройки и адреса

### loadSettings

`def settings = mechelCi.loadSettings()` читает общий `erp-automation.json`, проверяет поля и возвращает настройки. При недоступности сетевого файла пробует локальную копию. Передает пути и параметры подключения следующим шагам через `env`.

### removeSettingsSnapshot

`mechelCi.removeSettingsSnapshot()` удаляет рабочую копию настроек сборки. Вызывайте в `post.cleanup` или используйте `finishNightly()`, который уже выполняет очистку.

### windowsPath

`mechelCi.windowsPath('D:/ERP Scripts', 'scriptsDirectory')` приводит абсолютный путь к виду Windows. При ошибке выводит имя поля. Наличие файла проверяйте на агенте.

### joinPath

`mechelCi.joinPath(env.MECHEL_PLUGINS_DIR, 'fm_draft.epf')` добавляет имя файла к каталогу.

### configuredFile

`mechelCi.configuredFile('fm_draft.epf', env.MECHEL_PLUGINS_DIR, 'plugins.draftMaintenance')` ищет имя в указанном каталоге. Если в настройке полный путь, проверяет его и возвращает как есть в формате Windows.

### baseAddress

`mechelCi.baseAddress('test:6541|ERP_QA', 'target')` проверяет порт и форму адреса, затем возвращает адрес в верхнем регистре.

### draftTargets

`mechelCi.draftTargets([[id: 'qa-01', address: 'TEST:6541|ERP_QA']])` проверяет адреса и повторы. Возвращает список с полями `id`, `address`, `name` в исходном порядке.

## Журнал и письма

### info

`mechelCi.info('Комплект опубликован')` пишет сообщение с именем и номером сборки.

### debug

`mechelCi.debug('Файлы выбраны')` пишет сообщение только при `MECHEL_LOG_LEVEL=DEBUG`. Подробный журнал включается флажком джобы.

### notifyResult

`mechelCi.notifyResult(env.MECHEL_MAIL_GROUP ?: 'dev', currentBuild.description ?: '')` получает адреса группы из `mailing-list.json` и передает их в `sendBuildResult`. Пустой список адресов пропускает отправку.

### sendBuildResult

`mechelCi.sendBuildResult('dev@example.org,qa@example.org', currentBuild.description ?: '')` отправляет письмо по указанным адресам.

- При успешной сборке письмо содержит результат и ссылку на сборку.
- При `FAILURE` или `UNSTABLE` дополнительно прикладывается сжатый журнал Jenkins и `logs.zip` с файлами `.log` из рабочего каталога сборки (`MECHEL_RUN_DIR` или `MECHEL_CLEANUP_DIR`). В письме есть ссылка на артефакты Jenkins.
- Если архив журналов создать не удалось, письмо все равно отправляется с журналом Jenkins. Временный архив удаляется после отправки. Ошибка письма остается в журнале, статус основной работы сохраняется.

Метод вызывается после сохранения журналов в артефактах и до удаления рабочего каталога. Используются уже подключенные плагины Email Extension и Pipeline Utility Steps. Размер вложений зависит от настройки Email Extension и почтового сервера.

## Запуск OneScript и работа с базой

### oneScript

`mechelCi.oneScript('Проверить API', env.MECHEL_DIAGNOSTIC_SCRIPT)` проверяет файлы запуска и вызывает OneScript. Третий аргумент задает подкоманду. Четвертый, `true`, возвращает вывод скрипта. Ненулевой код процесса останавливает шаг.

### targetResource

`mechelCi.targetResource(env.MECHEL_RESTORE_TARGET)` возвращает имя ресурса Jenkins по имени ИБ из полного адреса. Так одна база с разными DNS-именами сервера попадает в одну очередь. Вызывайте после чтения настроек.

### lock

`mechelCi.lock(action, target, params.TOKEN, detailed)` вызывает скрипт блокировки. `lock-and-kick` закрывает вход и фоновые задания и завершает сеансы. `unlock-with-jobs` открывает вход и фоновые задания после успешных операций. `lock` и `unlock` меняют запрет входа. `check-free` проверяет состояние перед заявкой на восстановление.

Изменения базы выполняйте внутри общей очереди Jenkins. Ниже показано место для операций вашей джобы.

```groovy
lock(resource: mechelCi.targetResource(target), variable: 'MECHEL_TARGET_LOCK') {
    mechelCi.lock('lock-and-kick', target, params.TOKEN, params.ENABLE_LOG)
    // Здесь выполняются изменения базы.
    mechelCi.lock('unlock-with-jobs', target, params.TOKEN, params.ENABLE_LOG)
}
```

Если операция упадет, Jenkins освободит место в очереди. Запреты в 1С останутся до продолжения, переназначения или ручного снятия.

В рабочих Jenkinsfile очередь ставится на родительский этап через `options { lock(targetLockOptions) }`. Адрес добавляется в `targetLockOptions.resource` после проверки параметров. Вложенные этапы объявлены в `stages`, а условия указаны в `when`. Так Jenkins сохраняет их в схеме и помечает отключенные этапы как пропущенные.

### reportLockState

`mechelCi.reportLockState()` сообщает, подтвердил ли оркестратор установку или снятие блокировки. Обычно вызывается при завершении джобы.

### enterprise

`mechelCi.enterprise('update', 'Обновить данные ERP', 'update-erp.log', params.ENTERPRISE_PASSWORD)` запускает команду 1С, подставляет секрет и сохраняет журнал. Временные файлы запуска очищаются после вызова. [Команды скрипта запуска 1С](../../Скрипты/README.md)

### withClientCleanup

`mechelCi.withClientCleanup({ runClient() }, { cleanFiles() })` выполняет операцию и затем очистку. Если упали обе, первой причиной остается ошибка операции.

### archiveDraft

`mechelCi.archiveDraft('check', params.TOKEN)` проверяет настройки бэкапа. Команда `backup` заказывает файл через оркестратор или продолжает опрос сохраненной заявки. Вызывайте ее из рабочей папки сборки после блокировки и до изменения базы. [Как продолжить бэкап](../НочнаяСборкаERP/Инструкция/README.md#архивирование-драфтов)

### restoreNightly

`mechelCi.restoreNightly(settings.nightly.restoreSource, params.TOKEN, params.ENTERPRISE_PASSWORD)` заказывает восстановление и ждет до 120 минут. При повторе использует сохраненный `restore-guid.txt`. Четвертый необязательный аргумент `true` заказывает свежую онлайн-копию через параметр оркестратора `makecopy`, как в хотфиксе.

### applyMechel

`mechelCi.applyMechel(params.ENTERPRISE_PASSWORD, true)` загружает, проверяет и применяет `Mechel.cfe`. При `true` сохраняет результат каждой операции для повтора. Ошибка проверки останавливает применение.

## Ветка, файлы и повтор сборки

### nightlyWorkspace

`mechelCi.nightlyWorkspace(settings.nightly.target, params.ENABLE_LOG)` задает рабочую папку, адрес базы, пользователя `DataExchange` и уровень журнала. Вызывайте после `loadSettings()`. Для джобы `03` допустим пустой адрес.

### nightlyFilesDirectory и removeNightlyWorkFiles

`mechelCi.nightlyFilesDirectory(id)` возвращает путь к сетевому комплекту в `artifactsRoot/develop/nightly`. С аргументом `true` возвращает рабочую папку в `develop/nightly-work`. Поместите путь в `MECHEL_FILES_DIR`, чтобы собирать и устанавливать CF/CFE с общего ресурса, сохраняя журналы в workspace.

`mechelCi.removeNightlyWorkFiles()` удаляет рабочую папку по `MECHEL_WORK_FILES_ID`. Вызывайте в `post.cleanup`. Готовые файлы в `develop` и опубликованные комплекты сохраняются.

### planNightly

`env.MECHEL_ARTIFACT_ID = mechelCi.planNightly(true)` находит клиент 1С, проверяет `ibcmd.exe` при `true` и возвращает новый идентификатор комплекта. Для готового комплекта сохраняйте его исходный идентификатор. Код входа `/UC` загружает `loadSettings()`.

### checkNightlyFiles

`mechelCi.checkNightlyFiles(true, env.MECHEL_EPF_FILE ?: '')` проверяет файлы блокировки и запуска 1С. При `true` проверяет также обработку монопольного обновления. Непустой второй аргумент добавляет проверку указанной обработки.

### fileSelection

`mechelCi.fileSelection(params.LOAD_CF, params.LOAD_EXT)` возвращает `cf`, `cfe`, `both` или `none`. Сравнивайте результат с `'none'` явно: в Groovy любая непустая строка считается истинной.

### checkoutErp

`def commit = mechelCi.checkoutErp('develop')` обновляет рабочую копию в `erp-source` и возвращает коммит. Второй аргумент задает точный коммит для продолжения.

### isErpBranchNameValid

`mechelCi.isErpBranchNameValid('hotfix/2.5.27.107')` проверяет запись имени ветки. Существование ветки подтверждается при обращении к Git.

### openCheckpoint

`env.MECHEL_RUN_DIR = mechelCi.openCheckpoint('mechel-draft', params.RESUME_BUILD, plan)` сохраняет план и возвращает папку запуска. При повторе сверяет исходную папку, агент и план. Передавайте параметры работы без секретов.

### checkpointDone

`mechelCi.checkpointDone('locked')` проверяет отметку об успешном выполнении операции. Вызывайте из корня рабочего каталога джобы.

### checkpoint

`mechelCi.checkpoint('backup') { ... }` выполняет блок один раз и ставит отметку после успеха. Номер заявки или имя файла бэкапа хранится отдельно, чтобы повтор продолжил опрос.

### selectedFiles

`def files = mechelCi.selectedFiles()` возвращает выбранные виды файлов и их имена по `MECHEL_BUILD_SELECTION`.

### needsSelectedBuilds

`mechelCi.needsSelectedBuilds()` проверяет, остались ли файлы, которые еще нужно собрать.

### checkSelectedFiles

`mechelCi.checkSelectedFiles()` останавливает шаг, если в папке сборки отсутствует выбранный файл.

### buildSelectedFiles

`mechelCi.buildSelectedFiles('из develop')` собирает CF/CFE из `erp-source`. Готовые локальные файлы используются повторно. Сначала получите коммит, из которого нужно собрать недостающие файлы.

## Передача комплекта другой джобе

### readNightlyManifest

`mechelCi.readNightlyManifest('01_erp_develop_build', params.SOURCE_BUILD)` получает и проверяет `nightly-build.json`. С номером берет конкретную сборку, с пустым значением ищет вызвавшую. Третий аргумент `true` читает уже сохраненную локальную копию.

Поле `selection` описывает опубликованные файлы, `mtSelection` определяет файлы для обновления МТ, `draftSelection` определяет файлы драфтов. Для старых манифестов без `mtSelection` используется `selection`. `sourceBuild` содержит номер исходной сборки при повторной передаче готового комплекта.

### publishReadyDevelop

`def bundle = mechelCi.publishReadyDevelop(settings, ['mt'])` создает отдельный сетевой комплект из готовых `1Cv8.cf` и `Mechel.cfe` в `artifactsRoot/develop` и возвращает его манифест. Первый аргумент — общие настройки из `loadSettings()`, второй — список получателей (`mt` или идентификаторы драфтов из настроек). Для всех драфтов вызов выглядит так.

```groovy
def bundle = mechelCi.publishReadyDevelop(settings, settings.drafts.collect { it.id })
writeJSON file: 'nightly-build.json', json: bundle
```

Вызывайте в рабочем каталоге текущей сборки после `nightlyWorkspace`. Метод проверяет и копирует оба опубликованных файла под общим ресурсом блокировки Jenkins, поэтому наши параллельные публикации не смешивают версии файлов. Репозиторий для этой операции не нужен.

### legacyDraftTargets

`mechelCi.legacyDraftTargets(bundle, settings.drafts)` сопоставляет список драфтов старого комплекта из `retention.txt` с текущими адресами. В версии 2 список записан в `nightly-build.json`.

### archiveNightlyManifest

`mechelCi.archiveNightlyManifest()` сохраняет `nightly-build.json` в **Artifacts** из рабочей папки текущей сборки.

### startBundleUse

`mechelCi.startBundleUse(draft.id, selected == bundle.selection)` отмечает, что джоба начала использовать комплект. Отметка защищает файлы от очистки. Для МТ используется идентификатор `mt`. Второй аргумент показывает, взят ли комплект целиком.

### fetchNightlyFiles

`mechelCi.fetchNightlyFiles('mt')` сохраняет выбранные файлы в рабочую папку. Если при продолжении осталась готовая копия, использует ее. Иначе скачивает тот же комплект. При выборе только части комплекта передайте `false` вторым аргументом.

### finishNightly

`mechelCi.finishNightly()` в `post.cleanup` сохраняет журналы и данные заявок, записывает результат работы с комплектом и отправляет письмо. В успешном запуске удаляет локальные файлы сборки. После сбоя оставляет их для продолжения. Базу открывает последний успешный этап Jenkinsfile.

В `01` вызов `mechelCi.finishNightly('', false, '', false)` завершает очистку перед постановкой зависимых джоб в очередь. Письмо отправляется отдельным вызовом `notifyResult` после попытки запуска обеих джоб, чтобы ошибка постановки была отражена в результате.
