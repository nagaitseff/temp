@Library('1c-utils') _

def runRestoreScript(String action, String title) {
    def restoreUser = action == 'create' ? env.MECHEL_ENTERPRISE_USER : ''
    withEnv(['MECHEL_RESTORE_USER=' + restoreUser,
             'MECHEL_RESTORE_OSNAME=', 'MECHEL_ENTERPRISE_PASSWORD=']) {
        def run = {
            mechelCi.oneScript(title, env.MECHEL_RESTORE_SCRIPT, action)
        }
        if (action == 'check') {
            run()
        } else {
            def bindings = [string(credentialsId: params.TOKEN, variable: 'MECHEL_API_TOKEN')]
            // При опросе секрет нужен только для маскирования возможного текста ошибки API.
            if (action == 'create' || (action == 'wait' && params.ENTERPRISE_PASSWORD)) {
                bindings.add(string(credentialsId: params.ENTERPRISE_PASSWORD, variable: 'MECHEL_ENTERPRISE_PASSWORD'))
            }
            withCredentials(bindings) {
                run()
            }
        }
    }
}

def runBuildScript(String action, String title) {
    dir(env.MECHEL_ERP_DIR) {
        mechelCi.oneScript(title, env.MECHEL_BUILD_SCRIPT, action)
    }
}

def removeBuildFiles() {
    def runDir = env.MECHEL_RUN_DIR
    if (!runDir || !env.MECHEL_BUILD_SELECTION || !fileExists(runDir)) {
        return
    }
    dir(runDir) {
        bat label: 'Удалить файлы сборки 1С', encoding: 'UTF-8', script: '''@echo off
chcp 65001 >nul
setlocal
set "cleanupFailed=0"
for %%F in (1Cv8.cf Mechel.cfe) do (
    if exist "%%F" (
        if not exist "%%F\\" del /f /q "%%F"
        if exist "%%F" (
            echo Не удалось удалить %%F
            set "cleanupFailed=1"
        ) else (
            echo Удалён %%F
        )
    )
)
exit /b %cleanupFailed%
'''
    }
}

def runEnterpriseScript(String action, String title, String logFile = 'fm-release.log') {
    def outputDir = pwd() + '/' + env.MECHEL_RUN_DIR
    withEnv(['MECHEL_CONFIG_DIR=' + outputDir,
             'MECHEL_ENTERPRISE_LOG=' + outputDir + '/' + logFile]) {
        def run = {
            def invoke = {
                mechelCi.oneScript(title, env.MECHEL_ENTERPRISE_SCRIPT, action)
            }
            if (action == 'check' || action == 'run') {
                dir(env.MECHEL_ERP_DIR) { invoke() }
            } else {
                invoke()
            }
        }
        if (action == 'cleanup') {
            run()
        } else {
            withCredentials([string(credentialsId: params.ENTERPRISE_PASSWORD, variable: 'MECHEL_ENTERPRISE_PASSWORD')]) {
                run()
            }
        }
    }
}

def runClientStep(String action, String title, String logFile) {
    mechelCi.withClientCleanup({
        runEnterpriseScript(action, title, logFile)
    }, {
        runEnterpriseScript('cleanup', 'Удаление временных файлов запуска 1С', logFile)
    })
}

def sendBuildNotification() {
    def recipients = (params.EMAIL_TO ?: '').split(',').collect { it.trim() }.findAll { it }.unique().join(',')
    def result = currentBuild.currentResult
    if (!recipients || !(result in ['SUCCESS', 'FAILURE'])) {
        return
    }

    def status = result == 'SUCCESS' ? 'Успешно' : 'Ошибка'
    def subject = "${status}. ${env.JOB_NAME} #${env.BUILD_NUMBER}"
    def details = currentBuild.description ?: params.TARGET_INFOBASE?.trim()
    def body = [subject, details, env.BUILD_URL].findAll { it }.join('\n')

    catchError(buildResult: 'SUCCESS', catchInterruptions: false, message: 'Не удалось отправить уведомление по почте') {
        emailext subject: subject, body: body, mimeType: 'text/plain', from: 'jenkins@mechel.com', to: recipients
    }
}

