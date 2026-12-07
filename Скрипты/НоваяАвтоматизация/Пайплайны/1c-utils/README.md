# Jenkins Shared Library 1c-utils и модуль mechelCi

Подключение `@Library('1c-utils') _` загружает зарегистрированную библиотеку Jenkins. Файл [vars/mechelCi.groovy](vars/mechelCi.groovy) дает Jenkinsfile объект `mechelCi`. Он управляет агентом, параметрами процесса, Credentials, файлами и результатом сборки.

Пакет [mechel для OneScript](../../Библиотека/mechel/README.md) работает внутри `oscript.exe`. В нем клиент API оркестратора, журнал и проверки 1С. Расширение `Mechel.cfe` устанавливается в информационную базу. Их жизненные циклы различаются, поэтому обновление Jenkins Shared Library, пакета OneScript и конфигурации базы выполняют каждый своим способом.

| Тип задачи | Где реализовать |
|---|---|
| Что делает эта джоба и в каком порядке | Jenkinsfile, видимые этапы и условия. |
| Как несколько джоб запускают инструменты, передают секрет или хранят результат | `vars/mechelCi.groovy`. |
| Как составить запрос оркестратору, создать SQL-копию или вызвать клиент 1С | Скрипты OneScript и пакет `mechel`. |
| Как найти агентские программы и рабочие базы | [Общие настройки ERP](../НочнаяСборкаERP/README.md#общие-настройки-erp) и параметры запуска. |

## Подключение

В репозитории, зарегистрированном в Jenkins как `1c-utils`, разместите модуль в корне по пути `vars/mechelCi.groovy`. Путь в комплекте исходников — `НоваяАвтоматизация/Пайплайны/1c-utils/vars/mechelCi.groovy`. Для проверки новой ревизии можно выбрать согласованную ветку или тег в `@Library('1c-utils@имя-ревизии') _`, если библиотека позволяет менять версию. На производственных джобах сейчас используется версия, настроенная для `1c-utils`. [Jenkins Shared Libraries](https://www.jenkins.io/doc/book/pipeline/shared-libraries/)

На Windows-агенте нужны OneScript, пакет `mechel`, скрипты выбранной джобы и доступ на чтение к файлу настроек. Операции восстановления, применения, копирования и рассылки требуют отдельного доступа по назначению. Основные шаги Jenkins предоставляют Pipeline и Credentials Binding. Для `readJSON` и `writeJSON` нужен Pipeline Utility Steps, для `copyArtifacts` — Copy Artifact, для `emailext` — Email Extension. [Pipeline Utility Steps](https://plugins.jenkins.io/pipeline-utility-steps/) · [Copy Artifact](https://plugins.jenkins.io/copyartifact/) · [Email Extension](https://plugins.jenkins.io/email-ext/)

Минимальный Jenkinsfile для проверки загрузки настроек. Он читает сетевой JSON и убирает локальную копию после запуска. Метку агента подставьте из рабочей среды.

```groovy jenkins
@Library('1c-utils') _

pipeline {
    agent { label 'erp_nightly' }
    options { skipDefaultCheckout() }
    stages {
        stage('Проверить общие настройки') {
            steps {
                script {
                    def settings = mechelCi.loadSettings()
                    mechelCi.info("Целей драфтов ${settings.drafts.size()}.")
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

Методы ниже сгруппированы по задаче. Однострочные примеры вызовов предназначены для `script` на агенте. `params.TOKEN` и другие параметры Credentials содержат ID, а значение секрета библиотека получает внутри своего шага.

## Журнал и уведомления

### info

`info(String message)` пишет строку c уровнем INFO, именем джобы и номером сборки в консоль Jenkins. Используйте для выбранной ветки, цели и подтвержденного результата. Пример вызова — `mechelCi.info("Комплект ${bundleId} опубликован.")`. Номера позволяют сопоставить сообщения нескольких джоб.

### debug

`debug(String message)` пишет строку с теми же реквизитами, если `env.MECHEL_LOG_LEVEL` равен `DEBUG`. Пример — `mechelCi.debug("Файлы для сборки ${selection}.")`. Подробности Git и технические решения удобно включать флажком `ENABLE_LOG`. Секреты в сообщения не передавайте.

### notifyResult

`notifyResult(String groupName, String details = '')` отправляет итоговое письмо группе из `mailing-list.json`. Ожидает `MECHEL_MAILING_LIST` после `loadSettings` и результат `SUCCESS`, `FAILURE` или `UNSTABLE`. Группа должна быть массивом строк с адресами, пустой массив пропускает отправку. В письмо попадают название джобы, номер сборки, необязательные подробности и `BUILD_URL`. Ошибка рассылки появляется в консоли, а результат основной работы сохраняется. Пример внутри `post` — `mechelCi.notifyResult('dev', currentBuild.description ?: '')`. `finishNightly` уже вызывает этот метод.

## Настройки и проверка входа

### windowsPath

`windowsPath(value, String field)` принимает абсолютный путь Windows или UNC, переводит прямые косые черты в обратные и убирает завершающий разделитель за пределами корня диска. При недопустимых символах, относительных частях или пустом пути останавливает Jenkinsfile с именем поля. Существование пути проверяется отдельно на агенте. Пример — `def path = mechelCi.windowsPath('D:/ERP Scripts', 'scriptsDirectory')`.

### baseAddress

`baseAddress(value, String field)` валидирует полный адрес `СЕРВЕР:ПОРТ|ИмяИБ` по формату ночной линии, проверяет диапазон порта и возвращает верхний регистр. Пример — `def target = mechelCi.baseAddress('test:6541|ERP_QA', 'target')`. Метод проверяет представление адреса. Защиту приемника и полномочия проверяет операция OneScript.

### draftTargets

`draftTargets(entries, String field = 'drafts')` принимает список объектов с `id` и `address`. Проверяет уникальность ID и имени ИБ, формат адресов и зарезервированные значения. Возвращает новый список объектов `id`, `address` и `name` в исходном порядке. Пример — `def drafts = mechelCi.draftTargets([[id: 'qa-01', address: 'TEST:6541|ERP_QA']])`. Поля конкретных операций, например `sqlServer`, читают из снимка полной конфигурации соответствующие скрипты.

### joinPath

`joinPath(String directory, String name)` соединяет проверенный каталог с именем файла или относительной частью пути, сохраняя разделитель Windows. Пример — `def file = mechelCi.joinPath(env.MECHEL_PLUGINS_DIR, 'fm_draft.epf')`. Для входа из JSON сначала используйте `windowsPath`.

### loadSettings

`loadSettings()` читает `erp-automation.json` с пути из `MECHEL_SETTINGS_FILE` или из `\\ukm-sapp108\ERP_Project`. Если прочитать основной файл не удалось, метод ищет резервный `erp-automation.json` в `C:\OneScript_2\api` или в каталоге из `MECHEL_SCRIPTS_DIR`. На каждое чтение отводится 20 секунд. В журнале виден выбранный путь.

Каждый запуск получает отдельную копию в `mechel-settings/<номер>`, проверенные адреса и пути. В той же папке создаются `run.os` и `oscript.cfg` для поиска пакетов OneScript. Метод возвращает словарь настроек и заполняет `env` путями к программам, скриптам и файлу рассылки. Адрес из `orchestrator.url` передает в `MECHEL_API_URL`. Выполняйте на агенте в начале джобы до обращения к базе. Пример — `def settings = mechelCi.loadSettings()`.

Снимок нужен, чтобы редактирование сетевого файла между этапами не поменяло параметры уже начатого запуска. Файл `mailing-list.json` читается отдельно в момент отправки письма. [Схема настроек и добавление драфта](../НочнаяСборкаERP/README.md#общие-настройки-erp)

### removeSettingsSnapshot

`removeSettingsSnapshot()` удаляет каталог снимка текущей сборки, если `loadSettings` успел записать его путь. Пример в `post.cleanup` — `mechelCi.removeSettingsSnapshot()`. Вызывайте после последних операций OneScript, которым еще нужны локальные настройки. `finishNightly` включает это действие.

## Запуск OneScript и работа с базой

### oneScript

`oneScript(String title, String scriptPath, String action = '', boolean captureOutput = false)` проверяет наличие интерпретатора и файла на агенте, проверяет форму имени подкоманды и вызывает `bat` в UTF-8. Если создан снимок настроек, использует его запускатель и передает путь локального JSON. При `captureOutput=true` возвращает стандартный вывод. Используйте этот режим для короткого машинного ответа вроде JSON, затем проверьте его формат. Ненулевой код процесса останавливает шаг. Примеры — `mechelCi.oneScript('Проверить API', env.MECHEL_DIAGNOSTIC_SCRIPT)` при доступном токене и `def output = mechelCi.oneScript('Прочитать план', env.MECHEL_PREPARE_SCRIPT, 'plan', true)`.

### lock

`lock(String action, String target, String credentialId, boolean detailed)` передает адресу базы токен оркестратора через Credentials Binding и вызывает `БлокировкаИБ.os`. Для ночной линии применяется `lock-and-kick`. Скрипт ставит блокировку начала сеансов и регламентных заданий, подтверждает владельца и завершает активные соединения. Библиотека помечает цель перед вызовом, поскольку ошибка завершения соединений возможна после установки блокировки. `unlock` снимает блокировку начала сеансов, `unlock-with-jobs` также разрешает регламентные задания. Скрипт проверяет владельца. Команда `check-free` проверяет, что перед восстановлением на цели нет блокировки. `lock` оставляет регламентные задания и действующие сеансы в их текущем состоянии. По умолчанию срок новой блокировки установлен до конца 2099 года. При продолжении `MECHEL_LOCK_BUILD_NUMBER` задает владельца из исходной сборки.

В ночной линии после `planNightly` вызов выглядит как `mechelCi.lock('lock-and-kick', target, params.TOKEN, params.ENABLE_LOG)`. Завершение делегируется `finishNightly` с командой, принятой для этой базы.

### enterprise

`enterprise(String action, String title, String logFile, String credentialId)` запускает команду `ЗапуститьОбработкуИБ.os`, передает пароль 1С через Credentials Binding и сохраняет журнал в текущем каталоге `dir`. В `finally` выполняет команду `cleanup` с тем же путем журнала и без нового связывания пароля. Пример — `mechelCi.enterprise('check-login', 'Проверить параметры входа', 'check-login.log', params.ENTERPRISE_PASSWORD)`. Эта команда проверяет требования к запуску. Фактический вход в 1С происходит при запуске выбранной рабочей операции.

| Команда | Что нужно проверить в пайплайне |
|---|---|
| `check`, `check-login` | Адрес, исполняемый файл, учетные данные в окружении. Для `check` нужен файл указанной EPF. |
| `run` | Выбрана нужная обработка в `MECHEL_EPF_FILE`. |
| `apply-cf` | В каталоге сборки есть `1Cv8.cf`. |
| `load-cfe`, `check-cfe`, `apply-cfe` | Есть `Mechel.cfe` и выбран правильный порядок вызовов. |
| `install-toolkit`, `toolkit-roles`, `install-yaxunit`, `install-extension` | Заданы файлы и параметры выбранной операции. Права Toolkit выдаются отдельной командой. |
| `update`, `smoke`, `syntax`, `syntax-cfe` | На месте нужные настройки или обработка. Обновление и проверки могут остановить следующие этапы. |

Для проверки файлов расширений до изменения базы также используются команды `check-extension-file` и `check-yaxunit-file` напрямую через `oneScript`. [Скрипт запуска 1С](../../Скрипты/ПодготовкаИБ/ЗапуститьОбработкуИБ.os)

### withClientCleanup

`withClientCleanup(Closure operation, Closure cleanup)` выполняет операцию и очистку файлов запуска. При двух ошибках первая остается причиной остановки, вторая видна в журнале. Если операция прошла, а очистка завершилась ошибкой, этап останавливается. Пример — `mechelCi.withClientCleanup({ runClient() }, { cleanFiles() })`.

### reportLockState

`reportLockState()` сообщает состояние последней операции с блокировкой при завершении джобы. В журнале различаются подтвержденная блокировка, неподтвержденная установка и неподтвержденное снятие. Вызывайте из `post.cleanup`. Пример — `mechelCi.reportLockState()`.

### archiveDraft

`archiveDraft(String action, String credentialId)` запускает `АрхивироватьДрафт.os` с секретом типа Username with password. `check` проверяет настройки, путь к `sqlcmd.exe` и наличие реквизитов. `backup` создает `.bak` и выполняет `RESTORE VERIFYONLY`. Пароль передается через `SQLCMDPASSWORD`. Вызывайте `backup` после успешной блокировки и до операций, меняющих базу. Пример — `mechelCi.archiveDraft('backup', params.SQL_BACKUP_CREDENTIALS)` внутри `dir(env.MECHEL_RUN_DIR)`. При ошибке команда останавливает этап. [Как настроить SQL-копию](../НочнаяСборкаERP/README.md#архивирование-драфтов)

### restoreNightly

`restoreNightly(String source, String tokenId, String passwordId)` проверяет адреса, создает заявку с текущей целью, записывает ее GUID в `restore-guid.txt` и ждет результат до 120 минут. Для создания заявки пароль `DataExchange` передается отдельно от токена. Опрашивающая команда использует токен и сохраненный GUID. Пример — `mechelCi.restoreNightly(settings.nightly.restoreSource, params.TOKEN, params.ENTERPRISE_PASSWORD)` в рабочем каталоге сборки. При обрыве после принятия заявки проверяйте ее по GUID, прежде чем создавать новую.

### applyMechel

`applyMechel(String credentialId, boolean resume = false)` вызывает `load-cfe`, `check-cfe` и `apply-cfe` в этом порядке. Использует `Mechel.cfe` из рабочего каталога сборки. Сохраняет `load-mechel.log`, `check-mechel.log` и `apply-mechel.log`. С `resume=true` метод сам входит в рабочий каталог и отмечает каждый вызов отдельно. Пример после блокировки — `mechelCi.applyMechel(params.ENTERPRISE_PASSWORD, true)`. Если проверка падает, третий вызов пропускается, а загрузка CFE уже могла завершиться.

## Ночная линия и манифесты

### nightlyWorkspace

`nightlyWorkspace(String target, boolean detailed)` выполняется после `loadSettings`. Устанавливает адрес цели и логирование, выбирает пользователя `DataExchange`, задает `MECHEL_RUN_DIR` и абсолютный `MECHEL_CONFIG_DIR`. В 03 для диспетчера допустима пустая цель. Пример в 01 — `mechelCi.nightlyWorkspace(settings.nightly.target, params.ENABLE_LOG)`. Результат работы метода доступен через `env`.

### planNightly

`planNightly(boolean needIbcmd = false)` читает JSON команды `plan`, проверяет путь к клиенту и формат идентификаторов. При `true` также требует путь к `ibcmd.exe`. Записывает пути и код разрешения запуска в `env` и возвращает ID, который производитель может использовать для публикации. Пример в 01 — `env.MECHEL_ARTIFACT_ID = mechelCi.planNightly(true)`. Потребитель вызывает метод для своей платформы и кода сеанса, а ID комплекта оставляет из манифеста.

### checkNightlyFiles

`checkNightlyFiles(boolean needUpdate, String epf = '')` проверяет наличие скриптов блокировки и запуска клиента. При `needUpdate=true` требует обработку монопольного обновления, а при непустом `epf` — указанный файл. Пример — `mechelCi.checkNightlyFiles(params.START_UPDATE, env.MECHEL_EPF_FILE ?: '')`. Проверка до блокировки экономит время при неверном развертывании.

### fileSelection

`fileSelection(boolean cf, boolean cfe)` возвращает `none`, `cf`, `cfe` или `both`. Пример — `def selection = mechelCi.fileSelection(params.LOAD_CF, params.LOAD_EXT)`. Это общий формат договора с OneScript и манифестом. `none` следует проверять явно, поскольку непустая строка в Groovy истинна.

### checkoutErp

`checkoutErp(String branch, String requestedCommit = '')` получает выбранную ветку в `erp-source`, включает длинные пути только в локальном клоне и возвращает коммит. Передайте сохраненный хеш для продолжения работы из того же кода. Пример — `def commit = mechelCi.checkoutErp('develop')`.

### isErpBranchNameValid

`isErpBranchNameValid(String branch)` проверяет имя ветки перед передачей Git. Пример — `mechelCi.isErpBranchNameValid('hotfix/2.5.27.107')`. Существование ветки подтверждает checkout.

### openCheckpoint

`openCheckpoint(String prefix, String requestedBuild, Map plan)` сохраняет план на агенте либо сверяет его с исходной сборкой. Возвращает рабочую папку и выставляет `MECHEL_LOCK_BUILD_NUMBER` для проверки владельца. Вызывайте в корне workspace и записывайте результат в `env.MECHEL_RUN_DIR`. Пример — `env.MECHEL_RUN_DIR = mechelCi.openCheckpoint('mechel-draft', params.RESUME_BUILD, plan)`. В плане храните только параметры без секретов.

### checkpointDone

`checkpointDone(String key)` проверяет отметку завершенной операции в `MECHEL_RUN_DIR`. Пример — `mechelCi.checkpointDone('locked')` для обязательной проверки прежнего владельца. Вызывайте из корня workspace.

### checkpoint

`checkpoint(String key, Closure operation)` вызывает операцию и записывает отметку только после успешного возврата. Пример — `mechelCi.checkpoint('backup') { dir(env.MECHEL_RUN_DIR) { mechelCi.archiveDraft('backup', params.SQL_BACKUP_CREDENTIALS) } }`. Внешняя заявка на восстановление дополнительно защищена файлом GUID и маркером отправки.

### selectedFiles

`selectedFiles()` возвращает словарь выбранных режимов и имен файлов по `MECHEL_BUILD_SELECTION`. Пример — `def files = mechelCi.selectedFiles()`.

### needsSelectedBuilds

`needsSelectedBuilds()` сообщает, нужен ли checkout для сборки. Пример — `if (mechelCi.needsSelectedBuilds()) { mechelCi.checkoutErp(branch, savedCommit) }`.

### checkSelectedFiles

`checkSelectedFiles()` останавливает этап, если в рабочем каталоге нет файла из выбранного набора. Пример — `mechelCi.checkSelectedFiles()` после скачивания комплекта.

### buildSelectedFiles

`buildSelectedFiles(String description)` собирает выбранные CF и CFE из `erp-source` по одному. Успешные локальные файлы переиспользуются. При отсутствии ранее собранного файла он пересобирается из исходного коммита, который вызывающая джоба получила заранее. Пример — `mechelCi.buildSelectedFiles('из develop')`.

### startBundleUse

`startBundleUse(String consumer, boolean completeSelection = true)` помечает участие в использовании комплекта через `bundle-status`. Вызывайте после чтения манифеста, до скачивания. Для 02 потребитель `mt`, для 04 — ID драфта из настроек. Если вручную выбрана часть файлов, передайте `false`. Такой запуск не подтверждает полное применение комплекта. Пример — `mechelCi.startBundleUse(draft.id, selected == bundle.selection)`. Итоговую отметку записывает `finishNightly`.

### fetchNightlyFiles

`fetchNightlyFiles(String consumer, boolean completeSelection = true)` сохраняет локальную копию выбранных файлов и отметку после успешной проверки копирования. При продолжении с готовыми файлами сбой записи сетевой отметки оставляет предупреждение, сборка использует локальную копию. Если файл удален, джоба пытается снова скачать тот же комплект. Пример — `mechelCi.fetchNightlyFiles('mt')`.

### readNightlyManifest

`readNightlyManifest(String job, String requestedBuild = '', boolean useLocal = false)` копирует `nightly-build.json` в текущий каталог и возвращает проверенный словарь. Положительный `requestedBuild` выбирает конкретную сборку. Пустое значение ищет вызвавшую upstream-сборку. Поддерживаются версии 1 и 2, во второй нормализуются адрес МТ и список драфтов. Пример для 02 и 03 — `def bundle = mechelCi.readNightlyManifest('01_erp_develop_build', params.SOURCE_BUILD)`. Для 04 укажите 03 для режима `dispatcher` или 01 для режима `nightly`. Если этот же манифест уже получен и проверен в исходном запуске, передайте `useLocal=true`, чтобы читать сохраненную копию.

### legacyDraftTargets

`legacyDraftTargets(bundle, List configuredDrafts)` возвращает список целей для старого манифеста версии 1. Если в комплекте есть `retention.txt`, берет оттуда ID и сопоставляет их с текущими настройками. При отсутствующем ожидаемом ID останавливает запуск. Если файла правил нет, журнал сообщает, что используются текущие драфты. Вызывается в 03 для старого манифеста — `def targets = mechelCi.legacyDraftTargets(bundle, settings.drafts)`. Для версии 2 список уже есть в самом манифесте.

### archiveNightlyManifest

`archiveNightlyManifest()` сохраняет `nightly-build.json` из `env.MECHEL_RUN_DIR` в Jenkins Artifacts. Если манифест не создан, шаг завершится ошибкой. В 01 вызывается после публикации, в 03 — до постановки задач 04 в очередь. Пример — `mechelCi.archiveNightlyManifest()`. Для чтения из другой джобы требуется разрешение Copy Artifact.

### finishNightly

`finishNightly()` архивирует журналы и GUID, записывает статус использования комплекта, удаляет подтвержденные временные файлы и отправляет итог группе `dev`. После прерванного запуска локальные CF/CFE сохраняются для повтора. Пример — `mechelCi.finishNightly()` в `post.cleanup`. Старая форма с тремя аргументами поддерживается. Базу открывает последний успешный этап Jenkinsfile.

## Как развивать модуль

Вносите общую функцию, когда она повторяется и ее параметры можно объяснить без ссылок на одну конкретную джобу. Для нового метода запишите вход, выход, побочные действия, способ проверки и того, кто убирает последствия при ошибке. Прогоните логику отдельно и выполните пробный запуск на учебном агенте. Если меняется схема манифеста, проверьте успешный повтор со старой сборкой. [Урок о собственной библиотеке](../../../КурсJenkins/09_Shared_Library.md) · [Урок об отладке и выпуске](../../../КурсJenkins/10_ПроектированиеИОтладка.md)
