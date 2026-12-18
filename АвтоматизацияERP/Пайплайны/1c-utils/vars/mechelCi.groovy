def info(String message) {
    echo "[INFO] [${env.JOB_NAME} #${env.BUILD_NUMBER}] ${message}"
}

def debug(String message) {
    if (env.MECHEL_LOG_LEVEL == 'DEBUG') {
        echo "[DEBUG] [${env.JOB_NAME} #${env.BUILD_NUMBER}] ${message}"
    }
}

def oneScript(String title, String scriptPath, String action = '', boolean captureOutput = false) {
    if (!env.OSCRIPT_PATH || !fileExists(env.OSCRIPT_PATH)) {
        error("На агенте ${env.NODE_NAME} не найден OneScript по пути ${env.OSCRIPT_PATH ?: '(путь не задан)'}. Проверьте runtime.oneScriptRoot и runtime.executable в erp-automation.json.")
    }
    if (!scriptPath || !fileExists(scriptPath)) {
        error("На агенте не найден скрипт ${scriptPath ?: '(путь не задан)'}.")
    }
    if (action && !(action ==~ /[a-z][a-z0-9-]*/)) {
        error('Недопустимое имя команды OneScript.')
    }

    def launchEnvironment = ["MECHEL_ENTRY_SCRIPT=${scriptPath}", "MECHEL_STEP_ACTION=${action}",
                             "MECHEL_RUN_SCRIPT=${env.MECHEL_SCRIPT_LAUNCHER ?: scriptPath}"]
    if (env.MECHEL_SETTINGS_SNAPSHOT) {
        launchEnvironment.add("MECHEL_SETTINGS_FILE=${env.MECHEL_SETTINGS_SNAPSHOT}")
    }
    debug("${title}. Скрипт ${scriptPath}. Команда ${action ?: '(без аргументов)'}.")
    def command = '''@echo off
chcp 65001 >nul
"%OSCRIPT_PATH%" -encoding=utf-8 "%MECHEL_RUN_SCRIPT%" %MECHEL_STEP_ACTION%
'''
    return withEnv(launchEnvironment) {
        if (captureOutput) {
            return bat(label: title, encoding: 'UTF-8', returnStdout: true, script: command)
        }
        def exitCode = bat(label: title, encoding: 'UTF-8', returnStatus: true, script: command)
        if (exitCode != 0) {
            error("${title}. OneScript завершился с кодом ${exitCode}. Причина указана в сообщениях скрипта выше.")
        }
        return null
    }
}

def lock(String action, String target, String credentialId, boolean detailed) {
    def title = [
        'check-free': 'Проверить блокировку перед восстановлением',
        lock: 'Запретить вход новых сеансов',
        'lock-and-kick': 'Запретить новые сеансы и регламентные задания, завершить действующие соединения',
        unlock: 'Разрешить вход новых сеансов',
        'unlock-with-jobs': 'Разрешить вход и регламентные задания'
    ][action]
    if (!title) {
        error('Неизвестное действие с блокировкой базы.')
    }
    def locking = action in ['lock', 'lock-and-kick']
    def unlocking = action in ['unlock', 'unlock-with-jobs']
    def guarded = env.MECHEL_TARGET_LOCK == targetResource(target)
    withEnv(["MECHEL_RESTORE_TARGET=${target}", "MECHEL_LOG_LEVEL=${detailed ? 'DEBUG' : 'INFO'}",
             "MECHEL_TARGET_GUARDED=${guarded}"]) {
        withCredentials([string(credentialsId: credentialId, variable: 'MECHEL_API_TOKEN')]) {
            if (locking || unlocking) {
                env.MECHEL_LOCK_TARGET = target
                env.MECHEL_LOCK_OUTCOME = locking ? 'acquiring' : 'releasing'
            }
            oneScript(title, env.MECHEL_LOCK_SCRIPT, action)
            if (locking) {
                env.MECHEL_LOCK_OUTCOME = 'held'
            }
            if (unlocking) {
                env.MECHEL_LOCK_TARGET = ''
                env.MECHEL_LOCK_OUTCOME = 'released'
            }
        }
    }
}

def reportLockState() {
    if (env.MECHEL_LOCK_TARGET) {
        def owner = env.MECHEL_LOCK_BUILD_NUMBER ?: env.BUILD_NUMBER
        def status = [
            held: 'Блокировка подтверждена и сохранена.',
            acquiring: 'Установка блокировки не подтверждена. Она могла примениться до сбоя.',
            releasing: 'Снятие блокировки не подтверждено.'
        ][env.MECHEL_LOCK_OUTCOME] ?: 'Итог операции с блокировкой не подтвержден.'
        info("${env.MECHEL_LOCK_TARGET}. ${status} Сверьте состояние в оркестраторе и владельца сборки #${owner}.")
    }
}

def withClientCleanup(Closure operation, Closure cleanup) {
    def completed = false
    try {
        operation()
        completed = true
    } finally {
        if (completed) {
            cleanup()
        } else {
            catchError(buildResult: 'FAILURE', catchInterruptions: false, message: 'После ошибки 1С также не удалось очистить файлы запуска') {
                cleanup()
            }
        }
    }
}

def enterprise(String action, String title, String logFile, String credentialId) {
    withEnv(["MECHEL_ENTERPRISE_LOG=${pwd()}/${logFile}"]) {
        withClientCleanup({
            withCredentials([string(credentialsId: credentialId, variable: 'MECHEL_ENTERPRISE_PASSWORD')]) {
                oneScript(title, env.MECHEL_ENTERPRISE_SCRIPT, action)
            }
        }, {
            oneScript('Очистка файлов запуска 1С', env.MECHEL_ENTERPRISE_SCRIPT, 'cleanup')
        })
    }
}

