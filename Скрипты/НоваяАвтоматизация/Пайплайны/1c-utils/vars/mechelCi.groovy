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
        error('На агенте не найден OneScript. Проверьте OSCRIPT_PATH.')
    }
    if (!scriptPath || !fileExists(scriptPath)) {
        error("На агенте не найден скрипт ${scriptPath ?: '(путь не задан)'}.")
    }
    if (action && !(action ==~ /[a-z][a-z0-9-]*/)) {
        error('Недопустимое имя команды OneScript.')
    }

    return withEnv(["MECHEL_STEP_SCRIPT=${scriptPath}", "MECHEL_STEP_ACTION=${action}"]) {
        bat label: title, encoding: 'UTF-8', returnStdout: captureOutput, script: '''@echo off
chcp 65001 >nul
"%OSCRIPT_PATH%" -encoding=utf-8 "%MECHEL_STEP_SCRIPT%" %MECHEL_STEP_ACTION%
'''
    }
}

def lock(String action, String target, String credentialId, boolean detailed) {
    withEnv(["MECHEL_RESTORE_TARGET=${target}", "MECHEL_LOG_LEVEL=${detailed ? 'DEBUG' : 'INFO'}"]) {
        withCredentials([string(credentialsId: credentialId, variable: 'MECHEL_API_TOKEN')]) {
            if (action == 'lock-and-kick') {
                // Запрос мог применить блокировку до ошибки завершения сеансов.
                env.MECHEL_LOCK_TARGET = target
            }
            oneScript("Блокировка базы через оркестратор (${action})", env.MECHEL_LOCK_SCRIPT, action)
            if (action != 'lock-and-kick') {
                env.MECHEL_LOCK_TARGET = ''
            }
        }
    }
}

def enterprise(String action, String title, String logFile, String credentialId) {
    withEnv(["MECHEL_ENTERPRISE_LOG=${pwd()}/${logFile}"]) {
        def completed = false
        try {
            withCredentials([string(credentialsId: credentialId, variable: 'MECHEL_ENTERPRISE_PASSWORD')]) {
                oneScript(title, env.MECHEL_ENTERPRISE_SCRIPT, action)
            }
            completed = true
        } finally {
            if (completed) {
                oneScript('Очистка файлов запуска 1С', env.MECHEL_ENTERPRISE_SCRIPT, 'cleanup')
            } else {
                catchError(buildResult: 'FAILURE', catchInterruptions: false, message: 'Ошибка очистки файлов запуска 1С') {
                    oneScript('Очистка файлов запуска 1С', env.MECHEL_ENTERPRISE_SCRIPT, 'cleanup')
                }
            }
        }
    }
}

def notifyResult(String groupName, String details = '') {
    def status = [SUCCESS: 'Успешно', FAILURE: 'Ошибка', UNSTABLE: 'Нестабильно'][currentBuild.currentResult]
    if (!status) {
        return
    }
    def subject = "${status}. ${env.JOB_NAME} #${env.BUILD_NUMBER}"
    def body = [subject, details, env.BUILD_URL].findAll { it }.join('\n')

    catchError(buildResult: 'SUCCESS', catchInterruptions: false, message: 'Ошибка уведомления Lotus') {
        dir(".mechel-mail-${env.BUILD_NUMBER}") {
            try {
                bat label: 'Получить список рассылки', script: '''@echo off
copy /Y "\\\\ukm-sapp108\\artifacts\\origin\\mailing-list.json" "mailing-list.json" >nul
'''
                def mailingList = readJSON file: 'mailing-list.json', returnPojo: true
                if (!(mailingList instanceof Map) || !(mailingList[groupName] instanceof List)) {
                    error("В mailing-list.json ожидается массив адресов для группы ${groupName}.")
                }
                def recipients = mailingList[groupName]
                if (recipients.any { !(it instanceof String) || !it.trim() }) {
                    error("Группа ${groupName} содержит пустой адрес или значение другого типа.")
                }
                if (recipients) {
                    emailext subject: subject, body: body, mimeType: 'text/plain',
                        from: 'jenkins@mechel.com', to: recipients.collect { it.trim() }.join(',')
                    info("Уведомление Lotus отправлено группе ${groupName}.")
                } else {
                    info("Группа ${groupName} пуста. Рассылка пропущена.")
                }
            } finally {
                deleteDir()
            }
        }
    }
}