def resolveToolkitFiles() {
    if (fileExists(env.MECHEL_TOOLKIT_EPF)) {
        return
    }
    if (env.MECHEL_TOOLKIT_EPF == mechelCi.joinPath(env.MECHEL_PLUGINS_DIR, 'НастроитьInfostartToolkit.epf')) {
        def repositoryDir = ['plugins', 'НоваяАвтоматизация/plugins'].find {
            fileExists(it + '/НастроитьInfostartToolkit.epf')
        }
        if (repositoryDir) {
            env.MECHEL_TOOLKIT_EPF = "${pwd()}/${repositoryDir}/НастроитьInfostartToolkit.epf"
            if (env.MECHEL_TOOLKIT_CFE == mechelCi.joinPath(env.MECHEL_PLUGINS_DIR, 'InfostartToolkitCORP.cfe') && !fileExists(env.MECHEL_TOOLKIT_CFE)) {
                env.MECHEL_TOOLKIT_CFE = "${pwd()}/${repositoryDir}/InfostartToolkitCORP.cfe"
            }
            return
        }
    }
    error("Не найдена обработка ${env.MECHEL_TOOLKIT_EPF}. Проверьте plugins.toolkitSetup в общих настройках.")
}

String normalizeInfobaseAddress(String input, String parameter) {
    def address = input?.trim() ?: ''
    if (address ==~ /(?is)^(Srvr|Ref)\s*=.*$/) {
        def parsed = address.replaceFirst(
            /(?i)^Srvr\s*=\s*"([^"\r\n|]+)"\s*;\s*Ref\s*=\s*"([^"\r\n|]+)"\s*;?$/, '$1|$2')
        if (parsed == address) {
            error('Проверьте ' + parameter + '. Формат строки 1С: Srvr="СЕРВЕР:ПОРТ";Ref="ИмяИБ".')
        }
        address = parsed
    }
    if (address.contains('|')) {
        def parts = address.split(/\|/, -1).collect { it.trim() }
        if (parts.size() != 2 || !parts[0] || !parts[1]) {
            error('Проверьте ' + parameter + '. Укажите полный адрес в формате СЕРВЕР:ПОРТ|ИмяИБ.')
        }
        return parts.join('|')
    }
    return address
}

// Адрес появится после проверки параметров. Jenkins использует эту карту при входе в этап.
def targetLockOptions = [variable: 'MECHEL_TARGET_LOCK']