def sendBuildResult(String recipients, String details = '') {
    def status = [SUCCESS: 'Успешно', FAILURE: 'Ошибка', UNSTABLE: 'Нестабильно'][currentBuild.currentResult]
    if (!status || !recipients?.trim()) {
        return
    }
    def subject = "${status}. ${env.JOB_NAME} #${env.BUILD_NUMBER}"
    def attachLogs = currentBuild.currentResult in ['FAILURE', 'UNSTABLE']
    def logDirectory = env.MECHEL_RUN_DIR ?: env.MECHEL_CLEANUP_DIR
    def mailDir = ".mechel-mail-logs-${env.BUILD_NUMBER}"
    def zipPath = "${mailDir}/logs.zip"
    def archiveReady = false

    catchError(buildResult: 'SUCCESS', catchInterruptions: false, message: 'Ошибка уведомления Lotus') {
        try {
            if (attachLogs && logDirectory) {
                catchError(buildResult: 'SUCCESS', catchInterruptions: false,
                    message: 'Не удалось подготовить архив журналов. Отправляем письмо с журналом Jenkins.') {
                    if (findFiles(glob: "${logDirectory}/*.log").length > 0) {
                        zip zipFile: zipPath, dir: logDirectory, glob: '*.log', overwrite: true
                        archiveReady = true
                    }
                }
            }
            def body = [subject, details, env.BUILD_URL]
            if (attachLogs && env.BUILD_URL) {
                body.add("Журналы сборки: ${env.BUILD_URL}artifact/")
            }
            emailext subject: subject, body: body.findAll { it }.join('\n'), mimeType: 'text/plain',
                from: 'jenkins@mechel.com', to: recipients, attachLog: attachLogs, compressLog: attachLogs,
                attachmentsPattern: archiveReady ? zipPath : ''
            info(attachLogs ? 'Уведомление Lotus отправлено с журналами.' : 'Уведомление Lotus отправлено.')
        } finally {
            if (attachLogs && fileExists(mailDir)) {
                dir(mailDir) { deleteDir() }
            }
        }
    }
}

def notifyResult(String groupName, String details = '') {
    if (!(currentBuild.currentResult in ['SUCCESS', 'FAILURE', 'UNSTABLE']) || !env.MECHEL_MAILING_LIST) {
        return
    }
    def recipients = ''
    catchError(buildResult: 'SUCCESS', catchInterruptions: false, message: 'Ошибка уведомления Lotus') {
        dir(".mechel-mail-${env.BUILD_NUMBER}") {
            try {
                bat label: 'Получить список рассылки', script: '''@echo off
copy /Y "%MECHEL_MAILING_LIST%" "mailing-list.json" >nul
'''
                def mailingList = readJSON file: 'mailing-list.json', returnPojo: true
                if (!(mailingList instanceof Map) || !(mailingList[groupName] instanceof List)) {
                    error("В mailing-list.json ожидается массив адресов для группы ${groupName}.")
                }
                def addresses = mailingList[groupName]
                if (addresses.any { !(it instanceof String) || !it.trim() }) {
                    error("Группа ${groupName} содержит пустой адрес или значение другого типа.")
                }
                recipients = addresses.collect { it.trim() }.unique().join(',')
            } finally {
                deleteDir()
            }
        }
        if (recipients) {
            info("Отправляем уведомление Lotus группе ${groupName}.")
            sendBuildResult(recipients, details)
        } else {
            info("Группа ${groupName} пуста. Рассылка пропущена.")
        }
    }
}