def artifactTools() {
    env.OSCRIPT_PATH = 'C:\\OneScript_2\\bin\\oscript.exe'
    env.MECHEL_PREPARE_SCRIPT = 'C:\\OneScript_2\\api\\ПодготовитьФайлыОбновления.os'
    env.MECHEL_SETTINGS_FILE = 'C:\\OneScript_2\\api\\erp-automation.json'
}

def draftBases() {
    return [
        ERP_YKUZ_RELEASE_DRAFT: [address: 'UKM-SAPP123:2541|ERP_YKUZ_RELEASE_DRAFT', consumer: 'ykuz'],
        ERP_YU_RELEASE_DRAFT: [address: 'UKM-SAPP123:7541|ERP_YU_RELEASE_DRAFT', consumer: 'yu'],
        ERP_KGOK_RELEASE_DRAFT: [address: 'UKM-SAPP123:8541|ERP_KGOK_RELEASE_DRAFT', consumer: 'kgok'],
        ERP_MOD_KNIGA_EN_2: [address: 'UKM-SAPP24:2541|ERP_MOD_KNIGA_EN_2', consumer: 'kniga']
    ]
}

def archiveDraft(String action, String credentialId) {
    if (!credentialId) {
        error('Выберите учетные данные SQL Server в SQL_BACKUP_CREDENTIALS.')
    }
    def path = 'C:\\OneScript_2\\api\\АрхивироватьДрафт.os'
    def title = action == 'check' ? 'Проверить параметры архивирования' : 'Создать и проверить резервную копию SQL Server'
    withCredentials([usernamePassword(credentialsId: credentialId, usernameVariable: 'MECHEL_SQL_BACKUP_USER',
                                      passwordVariable: 'SQLCMDPASSWORD')]) {
        oneScript(title, path, action)
    }
}