pipeline {
    agent { label "${params.LABEL}" }

    options {
        skipDefaultCheckout()
        disableConcurrentBuilds()
        disableRestartFromStage()
    }

    parameters {
        string(name: 'BRANCH_NAME', defaultValue: 'develop',
               description: 'Ветка ERP для сборки CF/CFE или получения fm_release.epf при CREATE_USERS. Укажите, например, develop или hotfix/2.5.27.107. Пустое поле означает develop.')
        booleanParam(name: 'RESTORE_COPY', defaultValue: false,
                     description: 'Включите, чтобы перед подготовкой заменить содержимое TARGET_INFOBASE копией выбранного источника. Для работы с уже существующей базой оставьте флажок снятым.')
        choice(name: 'SOURCE_INFOBASE_PRESET', choices: [
            'Ввести вручную',
            'UKM-SAPP124:6541|ERP_UNION_NIGHTLY',
            'UKM-SAPP150:1541|ERP_KGOK',
            'UKM-SAPP148:1541|ERP_YU',
            'UKM-SAPP163:1541|ERP_YKUZ'
        ], description: 'Источник для RESTORE_COPY. Выберите базу из списка или оставьте «Ввести вручную» и заполните SOURCE_INFOBASE. Выбор базы из списка имеет приоритет.')
        string(name: 'SOURCE_INFOBASE', defaultValue: '',
               description: 'Ручной ввод для RESTORE_COPY. Примеры: UKM-SAPP124:6541|ERP_UNION_NIGHTLY или Srvr="UKM-SAPP124:6541";Ref="ERP_UNION_NIGHTLY". Однозначное имя ERP_KGOK тоже допустимо.')
        booleanParam(name: 'DIFF_COPY', defaultValue: false,
                     description: 'При включённом RESTORE_COPY запросить свежую копию выбранного источника. С продуктивной базы оркестратор снимет временную дифференциальную копию, с других источников полную. При снятом DIFF_COPY используется уже доступная копия.')
        string(name: 'TARGET_INFOBASE', defaultValue: '',
               description: 'Полный адрес вашей тестовой базы в формате СЕРВЕР:ПОРТ|ИмяИБ или Srvr="СЕРВЕР:ПОРТ";Ref="ИмяИБ". При подготовке Jenkins временно блокирует вход. RESTORE_COPY заменяет содержимое базы копией источника.')
        booleanParam(name: 'CONFIRM_TARGET', defaultValue: false,
                     description: 'Обязательно при RESTORE_COPY. Сверьте выбранный источник с TARGET_INFOBASE и отметьте флажок, чтобы подтвердить замену содержимого тестовой базы.')
        booleanParam(name: 'CREATE_USERS', defaultValue: true,
                     description: 'Запустить fm_release.epf для создания пользователей Разработчик и Аналитик. Снимите, если нужные пользователи уже есть в базе или в восстанавливаемой копии.')
        booleanParam(name: 'INSTALL_CF', defaultValue: true,
                     description: 'Собрать 1Cv8.cf из выбранной ветки и обновить основную конфигурацию TARGET_INFOBASE. Снимите, если нужна только установка расширения Mechel.')
        booleanParam(name: 'INSTALL_MECHEL', defaultValue: true,
                     description: 'Собрать Mechel.cfe из выбранной ветки, загрузить расширение и применить его после проверки. Снимите, если нужно установить только 1Cv8.cf.')
        booleanParam(name: 'INSTALL_EXTRA_EXTENSION', defaultValue: false,
                     description: 'Установить или обновить одно дополнительное расширение из сетевого каталога.')
        string(name: 'EXTRA_EXTENSION_NAME', defaultValue: '', description: 'Имя дополнительного расширения внутри 1С.')
        string(name: 'EXTRA_EXTENSION_PATH', defaultValue: '', description: 'Полный сетевой путь до файла дополнительного расширения .cfe.')
        booleanParam(name: 'SKIP_EXTRA_EXTENSION_APPLICABILITY', defaultValue: false,
                     description: 'Пропустить явную проверку применимости только для дополнительного расширения.')
        booleanParam(name: 'SETUP_TOOLKIT', defaultValue: true,
                     description: 'Установить Infostart Toolkit при его отсутствии и назначить роль «Полные права» Toolkit пользователям DataExchange, Разработчик и Аналитик. Уже установленная версия используется повторно.')
        booleanParam(name: 'RUN_MONOPOLY_UPDATE', defaultValue: true,
                     description: 'Запустить штатное монопольное обновление данных ERP после выбранных установок.')
        string(name: 'ENTERPRISE_USER', defaultValue: 'DataExchange',
               description: 'Имя пользователя внутри TARGET_INFOBASE с правами на выбранные операции. Например, DataExchange. При RESTORE_COPY оркестратор установит пароль этому пользователю.')
        credentials(
            name: 'ENTERPRISE_PASSWORD',
            credentialType: 'org.jenkinsci.plugins.plaincredentials.impl.StringCredentialsImpl',
            defaultValue: 'erp-dataexchange-password',
            required: false,
            description: 'Выберите Secret text для ENTERPRISE_USER. Для существующей базы нужен действующий пароль. При RESTORE_COPY укажите новый пароль длиной от 6 символов, только A–Z, a–z и 0–9, хотя бы по одному из каждой группы. В wait поле можно оставить пустым.'
        )
        booleanParam(name: 'VERBOSE_LOG', defaultValue: false,
                     description: 'Включите для диагностики сборки и запуска 1С, чтобы видеть подробные сообщения Mechel уровня DEBUG. Для обычного прогона достаточно INFO.')
        string(name: 'EMAIL_TO', defaultValue: '',
               description: 'Электронный адрес для оповещений об успехе или ошибке. Укажите один или несколько адресов через запятую, например dev@example.org, qa@example.org. Пустое поле отключает рассылку.')
        credentials(
            name: 'TOKEN',
            credentialType: 'org.jenkinsci.plugins.plaincredentials.impl.StringCredentialsImpl',
            defaultValue: 'erp-restore-api-token',
            required: true,
            description: 'Jenkins Secret Text с токеном оркестратора, например erp-restore-api-token. Для prepare нужны права на блокировку и завершение сеансов тестовой базы, при восстановлении также на загрузку копии.'
        )
        string(name: 'LABEL', defaultValue: 'erp_nightly',
               description: 'Метка Windows-агента Jenkins с установленными OneScript и 1С. Например, erp_nightly. С той же меткой и на том же агенте переиспользуется существующий клон ERP.')
        choice(name: 'RESTORE_MODE', choices: ['prepare', 'wait'],
               description: 'prepare выполняет выбранные действия. wait проверяет результат заявки по RESTORE_GUID. После успешного wait продолжите отдельным prepare с тем же приёмником, выключенным RESTORE_COPY и пустым RESTORE_GUID.')
        string(name: 'RESTORE_GUID', defaultValue: '',
               description: 'Только для wait. Скопируйте GUID из журнала предыдущего запуска или файла restore-guid.txt. Пример формата 11111111-2222-4333-8444-555555555555. Для prepare оставьте пустым.')
        string(name: 'RESUME_BUILD', defaultValue: '',
               description: 'Номер исходной незавершенной сборки этой джобы. Повторите ее параметры на том же агенте. Для новой подготовки оставьте пустым.')
        string(name: 'WAIT_TIMEOUT_MINUTES', defaultValue: '120',
               description: 'Сколько минут Jenkins ждёт результата при RESTORE_COPY или в режиме wait. Укажите целое положительное число, например 120.')
    }

    environment {
        MECHEL_EPF_FILE = 'tools/OS/fm_release.epf'
        MECHEL_ERP_DIR = 'erp-source'
    }

    stages {
        stage('1/15 Проверка параметров') {
            steps {
                echo '''Этапы сборки
1/15 Проверка параметров
2/15 Проверка результата восстановления
3/15 Создание заявки на восстановление базы
4/15 Восстановление базы
5/15 Блокировка базы-приемника и завершение сеансов
6/15 Обновление репозитория
7/15 Сборка выбранных файлов 1С
8/15 Создание пользователей Аналитик и Разработчик
9/15 Установка основной конфигурации
10/15 Установка расширения Mechel
11/15 Установка Infostart Toolkit
12/15 Установка дополнительного расширения
13/15 Монопольное обновление ERP
14/15 Права Infostart Toolkit
15/15 Снятие блокировки базы-приемника'''
                script {
                    mechelCi.loadSettings()
                    // Для настроек, сохранённых прежним Jenkinsfile.
                    def mode = params.RESTORE_MODE == 'restore' ? 'prepare' : (params.RESTORE_MODE ?: 'prepare')
                    def restoreCopy = mode == 'prepare' && params.RESTORE_COPY
                    def guid = params.RESTORE_GUID?.trim() ?: ''
                    def waitMinutes = params.WAIT_TIMEOUT_MINUTES?.trim()
                    env.MECHEL_RESTORE_MODE = restoreCopy ? 'restore' : mode
                    env.MECHEL_LOG_LEVEL = params.VERBOSE_LOG ? 'DEBUG' : 'INFO'
                    if (!params.TOKEN) {
                        error('Выберите Secret Text в параметре TOKEN.')
                    }
                    if ((mode == 'wait' || restoreCopy) &&
                        (!waitMinutes || !(waitMinutes ==~ /[1-9][0-9]*/) || !waitMinutes.isInteger())) {
                        error('WAIT_TIMEOUT_MINUTES должен быть положительным целым числом.')
                    }
                    if (!fileExists(env.OSCRIPT_PATH)) {
                        error("OneScript не найден по пути ${env.OSCRIPT_PATH}.")
                    }
                    if ((mode == 'wait' || restoreCopy) && !fileExists(env.MECHEL_RESTORE_SCRIPT)) {
                        error('Проверьте наличие ВосстановитьИБ.os на агенте.')
                    }

                    env.MECHEL_RESTORE_WAIT_MINUTES = waitMinutes ?: ''
                    env.MECHEL_RESTORE_GUID = guid
                    if (mode == 'wait') {
                        if (params.RESUME_BUILD?.trim()) {
                            error('Для опроса заявки заполните RESTORE_GUID и оставьте RESUME_BUILD пустым. Для продолжения сборки выберите prepare.')
                        }
                        if (!(guid ==~ /(?i)[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}/)) {
                            error('В режиме wait укажите GUID существующей заявки в RESTORE_GUID.')
                        }
                        currentBuild.description = "Опрос заявки ${guid}"
                        mechelCi.info("Режим wait. Проверяем заявку ${guid}, ожидание до ${waitMinutes} мин.")
                        return
                    }
                    if (mode != 'prepare' || guid) {
                        error('Для подготовки базы выберите prepare и оставьте RESTORE_GUID пустым.')
                    }

                    def installCF = params.INSTALL_CF != false
                    def installMechel = params.INSTALL_MECHEL != false
                    def setupToolkit = params.SETUP_TOOLKIT != false
                    def installExtra = params.INSTALL_EXTRA_EXTENSION == true
                    def update = params.RUN_MONOPOLY_UPDATE != false
                    def build = installCF || installMechel
                    def createUsers = params.CREATE_USERS != false
                    if (!restoreCopy && !build && !createUsers && !setupToolkit && !installExtra && !update) {
                        error('Выберите хотя бы одно действие для базы. Для проверки доступа запустите отдельную джобу проверки API.')
                    }
                    def target = mechelCi.baseAddress(normalizeInfobaseAddress(params.TARGET_INFOBASE, 'TARGET_INFOBASE'), 'TARGET_INFOBASE')
                    def branch = params.BRANCH_NAME?.trim() ?: 'develop'
                    def enterpriseUser = params.ENTERPRISE_USER?.trim()
                    if (restoreCopy && !params.CONFIRM_TARGET) {
                        error('При RESTORE_COPY сверьте выбранный источник и TARGET_INFOBASE и отметьте CONFIRM_TARGET.')
                    }
                    if ((build || params.CREATE_USERS != false) && !mechelCi.isErpBranchNameValid(branch)) {
                        error('Укажите корректное имя ветки в BRANCH_NAME, например hotfix/2.5.27.107.')
                    }
                    if (!enterpriseUser || !params.ENTERPRISE_PASSWORD) {
                        error('Укажите ENTERPRISE_USER и выберите Secret Text в ENTERPRISE_PASSWORD.')
                    }
                    if (!fileExists(env.MECHEL_ENTERPRISE_SCRIPT) || !fileExists(env.MECHEL_LOCK_SCRIPT)) {
                        error("На агенте нужны ${env.MECHEL_ENTERPRISE_SCRIPT} и ${env.MECHEL_LOCK_SCRIPT}.")
                    }
                    if (build && (!fileExists(env.MECHEL_BUILD_SCRIPT) || !fileExists(env.MECHEL_IBCMD_EXE))) {
                        error("Для сборки нужны ${env.MECHEL_BUILD_SCRIPT} и ${env.MECHEL_IBCMD_EXE}.")
                    }
                    if (update && !fileExists(env.MECHEL_UPDATE_EPF)) {
                        error('Для монопольного обновления нужна обработка vanessa-runner ЗакрытьПредприятие.epf на агенте.')
                    }
                    if (setupToolkit || installExtra) {
                        resolveToolkitFiles()
                    }
                    if (installExtra) {
                        env.MECHEL_EXTENSION_NAME = params.EXTRA_EXTENSION_NAME?.trim() ?: ''
                        env.MECHEL_EXTENSION_FILE = params.EXTRA_EXTENSION_PATH?.trim() ?: ''
                        if ((installMechel && env.MECHEL_EXTENSION_NAME.equalsIgnoreCase('Mechel')) ||
                            (setupToolkit && env.MECHEL_EXTENSION_NAME.equalsIgnoreCase('InfostartToolkitCORP'))) {
                            error('Одно расширение должно быть выбрано только в одном параметре установки.')
                        }
                        env.MECHEL_SKIP_EXTRA_EXTENSION_APPLICABILITY = (params.SKIP_EXTRA_EXTENSION_APPLICABILITY == true).toString()
                        mechelCi.oneScript('Проверить сетевой файл расширения', env.MECHEL_ENTERPRISE_SCRIPT, 'check-extension-file')
                    }

                    env.MECHEL_RESTORE_TARGET = target
                    targetLockOptions.resource = mechelCi.targetResource(target)
                    env.MECHEL_ENTERPRISE_USER = enterpriseUser
                    env.MECHEL_ERP_BRANCH = branch
                    env.MECHEL_BUILD_SELECTION = build ? mechelCi.fileSelection(installCF, installMechel) : ''
                    currentBuild.description = "Подготовка ${target}"
                    def actions = [restoreCopy ? 'восстановление копии' : '', createUsers ? 'создание пользователей' : '',
                        installCF ? 'сборка и установка CF' : '', installMechel ? 'сборка и установка Mechel' : '',
                        setupToolkit ? 'настройка Toolkit' : '', installExtra ? 'установка дополнительного расширения' : '',
                        update ? 'монопольное обновление' : ''].findAll { it }
                    mechelCi.info("Приемник ${target}. Запланировано: ${actions.join(', ')}.")
                    if (restoreCopy) {
                        def preset = params.SOURCE_INFOBASE_PRESET?.trim()
                        def usePreset = preset && preset != 'Ввести вручную'
                        def sourceParameter = usePreset ? 'SOURCE_INFOBASE_PRESET' : 'SOURCE_INFOBASE'
                        def source = normalizeInfobaseAddress(usePreset ? preset : params.SOURCE_INFOBASE, sourceParameter)
                        if (!source) {
                            error('Выберите источник в SOURCE_INFOBASE_PRESET или заполните SOURCE_INFOBASE.')
                        }
                        if (source.equalsIgnoreCase(target)) {
                            error('Источник и приёмник совпадают. Укажите разные базы.')
                        }
                        env.MECHEL_RESTORE_SOURCE = source
                        def freshCopy = params.DIFF_COPY == true
                        env.MECHEL_RESTORE_MAKE_COPY = freshCopy ? '1' : '0'
                        currentBuild.description = "${source} → ${target}"
                        runRestoreScript('check', 'Проверка источника и защиты базы-приёмника')
                        echo(freshCopy ? 'Для восстановления будет запрошена свежая копия источника.' :
                                         'Для восстановления используется доступная копия источника.')
                    } else {
                        echo "Подготовка существующей базы ${target} без восстановления."
                    }
                    def plan = [
                        target: target, source: env.MECHEL_RESTORE_SOURCE ?: '',
                        makeCopy: restoreCopy && params.DIFF_COPY == true, branch: branch, user: enterpriseUser,
                        files: env.MECHEL_BUILD_SELECTION, createUsers: params.CREATE_USERS != false,
                        toolkit: setupToolkit, update: update, platform: env.MECHEL_1C_EXE, repository: env.MECHEL_GIT_URL,
                        extension: installExtra ? [name: env.MECHEL_EXTENSION_NAME, file: env.MECHEL_EXTENSION_FILE,
                            skipCheck: params.SKIP_EXTRA_EXTENSION_APPLICABILITY == true] : [:]
                    ]
                    def runDir = mechelCi.openCheckpoint('mechel-restore', params.RESUME_BUILD, plan)
                    env.MECHEL_RUN_DIR = runDir
                    dir(runDir) { env.MECHEL_CONFIG_DIR = pwd() }
                    env.MECHEL_RESTORE_GUID_FILE = "${pwd()}/${runDir}/restore-guid.txt"
                    runEnterpriseScript('check-login', 'Проверить адрес базы, клиент 1С и параметры входа')
                }
            }
        }

        stage('2/15 Проверка результата восстановления') {
            when { expression { env.MECHEL_RESTORE_MODE == 'wait' } }
            steps {
                script {
                    runRestoreScript('wait', 'Опросить статус восстановления')
                    env.MECHEL_RESTORE_COMPLETE = '1'
                }
            }
        }

        stage('Работа с базой-приемником') {
            when {
                beforeOptions true
                expression { env.MECHEL_RESTORE_MODE != 'wait' }
            }
            options {
                lock(targetLockOptions)
            }
            stages {
                stage('3/15 Создание заявки на восстановление базы') {
                    when { expression { env.MECHEL_RESTORE_MODE == 'restore' } }
                    steps {
                        script {
                            if (!fileExists(env.MECHEL_RESTORE_GUID_FILE)) {
                                mechelCi.lock('check-free', env.MECHEL_RESTORE_TARGET, params.TOKEN, params.VERBOSE_LOG == true)
                                runRestoreScript('create', 'Отправить заявку в оркестратор')
                            } else {
                                mechelCi.info('Заявка уже создана исходной сборкой.')
                            }
                            env.MECHEL_RESTORE_GUID = readFile(file: env.MECHEL_RESTORE_GUID_FILE, encoding: 'UTF-8').trim()
                            if (!(env.MECHEL_RESTORE_GUID ==~ /(?i)[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}/)) {
                                error('В исходной сборке сохранен некорректный GUID. Проверьте заявку в оркестраторе.')
                            }
                            currentBuild.description += " | ${env.MECHEL_RESTORE_GUID}"
                        }
                    }
                }

                stage('4/15 Восстановление базы') {
                    when { expression { env.MECHEL_RESTORE_MODE == 'restore' } }
                    steps {
                        script {
                            mechelCi.checkpoint('restore') {
                                runRestoreScript('wait', 'Опросить статус восстановления')
                            }
                            env.MECHEL_RESTORE_COMPLETE = '1'
                        }
                    }
                }

                stage('5/15 Блокировка базы-приемника и завершение сеансов') {
                    when { expression { !mechelCi.checkpointDone('ready-to-unlock') } }
                    steps {
                        script {
                            withEnv(["MECHEL_REQUIRE_OWN_LOCK=${mechelCi.checkpointDone('locked')}"]) {
                                mechelCi.lock('lock-and-kick', env.MECHEL_RESTORE_TARGET, params.TOKEN, params.VERBOSE_LOG == true)
                            }
                            mechelCi.checkpoint('locked') {}
                        }
                    }
                }

                stage('6/15 Обновление репозитория') {
                    when { expression { env.MECHEL_BUILD_SELECTION || params.CREATE_USERS != false } }
                    steps {
                        script {
                            def commitFile = "${env.MECHEL_RUN_DIR}/erp-commit.txt"
                            def commit = fileExists(commitFile) ? readFile(file: commitFile, encoding: 'UTF-8').trim() : ''
                            def missingFiles = mechelCi.needsSelectedBuilds()
                            if (missingFiles || (params.CREATE_USERS != false && !mechelCi.checkpointDone('users'))) {
                                def checkedOut = mechelCi.checkoutErp(env.MECHEL_ERP_BRANCH, commit)
                                if (!commit) {
                                    writeFile file: commitFile, text: checkedOut, encoding: 'UTF-8'
                                }
                                if (params.CREATE_USERS != false && !mechelCi.checkpointDone('users')) {
                                    runEnterpriseScript('check', 'Проверить fm_release.epf из выбранной ветки')
                                }
                            }
                        }
                    }
                }

                stage('7/15 Сборка выбранных файлов 1С') {
                    when { expression { env.MECHEL_BUILD_SELECTION } }
                    steps {
                        script {
                            try {
                                mechelCi.buildSelectedFiles('из XML')
                            } catch (Throwable failure) {
                                runBuildScript('cleanup', 'Удалить временные файловые базы сборки')
                                throw failure
                            }
                        }
                    }
                }

                stage('Подготовка базы-приёмника') {
                    options {
                        timeout(time: 165, unit: 'MINUTES')
                    }
                    stages {
                        stage('8/15 Создание пользователей Аналитик и Разработчик') {
                            when { expression { params.CREATE_USERS != false } }
                            steps {
                                script {
                                    try {
                                        timeout(time: 30, unit: 'MINUTES') {
                                            mechelCi.checkpoint('users') { runClientStep('run', 'Выполнить fm_release.epf в 1С:Предприятии', 'fm-release.log') }
                                        }
                                    } catch (Throwable failure) {
                                        echo 'Проверьте лог выполнения обработки fm-release.log.'
                                        throw failure
                                    }
                                }
                            }
                        }

                        stage('9/15 Установка основной конфигурации') {
                            when { expression { env.MECHEL_BUILD_SELECTION in ['cf', 'both'] } }
                            steps {
                                script {
                                    mechelCi.checkpoint('apply-cf') { runClientStep('apply-cf', 'Загрузить 1Cv8.cf и монопольно обновить конфигурацию базы', 'apply-cf.log') }
                                }
                            }
                        }

                        stage('10/15 Установка расширения Mechel') {
                            when { expression { env.MECHEL_BUILD_SELECTION in ['cfe', 'both'] } }
                            steps {
                                script {
                                    mechelCi.checkpoint('load-cfe') { runClientStep('load-cfe', 'Загрузить Mechel.cfe', 'load-mechel.log') }
                                    mechelCi.checkpoint('check-cfe') { runClientStep('check-cfe', 'Проверить применимость Mechel', 'check-mechel.log') }
                                    mechelCi.checkpoint('apply-cfe') { runClientStep('apply-cfe', 'Применить расширение Mechel', 'apply-mechel.log') }
                                }
                            }
                        }

                        stage('11/15 Установка Infostart Toolkit') {
                            when { expression { params.SETUP_TOOLKIT != false } }
                            steps {
                                script {
                                    mechelCi.checkpoint('toolkit') { runClientStep('install-toolkit', 'Проверить наличие и при необходимости установить Toolkit', 'install-toolkit.log') }
                                }
                            }
                        }

                        stage('12/15 Установка дополнительного расширения') {
                            when { expression { params.INSTALL_EXTRA_EXTENSION == true } }
                            steps {
                                script {
                                    mechelCi.checkpoint('extension') {
                                        runClientStep('install-extension', 'Установить дополнительное расширение', 'install-extension.log')
                                    }
                                }
                            }
                        }

                        stage('13/15 Монопольное обновление ERP') {
                            when { expression { params.RUN_MONOPOLY_UPDATE != false } }
                            steps {
                                script {
                                    mechelCi.checkpoint('update') { runClientStep('update', 'Запустить обработчики обновления данных ERP', 'update-erp.log') }
                                }
                            }
                        }

                        stage('14/15 Права Infostart Toolkit') {
                            when { expression { params.SETUP_TOOLKIT != false } }
                            steps {
                                script {
                                    mechelCi.checkpoint('toolkit-roles') { runClientStep('toolkit-roles', 'Назначить полную роль Toolkit указанным пользователям', 'toolkit-roles.log') }
                                }
                            }
                        }
                    }
                }

                stage('15/15 Снятие блокировки базы-приемника') {
                    steps {
                        script {
                            mechelCi.checkpoint('ready-to-unlock') {}
                            mechelCi.lock('unlock-with-jobs', env.MECHEL_RESTORE_TARGET, params.TOKEN, params.VERBOSE_LOG == true)
                            mechelCi.checkpoint('complete') {}
                        }
                    }
                }
            }
        }
    }
    post {
        always {
            script {
                if (env.MECHEL_RUN_DIR) {
                    archiveArtifacts artifacts: "${env.MECHEL_RUN_DIR}/restore-guid.txt,${env.MECHEL_RUN_DIR}/*.log",
                                     allowEmptyArchive: true
                }
            }
        }
        unsuccessful {
            script {
                if (env.MECHEL_RESTORE_GUID && env.MECHEL_RESTORE_COMPLETE != '1') {
                    echo "Проверить заявку можно в режиме wait с RESTORE_GUID=${env.MECHEL_RESTORE_GUID}."
                }
            }
        }
        cleanup {
            script {
                catchError(buildResult: 'FAILURE', catchInterruptions: false) {
                    if (env.MECHEL_RUN_DIR && mechelCi.checkpointDone('complete')) {
                        removeBuildFiles()
                    } else if (env.MECHEL_RUN_DIR) {
                        echo "Для продолжения укажите RESUME_BUILD=${env.MECHEL_LOCK_BUILD_NUMBER} на том же агенте."
                    }
                    mechelCi.reportLockState()
                }
                sendBuildNotification()
                mechelCi.removeSettingsSnapshot()
            }
        }
    }
}