def windowsPath(def value, String field) {
    def path = value instanceof String ? value.trim().replace('/', '\\') : ''
    def absolute = (path ==~ /[A-Za-z]:.*/) && path.startsWith('\\', 2)
    def network = path.startsWith('\\\\') && path.tokenize('\\').size() >= 2
    def parts = path.tokenize('\\')
    if ((!absolute && !network) || (path =~ /[";*?<>|\r\n]/) || parts.contains('.') || parts.contains('..')) {
        error("В ${field} нужен абсолютный путь Windows без относительных частей.")
    }
    return path.length() > 3 && path.endsWith('\\') ? path.substring(0, path.length() - 1) : path
}

def baseAddress(def value, String field) {
    if (!(value instanceof String) || !(value ==~ /[A-Za-z0-9][A-Za-z0-9.-]*:[0-9]{1,5}\|[A-Za-z_][A-Za-z0-9_]{0,127}/)) {
        error("В ${field} нужен адрес СЕРВЕР:ПОРТ|ИмяИБ.")
    }
    def port = value.substring(value.indexOf(':') + 1, value.indexOf('|')).toInteger()
    if (port < 1 || port > 65535) {
        error("В ${field} порт должен быть от 1 до 65535.")
    }
    return value.toUpperCase()
}

def draftTargets(def entries, String field = 'drafts') {
    if (!(entries instanceof List)) {
        error("В ${field} нужен список объектов с id и address.")
    }
    def ids = []
    def names = []
    return entries.collect { draft ->
        if (!(draft instanceof Map) || !(draft.id instanceof String) || !(draft.id ==~ /[a-z][a-z0-9_-]{0,31}/)
            || ['mt', 'mt-completed', 'con', 'prn', 'aux', 'nul'].contains(draft.id)
            || (draft.id ==~ /(?:com|lpt)[0-9]/) || ids.contains(draft.id)) {
            error("В ${field} нужен уникальный id драфта из строчных латинских букв, цифр, дефиса и подчеркивания. Используйте имя без зарезервированных идентификаторов.")
        }
        def address = baseAddress(draft.address, field + '.' + draft.id)
        def name = address.substring(address.indexOf('|') + 1)
        if (name == 'NONE' || names.contains(name)) {
            error("Имя ИБ ${name} в ${field} должно быть уникальным и отличаться от none.")
        }
        ids.add(draft.id)
        names.add(name)
        [id: draft.id, address: address, name: name]
    }
}

def joinPath(String directory, String name) {
    return directory.endsWith('\\') ? directory + name : directory + '\\' + name
}

def targetResource(String target) {
    def address = baseAddress(target, 'адрес базы для очереди Jenkins')
    // Привязка к имени ИБ ставит в одну очередь обращения через короткое имя сервера и DNS-псевдоним.
    return 'mechel-ib-' + address.substring(address.indexOf('|') + 1)
}

def configuredFile(def value, String directory, String field) {
    if (value instanceof String && value ==~ /[^\\\/:*?"<>|\r\n]+/ && !value.endsWith('.') && value == value.trim()) {
        return joinPath(directory, value)
    }
    return windowsPath(value, field)
}

def loadSettings() {
    def primarySource = windowsPath(env.MECHEL_SETTINGS_FILE ?: '\\\\ukm-sapp108\\ERP_Project\\erp-automation.json', 'MECHEL_SETTINGS_FILE')
    def fallbackDirectory = windowsPath(env.MECHEL_SCRIPTS_DIR ?: 'C:\\OneScript_2\\api', 'MECHEL_SCRIPTS_DIR')
    def fallbackSource = joinPath(fallbackDirectory, 'erp-automation.json')
    def sources = primarySource.equalsIgnoreCase(fallbackSource) ? [primarySource] : [primarySource, fallbackSource]
    def sourceIndex = 0
    def settingsText
    retry(sources.size()) {
        def source = sources[sourceIndex]
        if (sourceIndex > 0) {
            echo "WARN: основной файл настроек ERP не прочитан. Пробуем резервный файл ${source}."
        }
        sourceIndex += 1
        info("Читаем настройки ERP из ${source}. Лимит 20 секунд.")
        def separator = source.lastIndexOf('\\')
        try {
            settingsText = timeout(time: 20, unit: 'SECONDS') {
                dir(source.substring(0, separator + 1)) {
                    readFile file: source.substring(separator + 1), encoding: 'UTF-8'
                }
            }
        } catch (IOException failure) {
            error("Агент ${env.NODE_NAME} не смог прочитать ${source}. Проверьте наличие файла и права чтения. ${failure.message}")
        }
        info("Настройки ERP прочитаны из ${source}.")
    }

    env.MECHEL_SETTINGS_DIR = "mechel-settings/${env.BUILD_NUMBER}"
    def config
    dir(env.MECHEL_SETTINGS_DIR) {
        writeFile file: 'erp-automation.json', text: settingsText, encoding: 'UTF-8'
        config = readJSON file: 'erp-automation.json', returnPojo: true
        env.MECHEL_SETTINGS_SNAPSHOT = pwd() + '/erp-automation.json'
        env.MECHEL_SCRIPT_LAUNCHER = pwd() + '/run.os'
    }
    if (!(config instanceof Map) || !(config.runtime instanceof Map) || !(config.nightly instanceof Map)
        || !(config.repository instanceof Map) || !(config.platformVersion instanceof String)
        || !(config.platformVersion ==~ /[0-9]+(\.[0-9]+){3}/)) {
        error('Проверьте разделы runtime, nightly, repository и platformVersion в erp-automation.json.')
    }
    def orchestratorUrl = config.orchestrator instanceof Map ? config.orchestrator.url : null
    if (!(orchestratorUrl instanceof String)
        || !(orchestratorUrl.trim() ==~ /(?i)https?:\/\/[A-Za-z0-9][A-Za-z0-9.-]*(?::[0-9]{1,5})?\/(?:(?!\.{1,2}\/)[A-Za-z0-9._~%-]+\/)*hs\/?/)) {
        error('В erp-automation.json заполните orchestrator.url. Укажите HTTP(S)-адрес публикации до /hs/ включительно, без учетных данных и параметров запроса.')
    }
    env.MECHEL_API_URL = orchestratorUrl.trim().replaceFirst(/\/?$/, '/')
    def transport = config.orchestrator.containsKey('transport') ? config.orchestrator.transport : 'http'
    if (!(transport in ['http', 'winhttp'])) {
        error('В erp-automation.json задайте orchestrator.transport как http или winhttp.')
    }
    if (transport == 'winhttp' && !env.MECHEL_API_URL.toLowerCase().startsWith('https://')) {
        error('Для orchestrator.transport=winhttp укажите HTTPS-адрес в orchestrator.url.')
    }
    env.MECHEL_API_TRANSPORT = transport
    info("Транспорт оркестратора из общих настроек: ${transport}.")
    config.drafts = draftTargets(config.drafts)
    config.nightly.target = baseAddress(config.nightly.target, 'nightly.target')
    config.nightly.restoreSource = baseAddress(config.nightly.restoreSource, 'nightly.restoreSource')
    config.nightly.mtTarget = baseAddress(config.nightly.mtTarget, 'nightly.mtTarget')
    def targets = [config.nightly.target, config.nightly.restoreSource, config.nightly.mtTarget] + config.drafts.collect { it.address }
    if (targets.toSet().size() != targets.size()) {
        error('Адреса источника восстановления, целей ночной линии и драфтов должны различаться.')
    }
    if (!(config.repository.url instanceof String) || !(config.repository.url ==~ /https?:\/\/[^\/@\s]+\/\S+/)
        || !(config.repository.credentialId instanceof String) || !config.repository.credentialId.trim()) {
        error('В repository нужны HTTP(S) URL без учетных данных и ID секрета Git в credentialId.')
    }
    if (!windowsPath(config.artifactsRoot, 'artifactsRoot').startsWith('\\\\') || config.artifactsRoot.contains('/')) {
        error('В artifactsRoot нужен сетевой путь UNC с обратными косыми чертами.')
    }
    env.MECHEL_ARTIFACTS_ROOT = windowsPath(config.artifactsRoot, 'artifactsRoot')
    def runtime = config.runtime
    def home = windowsPath(runtime.oneScriptRoot, 'runtime.oneScriptRoot')
    def scripts = windowsPath(runtime.scriptsDirectory ?: joinPath(home, 'api'), 'runtime.scriptsDirectory')
    def systemLibs = windowsPath(runtime.libraryDirectory ?: joinPath(home, 'lib'), 'runtime.libraryDirectory')
    def platformBin = joinPath(windowsPath(runtime.platformRoot, 'runtime.platformRoot'), config.platformVersion + '\\bin')
    def additionalLibs = runtime.additionalLibraryDirectory
        ? windowsPath(runtime.additionalLibraryDirectory, 'runtime.additionalLibraryDirectory') : ''
    def interpreterConfig = "lib.system = ${systemLibs}\n"
    if (additionalLibs) {
        interpreterConfig += "lib.additional = ${additionalLibs}\n"
    }
    dir(env.MECHEL_SETTINGS_DIR) {
        writeFile file: 'oscript.cfg', text: interpreterConfig, encoding: 'UTF-8'
        writeFile file: 'run.os', text: 'ЗагрузитьСценарий(ПолучитьПеременнуюСреды("MECHEL_ENTRY_SCRIPT"));\n', encoding: 'UTF-8'
    }
    env.OSCRIPT_PATH = windowsPath(runtime.executable ?: joinPath(home, 'bin\\oscript.exe'), 'runtime.executable')
    env.MECHEL_PREPARE_SCRIPT = joinPath(scripts, 'ПодготовитьФайлыОбновления.os')
    env.MECHEL_WORK_REPORT_SCRIPT = joinPath(scripts, 'ПодготовитьСообщениеОСборке.os')
    env.MECHEL_BACKUP_SCRIPT = joinPath(scripts, 'АрхивироватьДрафт.os')
    env.MECHEL_LOCK_SCRIPT = joinPath(scripts, 'БлокировкаИБ.os')
    env.MECHEL_BUILD_SCRIPT = joinPath(scripts, 'СобратьКонфигурациюИБ.os')
    env.MECHEL_ENTERPRISE_SCRIPT = joinPath(scripts, 'ЗапуститьОбработкуИБ.os')
    env.MECHEL_RESTORE_SCRIPT = joinPath(scripts, 'ВосстановитьИБ.os')
    env.MECHEL_DIAGNOSTIC_SCRIPT = joinPath(scripts, 'ПроверитьАПИ.os')
    env.MECHEL_PLUGINS_DIR = windowsPath(runtime.pluginsDirectory ?: joinPath(scripts, 'plugins'), 'runtime.pluginsDirectory')
    env.MECHEL_UPDATE_EPF = windowsPath(runtime.updateEpf ?: joinPath(systemLibs, 'vanessa-runner\\epf\\ЗакрытьПредприятие.epf'), 'runtime.updateEpf')
    env.MECHEL_1C_EXE = joinPath(platformBin, '1cv8.exe')
    env.MECHEL_IBCMD_EXE = joinPath(platformBin, 'ibcmd.exe')
    env.MECHEL_GIT_URL = config.repository.url
    env.GIT_CREDENTIALS_ID = config.repository.credentialId
    env.MECHEL_MAILING_LIST = windowsPath(config.mailingList ?: primarySource.substring(0, primarySource.lastIndexOf('\\') + 1) + 'mailing-list.json', 'mailingList')
    for (def section : ['locking', 'plugins', 'draftDispatch']) {
        if (config.containsKey(section) && !(config[section] instanceof Map)) {
            error("В ${section} нужен JSON-объект.")
        }
    }
    def locking = config.locking ?: [:]
    def sessionCode = locking.containsKey('sessionPermissionCode') ? locking.sessionPermissionCode : '789789789'
    if (!(sessionCode instanceof String) || !(sessionCode ==~ /[A-Za-z0-9]{1,32}/)) {
        error('В locking.sessionPermissionCode нужна строка из 1–32 латинских букв или цифр.')
    }
    env.MECHEL_SESSION_PERMISSION_CODE = sessionCode
    def plugins = config.plugins ?: [:]
    env.MECHEL_DEVELOP_EPF = configuredFile(plugins.developMaintenance ?: 'fm_develop.epf', env.MECHEL_PLUGINS_DIR, 'plugins.developMaintenance')
    env.MECHEL_DRAFT_EPF = configuredFile(plugins.draftMaintenance ?: 'fm_draft.epf', env.MECHEL_PLUGINS_DIR, 'plugins.draftMaintenance')
    env.MECHEL_TOOLKIT_EPF = configuredFile(plugins.toolkitSetup ?: 'НастроитьInfostartToolkit.epf', env.MECHEL_PLUGINS_DIR, 'plugins.toolkitSetup')
    env.MECHEL_TOOLKIT_CFE = configuredFile(plugins.toolkitExtension ?: 'InfostartToolkitCORP.cfe', env.MECHEL_PLUGINS_DIR, 'plugins.toolkitExtension')
    env.MECHEL_YAXUNIT_CFE = configuredFile(plugins.yaxunitExtension ?: 'YAxUnit.cfe', env.MECHEL_PLUGINS_DIR, 'plugins.yaxunitExtension')
    env.MECHEL_MAIL_GROUP = config.mailGroup ?: 'dev'
    return config
}

def removeSettingsSnapshot() {
    if (env.MECHEL_SETTINGS_DIR) {
        dir(env.MECHEL_SETTINGS_DIR) { deleteDir() }
    }
}

def archiveDraft(String action, String credentialId) {
    if (!credentialId) {
        error('Выберите Secret Text с правами на бэкап в TOKEN.')
    }
    def title = action == 'check' ? 'Проверить настройки архивирования через оркестратор' : 'Создать заявку на бэкап и дождаться готовности в оркестраторе'
    withCredentials([string(credentialsId: credentialId, variable: 'MECHEL_API_TOKEN')]) {
        oneScript(title, env.MECHEL_BACKUP_SCRIPT, action)
    }
}

// Возвращает сетевой каталог комплекта или рабочих файлов конкретной сборки.
def nightlyFilesDirectory(String id, boolean working = false) {
    if (!(id ==~ /[0-9a-f]{32}/)) {
        error('Некорректный идентификатор каталога файлов develop.')
    }
    def develop = joinPath(env.MECHEL_ARTIFACTS_ROOT, 'develop')
    return joinPath(joinPath(develop, working ? 'nightly-work' : 'nightly'), id)
}

// Удаляет только рабочий каталог этого запуска. Опубликованные комплекты хранятся отдельно.
def removeNightlyWorkFiles() {
    if (env.MECHEL_WORK_FILES_ID) {
        def directory = nightlyFilesDirectory(env.MECHEL_WORK_FILES_ID, true)
        catchError(buildResult: 'FAILURE', catchInterruptions: false, message: "Не удалось удалить рабочие файлы из ${directory}") {
            timeout(time: 2, unit: 'MINUTES') {
                if (fileExists(directory)) {
                    info("Удаляем рабочие файлы из ${directory}.")
                    dir(directory) { deleteDir() }
                }
            }
        }
    }
}

def nightlyWorkspace(String target, boolean detailed, String prefix = 'mechel-nightly') {
    env.MECHEL_RESTORE_TARGET = target
    env.MECHEL_RESTORE_MODE = 'prepare'
    env.MECHEL_FILES_DIR = ''
    env.MECHEL_CFE_DIR = ''
    env.MECHEL_DRAFT_CF_NAME = ''
    env.MECHEL_WORK_FILES_ID = ''
    env.MECHEL_ENTERPRISE_USER = 'DataExchange'
    env.MECHEL_LOG_LEVEL = detailed ? 'DEBUG' : 'INFO'
    env.MECHEL_RUN_DIR = "${prefix}/${env.BUILD_NUMBER}"
    dir(env.MECHEL_RUN_DIR) {
        env.MECHEL_CONFIG_DIR = pwd()
    }
    if (target) {
        currentBuild.description = target
    }
    info("Агент ${env.NODE_NAME}. ${target ? 'База ' + target + '.' : 'Подготовка артефактов.'}")
}

def startBundleUse(String consumer, boolean completeSelection = true) {
    withEnv(["MECHEL_BUNDLE_CONSUMER=${consumer}", 'MECHEL_BUNDLE_STATUS=active']) {
        oneScript('Зарегистрировать использование комплекта', env.MECHEL_PREPARE_SCRIPT, 'bundle-status')
    }
    env.MECHEL_BUNDLE_CONSUMER = consumer
    env.MECHEL_BUNDLE_COMPLETE_SELECTION = completeSelection.toString()
}

def fetchNightlyFiles(String consumer, boolean completeSelection = true) {
    def cached = checkpointDone('fetched') && selectedFiles().every { kind, fileName ->
        fileExists("${env.MECHEL_RUN_DIR}/${fileName}")
    }
    if (cached) {
        info("Используются локальные файлы исходной сборки из ${env.MECHEL_RUN_DIR}.")
        catchError(buildResult: 'SUCCESS', catchInterruptions: false,
                   message: 'Не удалось обновить отметку сетевого комплекта. Продолжаем с уже проверенными локальными файлами.') {
            startBundleUse(consumer, completeSelection)
        }
        return
    }
    startBundleUse(consumer, completeSelection)
    if (checkpointDone('fetched')) {
        info('Часть локальных файлов отсутствует. Скачиваем комплект заново.')
        writeFile file: "${env.MECHEL_RUN_DIR}/fetched.done", text: 'pending', encoding: 'UTF-8'
    }
    checkpoint('fetched') {
        dir(env.MECHEL_RUN_DIR) {
            oneScript('Скопировать выбранные файлы комплекта', env.MECHEL_PREPARE_SCRIPT, 'fetch')
        }
        checkSelectedFiles()
    }
}

def restoreNightly(String source, String tokenId, String passwordId, boolean online = false) {
    withEnv(["MECHEL_RESTORE_SOURCE=${source}", "MECHEL_RESTORE_MAKE_COPY=${online}",
             'MECHEL_RESTORE_MODE=restore', 'MECHEL_RESTORE_GUID=', 'MECHEL_RESTORE_OSNAME=',
             'MECHEL_RESTORE_WAIT_MINUTES=120', 'MECHEL_RESTORE_GUID_FILE=restore-guid.txt']) {
        oneScript('Проверить адреса восстановления', env.MECHEL_RESTORE_SCRIPT, 'check')
        def newRequest = !fileExists('restore-guid.txt')
        if (newRequest) {
            lock('check-free', env.MECHEL_RESTORE_TARGET, tokenId, env.MECHEL_LOG_LEVEL == 'DEBUG')
        }
        withCredentials([string(credentialsId: tokenId, variable: 'MECHEL_API_TOKEN'),
                         string(credentialsId: passwordId, variable: 'MECHEL_ENTERPRISE_PASSWORD')]) {
            if (newRequest) {
                withEnv(['MECHEL_RESTORE_USER=DataExchange']) {
                    oneScript('Создать заявку на восстановление базы', env.MECHEL_RESTORE_SCRIPT, 'create')
                }
            }
            def guid = readFile(file: 'restore-guid.txt', encoding: 'UTF-8').trim()
            info("Ожидание заявки ${guid}, до 120 мин.")
            // Пароль остается доступен для маскирования ответов API, запрос статуса передает только GUID и токен.
            withEnv(["MECHEL_RESTORE_GUID=${guid}"]) {
                oneScript('Дождаться восстановления базы', env.MECHEL_RESTORE_SCRIPT, 'wait')
            }
        }
    }
}

def planNightly(boolean needIbcmd = false) {
    def output = withEnv(["MECHEL_NEED_IBCMD=${needIbcmd}"]) {
        oneScript('Найти установленную платформу 1С', env.MECHEL_PREPARE_SCRIPT, 'plan', true)
    }
    def plan = readJSON text: output.trim(), returnPojo: true
    if (!plan.client || (needIbcmd && !plan.ibcmd) || !(plan.bundleId ==~ /[0-9a-f]{32}/)) {
        error('Скрипт подготовки не вернул платформу и идентификаторы запуска.')
    }
    env.MECHEL_1C_EXE = plan.client
    env.MECHEL_IBCMD_EXE = plan.ibcmd
    info("Платформа 1С: ${env.MECHEL_1C_EXE}.")
    return plan.bundleId
}

def checkNightlyFiles(boolean needUpdate, String epf = '') {
    if (!fileExists(env.MECHEL_ENTERPRISE_SCRIPT) || !fileExists(env.MECHEL_LOCK_SCRIPT)) {
        error('На агенте нужны ЗапуститьОбработкуИБ.os и БлокировкаИБ.os из новой автоматизации.')
    }
    if (needUpdate && !fileExists(env.MECHEL_UPDATE_EPF)) {
        error("Не найдена обработка монопольного обновления ${env.MECHEL_UPDATE_EPF}.")
    }
    if (epf && !fileExists(epf)) {
        error("Не найдена обработка первоначальной настройки ${epf}.")
    }
}

def fileSelection(boolean cf, boolean cfe) {
    return cf ? (cfe ? 'both' : 'cf') : (cfe ? 'cfe' : 'none')
}

def checkoutErp(String branch, String requestedCommit = '') {
    if (!isErpBranchNameValid(branch)) {
        error('Укажите корректное имя ветки, например develop или hotfix/2.5.27.107.')
    }
    if (requestedCommit && !(requestedCommit ==~ /(?:[0-9a-f]{40}|[0-9a-f]{64})/)) {
        error('В состоянии сборки записан некорректный коммит.')
    }
    def remoteRef = 'refs/remotes/origin/' + branch
    dir('erp-source') {
        def operation = fileExists('.git') ? 'Обновление сохранённого клона' : 'Первичное получение репозитория'
        echo "${operation}. Ветка ${branch}, каталог ${pwd()}."
        bat label: 'Включить длинные пути для клона ERP', script: '''@echo off
if not exist .git (
    git init --quiet || exit /b 1
)
git config --local core.longpaths true
'''
        def revision = checkout(
            changelog: false,
            poll: false,
            scm: [
                $class: 'GitSCM',
                branches: [[name: requestedCommit ?: remoteRef]],
                doGenerateSubmoduleConfigurations: false,
                extensions: [
                    [$class: 'CloneOption', timeout: 5400, noTags: true, honorRefspec: true],
                    [$class: 'CheckoutOption', timeout: 5400]
                ],
                userRemoteConfigs: [[
                    name: 'origin',
                    url: env.MECHEL_GIT_URL,
                    credentialsId: env.GIT_CREDENTIALS_ID,
                    refspec: '+refs/heads/' + branch + ':' + remoteRef
                ]]
            ]
        )
        if (requestedCommit && revision.GIT_COMMIT != requestedCommit) {
            error('Не удалось получить точный коммит исходной сборки.')
        }
        env.MECHEL_ERP_COMMIT = revision.GIT_COMMIT
        info("Ветка ${branch}, коммит ${env.MECHEL_ERP_COMMIT}.")
        return env.MECHEL_ERP_COMMIT
    }
}

boolean isErpBranchNameValid(String branch) {
    branch != 'HEAD' && !branch.startsWith('-') && !branch.endsWith('.') && !branch.contains('..') &&
        !branch.contains('@{') && !(branch =~ /[\x00-\x20\x7f$~^:?*\[\\]/) &&
        branch.split('/', -1).every { part ->
            part && !part.startsWith('.') && !part.endsWith('.lock')
        }
}

def openCheckpoint(String prefix, String requestedBuild, Map plan) {
    def origin = (requestedBuild ?: '').trim()
    if (origin && (!(origin ==~ /[1-9][0-9]*/) || origin == env.BUILD_NUMBER)) {
        error('В RESUME_BUILD укажите номер исходной сборки этой джобы.')
    }
    def directory = "${prefix}/${origin ?: env.BUILD_NUMBER}"
    def identity = [version: 1, job: env.JOB_NAME, node: env.NODE_NAME, workspace: pwd(), plan: plan]
    if (origin) {
        if (!fileExists("${directory}/plan.json")) {
            error("Нет состояния сборки #${origin} в ${pwd()}/${directory}. Сейчас агент ${env.NODE_NAME}. Выберите агент исходной сборки.")
        }
        def saved = readJSON(file: "${directory}/plan.json", returnPojo: true)
        if (!(saved instanceof Map) || saved.version != identity.version || saved.job != identity.job) {
            error("Состояние #${origin} не относится к этой джобе или имеет неподдерживаемый формат.")
        }
        if (saved.node != identity.node || saved.workspace != identity.workspace) {
            error("Для продолжения #${origin} выберите агент ${saved.node} и workspace ${saved.workspace}.")
        }
        if (saved.containsKey('orchestratorUrl') && saved.orchestratorUrl != env.MECHEL_API_URL) {
            error('Адрес публикации оркестратора отличается от исходной сборки. Сверьте orchestrator.url перед продолжением.')
        }
        if (saved.plan != plan) {
            def previousPlan = saved.plan instanceof Map ? saved.plan : [:]
            def fields = (previousPlan.keySet() + plan.keySet()).unique().findAll { previousPlan[it] != plan[it] }
            error("Параметры отличаются от исходной сборки #${origin}. Проверьте поля плана: ${fields.join(', ')}.")
        }
        def completed = "${directory}/complete.done"
        if (fileExists(completed) && readFile(file: completed, encoding: 'UTF-8') == 'ok') {
            error("Сборка #${origin} уже завершена. Для новой операции очистите RESUME_BUILD.")
        }
        info("Продолжение сборки #${origin}. Состояние ${directory}.")
    } else {
        dir(directory) {
            writeJSON file: 'plan.json', json: identity + [orchestratorUrl: env.MECHEL_API_URL]
        }
    }
    env.MECHEL_LOCK_BUILD_NUMBER = origin ?: env.BUILD_NUMBER
    return directory.toString()
}

def checkpointDone(String key) {
    def marker = "${env.MECHEL_RUN_DIR}/${key}.done"
    return fileExists(marker) && readFile(file: marker, encoding: 'UTF-8') == 'ok'
}

def checkpoint(String key, Closure operation) {
    if (checkpointDone(key)) {
        info("Шаг ${key} уже завершен в исходной сборке.")
        return
    }
    operation()
    writeFile file: "${env.MECHEL_RUN_DIR}/${key}.done", text: 'ok', encoding: 'UTF-8'
}

def selectedFiles() {
    return [cf: '1Cv8.cf', cfe: 'Mechel.cfe'].findAll { kind, fileName ->
        env.MECHEL_BUILD_SELECTION in [kind, 'both']
    }
}

// Возвращает путь к выбранной CF или CFE с учетом имени рабочей копии драфта.
def selectedFilePath(String kind, String fileName) {
    def name = kind == 'cf' && env.MECHEL_DRAFT_CF_NAME ? env.MECHEL_DRAFT_CF_NAME : fileName
    def directory = kind == 'cfe' && env.MECHEL_CFE_DIR ? env.MECHEL_CFE_DIR : (env.MECHEL_FILES_DIR ?: env.MECHEL_RUN_DIR)
    return "${directory}/${name}"
}

def needsSelectedBuilds() {
    return selectedFiles().any { kind, fileName ->
        !checkpointDone("built-${kind}") || !fileExists(selectedFilePath(kind, fileName))
    }
}

def checkSelectedFiles() {
    selectedFiles().each { kind, fileName ->
        def path = selectedFilePath(kind, fileName)
        if (!fileExists(path)) {
            error("Не найден файл сборки ${path}. Проверьте доступ к файлам исходной сборки.")
        }
    }
}

def buildSelectedFiles(String description) {
    selectedFiles().each { kind, fileName ->
        if (checkpointDone("built-${kind}") && !fileExists(selectedFilePath(kind, fileName))) {
            info("Потерян локальный ${fileName}. Повтор сборки из исходного коммита.")
            writeFile file: "${env.MECHEL_RUN_DIR}/built-${kind}.done", text: 'missing', encoding: 'UTF-8'
        }
        checkpoint("built-${kind}") {
            withEnv(["MECHEL_BUILD_SELECTION=${kind}"]) {
                dir('erp-source') {
                    oneScript("Собрать ${fileName} ${description}", env.MECHEL_BUILD_SCRIPT, 'build')
                }
            }
            if (!fileExists(selectedFilePath(kind, fileName))) {
                error("Сборка не создала ${selectedFilePath(kind, fileName)}.")
            }
        }
    }
    checkSelectedFiles()
}

def readNightlyManifest(String job, String requestedBuild = '', boolean useLocal = false) {
    def buildNumber = (requestedBuild ?: '').trim()
    if (buildNumber && !(buildNumber ==~ /[1-9][0-9]*/)) {
        error('Номер сборки-источника должен быть положительным целым.')
    }
    if (!useLocal) {
        copyArtifacts projectName: job, filter: 'mechel-nightly/*/nightly-build.json', flatten: true,
            selector: buildNumber ? specific(buildNumber) : upstream(fallbackToLastSuccessful: false)
    }
    def manifest = readJSON file: 'nightly-build.json', returnPojo: true
    if (!(manifest instanceof Map) || !(manifest.version in [1, 2, 3]) || !manifest.job || !(manifest.build ==~ /[1-9][0-9]*/)
        || (!(manifest.commit ==~ /(?:[0-9a-f]{40}|[0-9a-f]{64})/)
            && !(manifest.commit == '' && (manifest.selection == 'none' || manifest.sourceBuild)))
        || !(manifest.selection in ['none', 'cf', 'cfe', 'both'])
        || (manifest.version == 3 && manifest.draftSelection != (manifest.updateDraft ? 'both' : 'none'))
        || (manifest.selection == 'none' && !(manifest.version == 3 && manifest.draftSelection == 'both')
            && !(manifest.mtSelection in ['cf', 'cfe', 'both'])
            ? manifest.bundle != '' : !(manifest.bundle ==~ /[0-9a-f]{32}/))
        || !(manifest.updateDraft instanceof Boolean) || !(manifest.detailed instanceof Boolean)
        || !(manifest.draftMaintenance instanceof Boolean)) {
        error('Некорректный манифест nightly-build.json. Проверьте указанную сборку-источник.')
    }
    if (manifest.version >= 2) {
        manifest.mtTarget = baseAddress(manifest.mtTarget, 'nightly-build.json/mtTarget')
        manifest.drafts = draftTargets(manifest.drafts, 'nightly-build.json/drafts')
    }
    if (manifest.containsKey('sourceBuild') && !(manifest.sourceBuild ==~ /[1-9][0-9]*/)) {
        error('Некорректный номер исходной сборки в манифесте.')
    }
    if (!manifest.containsKey('mtSelection')) {
        manifest.mtSelection = manifest.selection
    }
    if (!(manifest.mtSelection in ['none', 'cf', 'cfe', 'both'])) {
        error('В манифесте указаны некорректные файлы для МТ.')
    }
    info("Сборка develop ${manifest.job} #${manifest.build}, коммит ${manifest.commit ?: 'без checkout'}, файлы ${manifest.selection}.")
    return manifest
}

// Создает неизменяемый сетевой комплект из готовых CF и CFE без сборки из исходников.
def publishReadyDevelop(Map settings, List participants) {
    def bundleId = oneScript('Получить номер комплекта готовых файлов develop', env.MECHEL_PREPARE_SCRIPT, 'bundle-id', true).trim()
    if (!(bundleId ==~ /[0-9a-f]{32}/) || !participants) {
        error('Для комплекта готовых файлов нужны корректный идентификатор и список баз-получателей.')
    }
    withEnv(["MECHEL_ARTIFACT_ID=${bundleId}", 'MECHEL_BUILD_SELECTION=none',
             'MECHEL_BUNDLE_DRAFT_FILES=true', "MECHEL_BUNDLE_POLICY=${participants.join(',')}"]) {
        lock(resource: 'mechel-develop-artifacts') {
            oneScript('Подготовить комплект из готовых файлов develop', env.MECHEL_PREPARE_SCRIPT, 'publish')
        }
    }
    def updateDraft = participants.any { it != 'mt' }
    return [version: 3, job: env.JOB_NAME, build: env.BUILD_NUMBER, commit: '',
        developCommit: '', mtTarget: settings.nightly.mtTarget, drafts: settings.drafts,
        bundle: bundleId, selection: 'none', mtSelection: participants.contains('mt') ? 'both' : 'none',
        draftSelection: updateDraft ? 'both' : 'none', updateDraft: updateDraft,
        draftMaintenance: false, detailed: env.MECHEL_LOG_LEVEL == 'DEBUG']
}

def legacyDraftTargets(def bundle, List configuredDrafts) {
    def policy = withEnv(["MECHEL_ARTIFACT_ID=${bundle.bundle}"]) {
        oneScript('Прочитать список получателей старого комплекта', env.MECHEL_PREPARE_SCRIPT, 'bundle-policy', true).trim()
    }
    if (!policy) {
        info('Старый комплект без списка получателей. Используются драфты из текущих настроек.')
        return configuredDrafts
    }
    def ids = policy.split(',').toList().findAll { it != 'mt' }
    def targets = configuredDrafts.findAll { ids.contains(it.id) }
    if (targets.size() != ids.size()) {
        error('В настройках отсутствуют драфты, ожидаемые старым комплектом. Проверьте id в drafts.')
    }
    return targets
}

def archiveNightlyManifest() {
    archiveArtifacts artifacts: "${env.MECHEL_RUN_DIR}/nightly-build.json", allowEmptyArchive: false
}

def applyMechel(String credentialId, boolean resume = false) {
    def operations = [
        ['load-cfe', 'Загрузить Mechel.cfe', 'load-mechel.log'],
        ['check-cfe', 'Проверить применимость Mechel', 'check-mechel.log'],
        ['apply-cfe', 'Применить расширение Mechel', 'apply-mechel.log']
    ]
    operations.each { operation ->
        def (action, title, log) = operation
        if (resume) {
            checkpoint(action) { dir(env.MECHEL_RUN_DIR) {
                enterprise(action, title, log, credentialId)
            } }
        } else {
            enterprise(action, title, log, credentialId)
        }
    }
}

def finishNightly(String tokenId = '', boolean detailed = false, String unlockAction = '', boolean sendNotification = true) {
    reportLockState()
    if (env.MECHEL_RUN_DIR && fileExists(env.MECHEL_RUN_DIR)) {
        catchError(buildResult: 'FAILURE', catchInterruptions: false, message: 'Не удалось сохранить журналы') {
            archiveArtifacts artifacts: "${env.MECHEL_RUN_DIR}/*.log,${env.MECHEL_RUN_DIR}/restore-guid.txt,${env.MECHEL_RUN_DIR}/backup-request.json,${env.MECHEL_RUN_DIR}/smoke-allure/**",
                allowEmptyArchive: true
        }
        if (env.MECHEL_KEEP_BUILD_FILES != 'true' || checkpointDone('complete')) {
            dir(env.MECHEL_RUN_DIR) {
                catchError(buildResult: 'FAILURE', catchInterruptions: false, message: 'Не удалось удалить локальные копии файлов') {
                    bat label: 'Удалить локальные файлы текущей сборки', script: '''@echo off
for %%F in (1Cv8.cf Mechel.cfe fm_release_draft.epf) do (
    if exist "%%F" del /f /q "%%F"
    if exist "%%F" exit /b 1
)
'''
                }
            }
        }
    }
    env.MECHEL_SESSION_PERMISSION_CODE = ''
    if (env.MECHEL_BUNDLE_CONSUMER) {
        def status = currentBuild.currentResult == 'SUCCESS' && env.MECHEL_BUNDLE_COMPLETE_SELECTION == 'true' ? 'success' : 'failed'
        catchError(buildResult: 'FAILURE', catchInterruptions: false, message: 'Не удалось записать результат использования комплекта') {
            withEnv(["MECHEL_BUNDLE_STATUS=${status}"]) {
                oneScript('Записать результат использования комплекта', env.MECHEL_PREPARE_SCRIPT, 'bundle-status')
            }
        }
    }
    if (sendNotification) {
        notifyResult(env.MECHEL_MAIL_GROUP ?: 'dev', currentBuild.description ?: '')
    }
    removeSettingsSnapshot()
}