def nightlyWorkspace(String target, boolean detailed) {
    artifactTools()
    env.MECHEL_LOCK_SCRIPT = 'C:\\OneScript_2\\api\\БлокировкаИБ.os'
    env.MECHEL_BUILD_SCRIPT = 'C:\\OneScript_2\\api\\СобратьКонфигурациюИБ.os'
    env.MECHEL_ENTERPRISE_SCRIPT = 'C:\\OneScript_2\\api\\ЗапуститьОбработкуИБ.os'
    env.MECHEL_RESTORE_SCRIPT = 'C:\\OneScript_2\\api\\ВосстановитьИБ.os'
    env.MECHEL_PLUGINS_DIR = 'C:\\OneScript_2\\api\\plugins'
    env.MECHEL_UPDATE_EPF = 'C:\\OneScript_2\\lib\\vanessa-runner\\epf\\ЗакрытьПредприятие.epf'
    env.MECHEL_RESTORE_TARGET = target
    env.MECHEL_RESTORE_MODE = 'prepare'
    env.MECHEL_ENTERPRISE_USER = 'DataExchange'
    env.MECHEL_LOG_LEVEL = detailed ? 'DEBUG' : 'INFO'
    env.MECHEL_RUN_DIR = "mechel-nightly/${env.BUILD_NUMBER}"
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

def restoreNightly(String tokenId, String passwordId) {
    withEnv(['MECHEL_RESTORE_SOURCE=UKM-SAPP163:1541|ERP_YKUZ', 'MECHEL_RESTORE_MAKE_COPY=false',
             'MECHEL_RESTORE_MODE=restore', 'MECHEL_RESTORE_GUID=', 'MECHEL_RESTORE_OSNAME=',
             'MECHEL_RESTORE_WAIT_MINUTES=120', 'MECHEL_RESTORE_GUID_FILE=restore-guid.txt']) {
        oneScript('Проверить адреса восстановления', env.MECHEL_RESTORE_SCRIPT, 'check')
        withCredentials([string(credentialsId: tokenId, variable: 'MECHEL_API_TOKEN')]) {
            withEnv(['MECHEL_RESTORE_USER=DataExchange']) {
                withCredentials([string(credentialsId: passwordId, variable: 'MECHEL_ENTERPRISE_PASSWORD')]) {
                    oneScript('Создать заявку из копии ERP_YKUZ', env.MECHEL_RESTORE_SCRIPT, 'create')
                }
            }
            def guid = readFile(file: 'restore-guid.txt', encoding: 'UTF-8').trim()
            withEnv(["MECHEL_RESTORE_GUID=${guid}"]) {
                oneScript('Дождаться восстановления ночной базы', env.MECHEL_RESTORE_SCRIPT, 'wait')
            }
        }
    }
}

def planNightly(boolean needIbcmd = false) {
    def output = withEnv(["MECHEL_NEED_IBCMD=${needIbcmd}"]) {
        oneScript('Найти установленную платформу 1С', env.MECHEL_PREPARE_SCRIPT, 'plan', true)
    }
    def plan = readJSON text: output.trim(), returnPojo: true
    if (!plan.client || (needIbcmd && !plan.ibcmd)
        || !(plan.sessionCode ==~ /[0-9a-f]{32}/) || !(plan.bundleId ==~ /[0-9a-f]{32}/)) {
        error('Скрипт подготовки не вернул платформу и идентификаторы запуска.')
    }
    env.MECHEL_1C_EXE = plan.client
    env.MECHEL_IBCMD_EXE = plan.ibcmd
    env.MECHEL_SESSION_PERMISSION_CODE = plan.sessionCode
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

def readNightlyManifest(String job, String requestedBuild = '') {
    def buildNumber = (requestedBuild ?: '').trim()
    if (buildNumber && !(buildNumber ==~ /[1-9][0-9]*/)) {
        error('Номер сборки-источника должен быть положительным целым.')
    }
    copyArtifacts projectName: job, filter: 'mechel-nightly/*/nightly-build.json', flatten: true,
        selector: buildNumber ? specific(buildNumber) : upstream(fallbackToLastSuccessful: false)
    def manifest = readJSON file: 'nightly-build.json', returnPojo: true
    if (!(manifest instanceof Map) || manifest.version != 1 || !manifest.job || !(manifest.build ==~ /[1-9][0-9]*/)
        || (!(manifest.commit ==~ /(?:[0-9a-f]{40}|[0-9a-f]{64})/)
            && !(manifest.selection == 'none' && manifest.commit == ''))
        || !(manifest.selection in ['none', 'cf', 'cfe', 'both'])
        || (manifest.selection == 'none' ? manifest.bundle != '' : !(manifest.bundle ==~ /[0-9a-f]{32}/))
        || !(manifest.updateDraft instanceof Boolean) || !(manifest.detailed instanceof Boolean)
        || !(manifest.draftMaintenance instanceof Boolean)) {
        error('Некорректный манифест nightly-build.json. Проверьте указанную сборку-источник.')
    }
    info("Сборка develop ${manifest.job} #${manifest.build}, коммит ${manifest.commit ?: 'без checkout'}, файлы ${manifest.selection}.")
    return manifest
}

def archiveNightlyManifest() {
    archiveArtifacts artifacts: "${env.MECHEL_RUN_DIR}/nightly-build.json", allowEmptyArchive: false
}

def applyMechel(String credentialId) {
    enterprise('load-cfe', 'Загрузить Mechel.cfe', 'load-mechel.log', credentialId)
    enterprise('check-cfe', 'Проверить применимость Mechel', 'check-mechel.log', credentialId)
    enterprise('apply-cfe', 'Применить расширение Mechel', 'apply-mechel.log', credentialId)
}

def finishNightly(String tokenId, boolean detailed, String unlockAction) {
    if (env.MECHEL_LOCK_TARGET) {
        catchError(buildResult: 'FAILURE', catchInterruptions: false, message: 'Не удалось снять блокировку базы') {
            lock(unlockAction, env.MECHEL_LOCK_TARGET, tokenId, detailed)
        }
    }
    if (env.MECHEL_RUN_DIR && fileExists(env.MECHEL_RUN_DIR)) {
        catchError(buildResult: 'FAILURE', catchInterruptions: false, message: 'Не удалось сохранить журналы') {
            archiveArtifacts artifacts: "${env.MECHEL_RUN_DIR}/*.log,${env.MECHEL_RUN_DIR}/restore-guid.txt,${env.MECHEL_RUN_DIR}/smoke-allure/**",
                allowEmptyArchive: true
        }
        dir(env.MECHEL_RUN_DIR) {
            catchError(buildResult: 'FAILURE', catchInterruptions: false, message: 'Не удалось удалить локальные копии файлов') {
                bat label: 'Удалить локальные файлы текущей сборки', script: '''@echo off
for %%F in (1Cv8.cf Mechel.cfe fm_release_draft.epf draft-backup.sql) do (
    if exist "%%F" del /f /q "%%F"
    if exist "%%F" exit /b 1
)
'''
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
    notifyResult('dev', currentBuild.description ?: '')
}
