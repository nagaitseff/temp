@Library('1c-utils') _

import org.jenkinsci.plugins.workflow.steps.FlowInterruptedException

def settings

def publishWorkReport(Map settings) {
    def report = settings.nightly.containsKey('workReport') ? settings.nightly.workReport : [:]
    if (!(report instanceof Map) || (report.containsKey('enabled') && !(report.enabled instanceof Boolean))) {
        error('В nightly.workReport нужен объект с флажком enabled (true или false).')
    }
    def enabled = report.enabled != false
    def reuse = env.MECHEL_REUSE_SOURCE == 'true'
    def publish = reuse ? params.REPUBLISH_WORK_REPORT : (enabled && env.MECHEL_ERP_COMMIT)
    def snapshot = env.MECHEL_RUN_DIR + '/work-report'
    def range
    def hasPreviousReport = false
    dir(snapshot) {
        deleteDir()
        copyArtifacts projectName: env.JOB_NAME, selector: specific('lastSuccessfulBuild'),
            filter: 'mechel-nightly/*/work-report/work-report-*.json', flatten: true, optional: true
        if (fileExists('work-report-published.json')) {
            def published = readJSON file: 'work-report-published.json', returnPojo: true
            range = [baseline: published.commit, since: '']
        } else if (fileExists('work-report-range.json')) {
            range = readJSON file: 'work-report-range.json', returnPojo: true
            if (!(range instanceof Map) || !(range.baseline instanceof String) || !(range.since instanceof String)) {
                error('Не удалось прочитать сохраненный диапазон списка работ.')
            }
            mechelCi.info('Включаем изменения, пропущенные при прошлой публикации.')
        }
        hasPreviousReport = fileExists('work-report-published.json') || fileExists('work-report-range.json')
    }
    if ((!publish || reuse) && hasPreviousReport) {
        archiveArtifacts artifacts: "${snapshot}/work-report-*.json"
    }
    if (!publish) {
        mechelCi.info(reuse ? 'Повтор публикации списка работ не выбран.' :
            !enabled ? 'Публикация списка работ отключена в настройках.' : 'В этой сборке нет коммита ERP для списка работ.')
        return
    }
    def advanceReport = true
    if (reuse) {
        if (!env.MECHEL_SOURCE_COMMIT) {
            error("Сборка #${env.MECHEL_SOURCE_BUILD} не содержит коммит ERP для списка работ.")
        }
        def sourceRange
        dir("${env.MECHEL_RUN_DIR}/source-work-report") {
            deleteDir()
            copyArtifacts projectName: env.JOB_NAME, selector: specific(env.MECHEL_REPORT_SOURCE_BUILD),
                filter: 'mechel-nightly/*/work-report/work-report-range.json', flatten: true, optional: true
            if (!fileExists('work-report-range.json')) {
                error("В сборке #${env.MECHEL_REPORT_SOURCE_BUILD} отсутствует сохраненный диапазон списка работ.")
            }
            sourceRange = readJSON file: 'work-report-range.json', returnPojo: true
            if (!(sourceRange instanceof Map) || !(sourceRange.baseline instanceof String) || !(sourceRange.since instanceof String)) {
                error('Некорректный диапазон списка работ исходной сборки.')
            }
        }
        // Старую публикацию можно повторить, сохранив границу более свежей автоматической рассылки.
        advanceReport = !range || (range.baseline == sourceRange.baseline &&
            (range.baseline != '' || range.since == sourceRange.since))
        range = sourceRange
        def commitAvailable = false
        if (fileExists('erp-source/.git')) {
            dir('erp-source') {
                withEnv(["MECHEL_REPORT_COMMIT=${env.MECHEL_SOURCE_COMMIT}"]) {
                    commitAvailable = bat(label: 'Проверить коммит в сохраненном клоне ERP', returnStatus: true,
                        script: '@git cat-file -e "%MECHEL_REPORT_COMMIT%" 2>nul') == 0
                }
            }
        }
        if (!commitAvailable) {
            mechelCi.checkoutErp('develop', env.MECHEL_SOURCE_COMMIT)
        }
        mechelCi.info("Повтор списка работ сборки #${env.MECHEL_REPORT_SOURCE_BUILD}, коммит ${env.MECHEL_ERP_COMMIT}.")
    }
    if (!range) {
        def period = params.CHECK_TIME.trim().replaceAll(/^"|"$/, '').split(' ')
        def secondsPerUnit = [hour: 3600, day: 86400, week: 604800][period[1].replaceFirst(/s$/, '')]
        def since = currentBuild.startTimeInMillis.intdiv(1000L) - period[0].toInteger() * secondsPerUnit.longValue()
        range = [baseline: env.MECHEL_REPORT_BASELINE ?: '', since: since.toString()]
    }
    if (advanceReport) {
        writeJSON file: "${snapshot}/work-report-range.json", json: range
        archiveArtifacts artifacts: "${snapshot}/work-report-range.json"
    }
    def destination = mechelCi.windowsPath(report.file ?: mechelCi.joinPath(settings.artifactsRoot, 'develop\\commits.json'), 'nightly.workReport.file')
    if (!destination.startsWith('\\\\') || destination.tokenize('\\').size() < 3) {
        error('В nightly.workReport.file укажите полный UNC-путь к файлу списка работ.')
    }
    dir('erp-source') {
        withEnv(["MECHEL_REPORT_FILE=${destination}", "MECHEL_REPORT_BASELINE=${range.baseline}", "MECHEL_REPORT_SINCE=${range.since}"]) {
            mechelCi.oneScript('Сформировать commits.json из истории develop', env.MECHEL_WORK_REPORT_SCRIPT)
        }
    }
    if (advanceReport) {
        writeJSON file: "${snapshot}/work-report-published.json", json: [commit: env.MECHEL_ERP_COMMIT]
        archiveArtifacts artifacts: "${snapshot}/work-report-published.json"
    } else {
        mechelCi.info('Повторный список опубликован. Граница автоматической рассылки сохранена.')
    }
}

def gitChanges(String sourcePath, String baseline, String lookback) {
    return withEnv(["MECHEL_GIT_PATH=${sourcePath}", "MECHEL_GIT_BASELINE=${baseline}", "MECHEL_GIT_LOOKBACK=${lookback}"]) {
        def changes = bat(label: "Проверить изменения в ${sourcePath}", returnStdout: true, script: '''@echo off
if not "%MECHEL_GIT_BASELINE%"=="" (
    git cat-file -e "%MECHEL_GIT_BASELINE%" 2>nul
    if errorlevel 1 (
        echo previous-successful-commit-unavailable
        exit /b 0
    )
    git diff --name-only "%MECHEL_GIT_BASELINE%" HEAD -- "%MECHEL_GIT_PATH%"
    if errorlevel 1 exit /b 1
    exit /b 0
)
git log -1 --format=%%H --since="%MECHEL_GIT_LOOKBACK%" HEAD -- "%MECHEL_GIT_PATH%"
''')
        return !changes.trim().isEmpty()
    }
}

// Адрес появится после проверки параметров. Jenkins использует эту карту при входе в этап.
def targetLockOptions = [variable: 'MECHEL_TARGET_LOCK']

pipeline {
    agent { label params.LABEL }
    options {
        skipDefaultCheckout()
        disableConcurrentBuilds()
        disableRestartFromStage()
        copyArtifactPermission('01_erp_develop_build,02_erp_mt_develop_update,03_erp_trigger_release_drafts,04_erp_release_draft_update')
    }
    parameters {
        string(name: 'LABEL', defaultValue: 'erp_nightly', description: 'Метка Windows-агента Jenkins.')
        string(name: 'RESUME_BUILD', defaultValue: '', description: 'Номер исходной незавершенной сборки 01. Повторите ее параметры на том же агенте.')
        string(name: 'SOURCE_BUILD', defaultValue: '', description: 'Номер предыдущей сборки 01, например 36. При заполнении используются ее готовые файлы, а операции на ночной базе пропускаются. Выберите REPUBLISH_WORK_REPORT, UPDATE_MT и/или UPDATE_DRAFT.')
        booleanParam(name: 'REPUBLISH_WORK_REPORT', defaultValue: false, description: 'Повторить публикацию commits.json из коммитов сборки, указанной в SOURCE_BUILD.')
        string(name: 'CHECK_TIME', defaultValue: '24 hours ago', description: 'Период дополнительной проверки изменений, например 24 hours ago.')
        booleanParam(name: 'FORCE_BUILD', defaultValue: false, description: 'Собрать выбранные CF и CFE при отсутствии изменений.')
        booleanParam(name: 'CREATE_CF', defaultValue: true, description: 'Собирать основную конфигурацию при изменениях src/cf.')
        booleanParam(name: 'CREATE_EXT', defaultValue: true, description: 'Собирать Mechel при изменениях src/cfe/Mechel.')
        booleanParam(name: 'LOAD_CF', defaultValue: true, description: 'Применить собранную CF в ночной базе.')
        booleanParam(name: 'LOAD_EXT', defaultValue: true, description: 'Проверить применимость и установить собранное расширение.')
        booleanParam(name: 'RESTORE_COPY', defaultValue: false, description: 'Восстановить ночную базу из источника, указанного в erp-automation.json, и установить пароль DataExchange.')
        booleanParam(name: 'NEED_FIRST_MAINTENCE', defaultValue: false, description: 'Создать пользователей Разработчик и Аналитик через fm_develop.epf из api/plugins.')
        booleanParam(name: 'SETUP_TOOLKIT', defaultValue: false, description: 'Установить Infostart Toolkit при его отсутствии и назначить его роль DataExchange, Разработчику и Аналитику.')
        booleanParam(name: 'INSTALL_YAXUNIT', defaultValue: false, description: 'Установить или обновить YAxUnit из api/plugins/YAxUnit.cfe.')
        booleanParam(name: 'INSTALL_EXTRA_EXTENSION', defaultValue: false, description: 'Установить или обновить один дополнительный .cfe без назначения ролей.')
        string(name: 'EXTRA_EXTENSION_NAME', defaultValue: '', description: 'Имя расширения в 1С, например MyExtension. Используется при INSTALL_EXTRA_EXTENSION.')
        string(name: 'EXTRA_EXTENSION_PATH', defaultValue: '', description: 'Сетевой путь к .cfe, например \\\\server\\share\\MyExtension.cfe. Используется при INSTALL_EXTRA_EXTENSION.')
        booleanParam(name: 'SKIP_EXTRA_EXTENSION_APPLICABILITY', defaultValue: false,
            description: 'Пропустить явную проверку применимости только для INSTALL_EXTRA_EXTENSION. Ошибки при записи расширения по-прежнему останавливают сборку.')
        booleanParam(name: 'START_UPDATE', defaultValue: true, description: 'Выполнить монопольное обновление после установок. Если сборка CF/CFE выключена, можно запустить отдельно.')
        booleanParam(name: 'START_SMOKE_TESTS', defaultValue: true, description: 'Запустить дымовые тесты на ночной базе. Можно включить отдельно, если YAxUnit уже установлен. Настройки по умолчанию берутся из yaxunit_smoke.json в develop.')
        booleanParam(name: 'START_SYNTAX_CHECK', defaultValue: false, description: 'После установки выполнить синтаксическую проверку.')
        booleanParam(name: 'UPDATE_MT', defaultValue: true, description: 'Обновить МТ файлами текущей сборки или готовым комплектом SOURCE_BUILD.')
        booleanParam(name: 'UPDATE_DRAFT', defaultValue: true, description: 'Обновить драфты обоими файлами develop. Если новых CF или CFE нет, используется последняя опубликованная версия из artifactsRoot/develop.')
        booleanParam(name: 'DRAFT_FIRST_MAINTENANCE', defaultValue: false, description: 'Выполнить fm_draft.epf из api/plugins в каждой драфт-базе при ее обновлении.')
        booleanParam(name: 'ENABLE_LOG', defaultValue: false, description: 'Подробный журнал Mechel уровня DEBUG.')
        credentials(name: 'TOKEN', credentialType: 'org.jenkinsci.plugins.plaincredentials.impl.StringCredentialsImpl',
            defaultValue: 'erp-restore-api-token', required: true, description: 'Токен оркестратора.')
        credentials(name: 'ENTERPRISE_PASSWORD', credentialType: 'org.jenkinsci.plugins.plaincredentials.impl.StringCredentialsImpl',
            defaultValue: 'erp-dataexchange-password', required: true, description: 'При восстановлении новый пароль DataExchange, без восстановления действующий. Jenkins Secret Text.')
    }
    stages {
        stage('1/19 Подготовка параметров') {
            steps {
                echo '''Этапы сборки
1/19 Подготовка параметров
2/19 Обновление репозитория develop
3/19 Проверка платформы и файлов на агенте
4/19 Восстановление ночной базы
5/19 Блокировка ночной базы и завершение сеансов
6/19 Сборка файлов CF и CFE
7/19 Создание пользователей Разработчик и Аналитик
8/19 Загрузка и применение основной конфигурации
9/19 Загрузка и проверка расширения Mechel
10/19 Установка Infostart Toolkit
11/19 Установка YAxUnit
12/19 Установка дополнительного расширения
13/19 Монопольное обновление ERP
14/19 Назначение прав Infostart Toolkit
15/19 Синтаксическая проверка
16/19 Публикация комплекта develop
17/19 Снятие блокировки ночной базы
18/19 Дымовые тесты ERP
19/19 Подготовка списка работ develop'''
                script {
                    settings = mechelCi.loadSettings()
                    mechelCi.nightlyWorkspace(settings.nightly.target, params.ENABLE_LOG)
                    targetLockOptions.resource = mechelCi.targetResource(env.MECHEL_RESTORE_TARGET)
                    env.MECHEL_ERP_COMMIT = ''
                    env.MECHEL_REPORT_BASELINE = ''
                    def sourceBuild = params.SOURCE_BUILD?.trim() ?: ''
                    env.MECHEL_REUSE_SOURCE = (sourceBuild != '').toString()
                    if (sourceBuild && (!(sourceBuild ==~ /[1-9][0-9]{0,9}/) ||
                        sourceBuild.toLong() >= env.BUILD_NUMBER.toLong())) {
                        error('В SOURCE_BUILD укажите номер предыдущей сборки 01, например 36, без символа #.')
                    }
                    if (sourceBuild && params.RESUME_BUILD?.trim()) {
                        error('SOURCE_BUILD используется для готового комплекта. Оставьте RESUME_BUILD пустым.')
                    }
                    if (!sourceBuild && params.REPUBLISH_WORK_REPORT) {
                        error('Для REPUBLISH_WORK_REPORT укажите SOURCE_BUILD.')
                    }
                    if (sourceBuild && !(params.REPUBLISH_WORK_REPORT || params.UPDATE_MT || params.UPDATE_DRAFT)) {
                        error('Выберите REPUBLISH_WORK_REPORT, UPDATE_MT или UPDATE_DRAFT.')
                    }
                    def options = ['CHECK_TIME', 'FORCE_BUILD', 'CREATE_CF', 'CREATE_EXT', 'LOAD_CF', 'LOAD_EXT',
                        'RESTORE_COPY', 'NEED_FIRST_MAINTENCE', 'SETUP_TOOLKIT', 'INSTALL_YAXUNIT', 'INSTALL_EXTRA_EXTENSION',
                        'EXTRA_EXTENSION_NAME', 'EXTRA_EXTENSION_PATH', 'SKIP_EXTRA_EXTENSION_APPLICABILITY',
                        'START_UPDATE', 'START_SMOKE_TESTS', 'START_SYNTAX_CHECK', 'UPDATE_DRAFT', 'DRAFT_FIRST_MAINTENANCE']
                    def plan = [target: settings.nightly.target, source: settings.nightly.restoreSource,
                        mtTarget: settings.nightly.mtTarget, drafts: settings.drafts, repository: env.MECHEL_GIT_URL,
                        version: settings.platformVersion, artifactsRoot: settings.artifactsRoot,
                        options: options.collectEntries { name -> [(name): params[name]] }]
                    // Старое состояние можно продолжать с прежним поведением UPDATE_MT по умолчанию.
                    if (params.UPDATE_MT == false) {
                        plan.options.UPDATE_MT = false
                    }
                    if (sourceBuild) {
                        plan.sourceBuild = sourceBuild
                        plan.republishWorkReport = params.REPUBLISH_WORK_REPORT
                    }
                    env.MECHEL_RUN_DIR = mechelCi.openCheckpoint('mechel-nightly', params.RESUME_BUILD, plan)
                    dir(env.MECHEL_RUN_DIR) { env.MECHEL_CONFIG_DIR = pwd() }
                    env.MECHEL_PREVIOUS_DEVELOP_COMMIT = ''
                    dir("${env.MECHEL_RUN_DIR}/previous-nightly") {
                        deleteDir()
                        copyArtifacts projectName: env.JOB_NAME, selector: specific('lastSuccessfulBuild'),
                            filter: 'mechel-nightly/*/nightly-build.json,mechel-nightly/*/accepted-develop-commit.txt',
                            flatten: true, optional: true
                        if (fileExists('accepted-develop-commit.txt')) {
                            env.MECHEL_PREVIOUS_DEVELOP_COMMIT = readFile(file: 'accepted-develop-commit.txt', encoding: 'UTF-8').trim()
                        } else if (fileExists('nightly-build.json')) {
                            def previous = readJSON file: 'nightly-build.json', returnPojo: true
                            def previousCommit = previous.containsKey('developCommit') ? previous.developCommit : previous.commit
                            env.MECHEL_PREVIOUS_DEVELOP_COMMIT = previousCommit ?: ''
                        }
                    }
                    env.MECHEL_KEEP_BUILD_FILES = 'true'
                    env.MECHEL_SKIP_EXTRA_EXTENSION_APPLICABILITY = (params.SKIP_EXTRA_EXTENSION_APPLICABILITY == true).toString()
                    env.MECHEL_BUILD_SELECTION = 'none'
                    env.MECHEL_INSTALL_SELECTION = 'none'
                    if (sourceBuild) {
                        def source
                        dir("${env.MECHEL_RUN_DIR}/source-nightly") {
                            source = mechelCi.readNightlyManifest(env.JOB_NAME, sourceBuild)
                        }
                        if (source.build.toString() != sourceBuild || source.job != env.JOB_NAME) {
                            error('Манифест не соответствует выбранной сборке 01.')
                        }
                        env.MECHEL_SOURCE_BUILD = sourceBuild
                        env.MECHEL_REPORT_SOURCE_BUILD = source.sourceBuild ?: sourceBuild
                        env.MECHEL_SOURCE_COMMIT = source.commit ?: ''
                        env.MECHEL_ERP_COMMIT = env.MECHEL_SOURCE_COMMIT
                        env.MECHEL_SOURCE_SELECTION = source.draftSelection == 'both' ? 'both' : source.selection
                        env.MECHEL_ARTIFACT_ID = source.bundle
                        if ((params.UPDATE_MT || params.UPDATE_DRAFT) &&
                            (!env.MECHEL_ARTIFACT_ID || env.MECHEL_SOURCE_SELECTION == 'none')) {
                            error("В сборке #${sourceBuild} нет опубликованного комплекта.")
                        }
                        if (params.UPDATE_DRAFT && env.MECHEL_SOURCE_SELECTION != 'both') {
                            error("В сборке #${sourceBuild} нет обоих файлов CF и CFE для драфтов.")
                        }
                        currentBuild.description = "Повтор по сборке #${sourceBuild}"
                        targetLockOptions.resource = 'mechel-develop-replay'
                        mechelCi.info("Используем комплект #${sourceBuild}. Операции с ночной базой и сборка файлов пропущены.")
                        return
                    }
                    env.MECHEL_EPF_FILE = env.MECHEL_DEVELOP_EPF
                    env.MECHEL_TOOLKIT_SKIP_MISSING_USERS = 'true'
                    if (params.START_SMOKE_TESTS) {
                        dir('erp-source') {
                            def repositoryDir = pwd()
                            env.MECHEL_SMOKE_CONFIG = mechelCi.configuredFile(settings.plugins?.yaxunitSmokeConfig ?: 'yaxunit_smoke.json',
                                repositoryDir, 'plugins.yaxunitSmokeConfig')
                            env.MECHEL_SMOKE_CONFIG_FROM_REPO = env.MECHEL_SMOKE_CONFIG.startsWith(repositoryDir + '\\').toString()
                        }
                    }
                    if (params.INSTALL_EXTRA_EXTENSION) {
                        env.MECHEL_EXTENSION_NAME = params.EXTRA_EXTENSION_NAME?.trim() ?: ''
                        env.MECHEL_EXTENSION_FILE = params.EXTRA_EXTENSION_PATH?.trim() ?: ''
                        if ((params.INSTALL_YAXUNIT && env.MECHEL_EXTENSION_NAME.equalsIgnoreCase('YAxUnit'))
                            || (params.SETUP_TOOLKIT && env.MECHEL_EXTENSION_NAME.equalsIgnoreCase('InfostartToolkitCORP'))) {
                            error('Одно расширение должно быть выбрано только в одном параметре установки.')
                        }
                    }
                }
            }
        }
        stage('2/19 Обновление репозитория develop') {
            when {
                expression { env.MECHEL_REUSE_SOURCE != 'true' &&
                    (params.CREATE_CF || params.CREATE_EXT || (params.START_SMOKE_TESTS && env.MECHEL_SMOKE_CONFIG_FROM_REPO == 'true')) }
            }
            steps {
                script {
                    def buildRequested = params.CREATE_CF || params.CREATE_EXT
                    def lookback = params.CHECK_TIME?.trim()?.replaceAll(/^"|"$/, '')
                    if (buildRequested && !(lookback ==~ /[1-9][0-9]{0,3} (hours?|days?|weeks?) ago/)) {
                        error('CHECK_TIME должен быть в формате 24 hours ago, 2 days ago или 1 week ago.')
                    }
                    def revisionFile = "${env.MECHEL_RUN_DIR}/revision.json"
                    def commit
                    if (fileExists(revisionFile)) {
                        def revision = readJSON file: revisionFile, returnPojo: true
                        commit = mechelCi.checkoutErp('develop', revision.commit)
                        env.MECHEL_REPORT_BASELINE = revision.baseline ?: ''
                        env.MECHEL_BUILD_SELECTION = revision.build
                        env.MECHEL_INSTALL_SELECTION = revision.install
                    } else {
                        dir('erp-source') {
                            bat label: 'Включить длинные пути для клона ERP', script: '''@echo off
if not exist .git (
    git init --quiet || exit /b 1
)
git config --local core.longpaths true
'''
                            def remote = [url: env.MECHEL_GIT_URL, credentialsId: env.GIT_CREDENTIALS_ID]
                            def branch = '*/develop'
                            if (!buildRequested) {
                                // Получение настроек тестов не должно сдвигать коммит последней сборки файлов.
                                remote.name = 'smoke'
                                remote.refspec = '+refs/heads/develop:refs/remotes/smoke/develop'
                                branch = 'smoke/develop'
                            }
                            def checkoutResult = checkout(changelog: buildRequested, poll: buildRequested,
                                scm: [$class: 'GitSCM', branches: [[name: branch]],
                                    extensions: [[$class: 'CloneOption', timeout: 90], [$class: 'CheckoutOption', timeout: 90]],
                                    userRemoteConfigs: [remote]])
                            commit = checkoutResult.GIT_COMMIT
                            def hash = /(?:[0-9a-f]{40}|[0-9a-f]{64})/
                            if (!(commit ==~ hash)) {
                                error('Git не вернул корректный коммит develop.')
                            }
                            if (buildRequested) {
                                def baseline = env.MECHEL_PREVIOUS_DEVELOP_COMMIT ?:
                                    checkoutResult.GIT_PREVIOUS_SUCCESSFUL_COMMIT ?: env.GIT_PREVIOUS_SUCCESSFUL_COMMIT ?: ''
                                if (baseline && !(baseline ==~ hash)) {
                                    error('Git не вернул корректный коммит предыдущей сборки develop.')
                                }
                                env.MECHEL_REPORT_BASELINE = baseline
                                def force = params.FORCE_BUILD || !baseline
                                mechelCi.debug("Проверка Git от ${baseline ?: 'первой сборки'}. Окно ${lookback}. Принудительная сборка: ${force}.")
                                def cf = params.CREATE_CF && (force || gitChanges('src/cf', baseline, lookback))
                                def cfe = params.CREATE_EXT && (force || gitChanges('src/cfe/Mechel', baseline, lookback))
                                env.MECHEL_BUILD_SELECTION = mechelCi.fileSelection(cf, cfe)
                                env.MECHEL_INSTALL_SELECTION = mechelCi.fileSelection(cf && params.LOAD_CF, cfe && params.LOAD_EXT)
                            }
                        }
                        writeJSON file: revisionFile, json: [commit: commit, baseline: env.MECHEL_REPORT_BASELINE,
                            build: env.MECHEL_BUILD_SELECTION, install: env.MECHEL_INSTALL_SELECTION]
                    }
                    env.MECHEL_ERP_COMMIT = buildRequested ? commit : ''
                    mechelCi.info("Коммит ${commit}. Сборка ${env.MECHEL_BUILD_SELECTION}, установка ${env.MECHEL_INSTALL_SELECTION}.")
                }
            }
        }
        stage('3/19 Проверка платформы и файлов на агенте') {
            steps {
                script {
                    if (env.MECHEL_REUSE_SOURCE == 'true') {
                        env.MECHEL_RUN_UPDATE = 'false'
                        env.MECHEL_PREPARE_NIGHTLY = 'false'
                        if (params.UPDATE_MT || params.UPDATE_DRAFT) {
                            withEnv(["MECHEL_BUILD_SELECTION=${env.MECHEL_SOURCE_SELECTION}"]) {
                                mechelCi.oneScript('Проверить готовый комплект исходной сборки', env.MECHEL_PREPARE_SCRIPT, 'check-bundle')
                            }
                        }
                        return
                    }
                    def install = env.MECHEL_INSTALL_SELECTION != 'none'
                    def build = env.MECHEL_BUILD_SELECTION != 'none'
                    def update = params.START_UPDATE && (install || params.SETUP_TOOLKIT || params.INSTALL_YAXUNIT ||
                        params.INSTALL_EXTRA_EXTENSION || (!params.CREATE_CF && !params.CREATE_EXT))
                    def prepare = install || update || params.NEED_FIRST_MAINTENCE || params.SETUP_TOOLKIT ||
                        params.INSTALL_EXTRA_EXTENSION || params.INSTALL_YAXUNIT
                    env.MECHEL_RUN_UPDATE = update.toString()
                    env.MECHEL_PREPARE_NIGHTLY = prepare.toString()
                    if (build || prepare || params.RESTORE_COPY || params.START_SMOKE_TESTS) {
                        env.MECHEL_ARTIFACT_ID = mechelCi.planNightly(build)
                    } else if (params.UPDATE_DRAFT) {
                        env.MECHEL_ARTIFACT_ID = mechelCi.oneScript('Получить номер сетевого комплекта', env.MECHEL_PREPARE_SCRIPT, 'bundle-id', true).trim()
                    }
                    if (build) {
                        def idFile = "${env.MECHEL_RUN_DIR}/work-files-id.txt"
                        if (!fileExists(idFile)) {
                            writeFile file: idFile, text: env.MECHEL_ARTIFACT_ID, encoding: 'UTF-8'
                        }
                        env.MECHEL_WORK_FILES_ID = readFile(file: idFile, encoding: 'UTF-8').trim()
                        env.MECHEL_FILES_DIR = mechelCi.nightlyFilesDirectory(env.MECHEL_WORK_FILES_ID, true)
                    }
                    if (params.UPDATE_DRAFT && !fileExists("${env.MECHEL_RUN_DIR}/published-id.txt")) {
                        mechelCi.oneScript('Проверить готовые файлы develop для драфтов', env.MECHEL_PREPARE_SCRIPT, 'check-develop')
                    }
                    if (prepare || params.RESTORE_COPY) {
                        mechelCi.checkNightlyFiles(update, params.NEED_FIRST_MAINTENCE ? env.MECHEL_EPF_FILE : '')
                        if ((params.SETUP_TOOLKIT || params.INSTALL_EXTRA_EXTENSION || params.INSTALL_YAXUNIT) && !fileExists(env.MECHEL_TOOLKIT_EPF)) {
                            error("Для установки расширений нужна обработка ${env.MECHEL_TOOLKIT_EPF}.")
                        }
                    }
                    if (params.START_SMOKE_TESTS && !fileExists(env.MECHEL_SMOKE_CONFIG)) {
                        error("Не найден файл настроек дымовых тестов ${env.MECHEL_SMOKE_CONFIG}. Проверьте plugins.yaxunitSmokeConfig в erp-automation.json.")
                    }
                    if (prepare || params.RESTORE_COPY || params.START_SMOKE_TESTS) {
                        dir(env.MECHEL_RUN_DIR) {
                            if (params.INSTALL_EXTRA_EXTENSION) {
                                mechelCi.oneScript('Проверить сетевой файл расширения', env.MECHEL_ENTERPRISE_SCRIPT, 'check-extension-file')
                            }
                            if (params.INSTALL_YAXUNIT) {
                                mechelCi.oneScript('Проверить файл YAxUnit', env.MECHEL_ENTERPRISE_SCRIPT, 'check-yaxunit-file')
                            }
                            withEnv(["MECHEL_RESTORE_MODE=${params.RESTORE_COPY ? 'restore' : 'prepare'}"]) {
                                mechelCi.enterprise('check-login', 'Проверить параметры входа DataExchange', 'check-login.log', params.ENTERPRISE_PASSWORD)
                            }
                        }
                    }
                }
            }
        }
        stage('Работа с ночной базой') {
            options {
                lock(targetLockOptions)
            }
            stages {
                stage('4/19 Восстановление ночной базы') {
                    when {
                        beforeOptions true
                        expression { env.MECHEL_REUSE_SOURCE != 'true' && params.RESTORE_COPY }
                    }
                    options {
                        timeout(time: 125, unit: 'MINUTES')
                    }
                    steps {
                        script {
                            mechelCi.checkpoint('restore') {
                                dir(env.MECHEL_RUN_DIR) {
                                    mechelCi.restoreNightly(settings.nightly.restoreSource, params.TOKEN, params.ENTERPRISE_PASSWORD)
                                }
                            }
                        }
                    }
                }

                stage('5/19 Блокировка ночной базы и завершение сеансов') {
                    when { expression { env.MECHEL_REUSE_SOURCE != 'true' && !mechelCi.checkpointDone('ready-to-unlock') &&
                        (env.MECHEL_PREPARE_NIGHTLY == 'true' || params.RESTORE_COPY) } }
                    steps {
                        script {
                            withEnv(["MECHEL_REQUIRE_OWN_LOCK=${mechelCi.checkpointDone('locked')}"]) {
                                mechelCi.lock('lock-and-kick', env.MECHEL_RESTORE_TARGET, params.TOKEN, params.ENABLE_LOG)
                            }
                            mechelCi.checkpoint('locked') {}
                        }
                    }
                }

                stage('6/19 Сборка файлов CF и CFE') {
                    when { expression { env.MECHEL_BUILD_SELECTION != 'none' } }
                    steps {
                        script {
                            try {
                                mechelCi.buildSelectedFiles('из develop')
                            } catch (Throwable failure) {
                                dir('erp-source') {
                                    catchError(buildResult: 'FAILURE', catchInterruptions: false, message: 'Ошибка очистки временных баз сборки') {
                                        mechelCi.oneScript('Удалить временные базы сборки', env.MECHEL_BUILD_SCRIPT, 'cleanup')
                                    }
                                }
                                throw failure
                            }
                        }
                    }
                }

                stage('Подготовка и проверка ночной базы') {
                    when {
                        beforeOptions true
                        expression { env.MECHEL_REUSE_SOURCE != 'true' && (env.MECHEL_PREPARE_NIGHTLY == 'true' || params.START_SMOKE_TESTS) }
                    }
                    options {
                        timeout(time: 165, unit: 'MINUTES')
                    }
                    stages {
                        stage('7/19 Создание пользователей Разработчик и Аналитик') {
                            when { expression { params.NEED_FIRST_MAINTENCE } }
                            steps {
                                script {
                                    mechelCi.checkpoint('users') { dir(env.MECHEL_RUN_DIR) {
                                        mechelCi.enterprise('run', 'Выполнить fm_develop.epf', 'fm-develop.log', params.ENTERPRISE_PASSWORD)
                                    } }
                                }
                            }
                        }

                        stage('8/19 Загрузка и применение основной конфигурации') {
                            when { expression { env.MECHEL_INSTALL_SELECTION in ['cf', 'both'] } }
                            steps {
                                script {
                                    mechelCi.checkpoint('apply-cf') { dir(env.MECHEL_RUN_DIR) {
                                        mechelCi.enterprise('apply-cf', 'Загрузить и применить 1Cv8.cf', 'apply-cf.log', params.ENTERPRISE_PASSWORD)
                                    } }
                                }
                            }
                        }

                        stage('9/19 Загрузка и проверка расширения Mechel') {
                            when { expression { env.MECHEL_INSTALL_SELECTION in ['cfe', 'both'] } }
                            steps {
                                script {
                                    mechelCi.applyMechel(params.ENTERPRISE_PASSWORD, true)
                                }
                            }
                        }

                        stage('10/19 Установка Infostart Toolkit') {
                            when { expression { params.SETUP_TOOLKIT } }
                            steps {
                                script {
                                    mechelCi.checkpoint('toolkit') { dir(env.MECHEL_RUN_DIR) {
                                        mechelCi.enterprise('install-toolkit', 'Проверить наличие и установить Toolkit', 'install-toolkit.log', params.ENTERPRISE_PASSWORD)
                                    } }
                                }
                            }
                        }

                        stage('11/19 Установка YAxUnit') {
                            when { expression { params.INSTALL_YAXUNIT } }
                            steps {
                                script {
                                    mechelCi.checkpoint('yaxunit') { dir(env.MECHEL_RUN_DIR) {
                                        mechelCi.enterprise('install-yaxunit', 'Установить YAxUnit без проверки применимости', 'install-yaxunit.log', params.ENTERPRISE_PASSWORD)
                                    } }
                                }
                            }
                        }

                        stage('12/19 Установка дополнительного расширения') {
                            when { expression { params.INSTALL_EXTRA_EXTENSION } }
                            steps {
                                script {
                                    mechelCi.checkpoint('extension') { dir(env.MECHEL_RUN_DIR) {
                                        mechelCi.enterprise('install-extension', 'Установить дополнительное расширение', 'install-extension.log', params.ENTERPRISE_PASSWORD)
                                    } }
                                }
                            }
                        }

                        stage('13/19 Монопольное обновление ERP') {
                            when { expression { env.MECHEL_RUN_UPDATE == 'true' } }
                            steps {
                                script {
                                    mechelCi.checkpoint('update') { dir(env.MECHEL_RUN_DIR) {
                                        mechelCi.enterprise('update', 'Запустить монопольное обновление', 'update-erp.log', params.ENTERPRISE_PASSWORD)
                                    } }
                                }
                            }
                        }

                        stage('14/19 Назначение прав Infostart Toolkit') {
                            when { expression { params.SETUP_TOOLKIT } }
                            steps {
                                script {
                                    mechelCi.checkpoint('toolkit-roles') { dir(env.MECHEL_RUN_DIR) {
                                        mechelCi.enterprise('toolkit-roles', 'Назначить роль Toolkit', 'toolkit-roles.log', params.ENTERPRISE_PASSWORD)
                                    } }
                                }
                            }
                        }

                        stage('15/19 Синтаксическая проверка') {
                            when { expression { params.START_SYNTAX_CHECK && env.MECHEL_INSTALL_SELECTION != 'none' } }
                            steps {
                                script {
                                    if (env.MECHEL_INSTALL_SELECTION in ['cf', 'both']) {
                                        mechelCi.checkpoint('syntax') { dir(env.MECHEL_RUN_DIR) { mechelCi.enterprise('syntax', 'Проверить основную конфигурацию', 'syntax.log', params.ENTERPRISE_PASSWORD) } }
                                    }
                                    if (env.MECHEL_INSTALL_SELECTION in ['cfe', 'both']) {
                                        mechelCi.checkpoint('syntax-cfe') { dir(env.MECHEL_RUN_DIR) { mechelCi.enterprise('syntax-cfe', 'Проверить расширение Mechel', 'syntax-mechel.log', params.ENTERPRISE_PASSWORD) } }
                                    }
                                }
                            }
                        }
                    }
                }

                stage('16/19 Публикация комплекта develop') {
                    options {
                        timeout(time: 4, unit: 'HOURS')
                    }
                    steps {
                        script {
                            if (env.MECHEL_REUSE_SOURCE == 'true') {
                                dir(env.MECHEL_RUN_DIR) {
                                    writeJSON file: 'nightly-build.json', json: [
                                        version: 3, job: env.JOB_NAME, build: env.BUILD_NUMBER,
                                        dispatchExplicitly: true,
                                        sourceBuild: env.MECHEL_REPORT_SOURCE_BUILD, commit: env.MECHEL_SOURCE_COMMIT,
                                        developCommit: env.MECHEL_PREVIOUS_DEVELOP_COMMIT,
                                        mtTarget: settings.nightly.mtTarget, drafts: settings.drafts,
                                        bundle: env.MECHEL_ARTIFACT_ID, selection: env.MECHEL_SOURCE_SELECTION,
                                        mtSelection: params.UPDATE_MT ? env.MECHEL_SOURCE_SELECTION : 'none',
                                        draftSelection: params.UPDATE_DRAFT ? 'both' : 'none', updateDraft: params.UPDATE_DRAFT,
                                        draftMaintenance: params.DRAFT_FIRST_MAINTENANCE, detailed: params.ENABLE_LOG
                                    ]
                                }
                                mechelCi.archiveNightlyManifest()
                                return
                            }
                            def built = env.MECHEL_BUILD_SELECTION != 'none'
                            def publishBundle = built || params.UPDATE_DRAFT
                            def manifestVersion = 3
                            if (publishBundle) {
                                def publishedFile = "${env.MECHEL_RUN_DIR}/published-id.txt"
                                def formatFile = "${env.MECHEL_RUN_DIR}/published-v3.done"
                                if (!fileExists(publishedFile)) {
                                    def participants = (built && params.UPDATE_MT != false ? ['mt'] : []) +
                                        (params.UPDATE_DRAFT ? settings.drafts.collect { it.id } : [])
                                    def policy = (participants ?: ['publication']).join(',')
                                    dir(env.MECHEL_RUN_DIR) {
                                        withEnv(["MECHEL_BUNDLE_POLICY=${policy}", "MECHEL_BUNDLE_DRAFT_FILES=${params.UPDATE_DRAFT}"]) {
                                            lock(resource: 'mechel-develop-artifacts') {
                                                mechelCi.oneScript('Опубликовать сетевой комплект develop и обновить собранные файлы', env.MECHEL_PREPARE_SCRIPT, 'publish')
                                            }
                                        }
                                        if (!participants) {
                                            withEnv(['MECHEL_BUNDLE_CONSUMER=publication', 'MECHEL_BUNDLE_STATUS=success']) {
                                                mechelCi.oneScript('Отметить публикацию комплекта без обновления баз', env.MECHEL_PREPARE_SCRIPT, 'bundle-status')
                                            }
                                        }
                                    }
                                    writeFile file: formatFile, text: 'ok', encoding: 'UTF-8'
                                    writeFile file: publishedFile, text: env.MECHEL_ARTIFACT_ID, encoding: 'UTF-8'
                                } else if (!fileExists(formatFile)) {
                                    manifestVersion = 2
                                }
                                env.MECHEL_ARTIFACT_ID = readFile(file: publishedFile, encoding: 'UTF-8').trim()
                            }
                            dir(env.MECHEL_RUN_DIR) {
                                writeJSON file: 'nightly-build.json', json: [
                                    version: manifestVersion, job: env.JOB_NAME, build: env.BUILD_NUMBER, commit: env.MECHEL_ERP_COMMIT ?: '',
                                    dispatchExplicitly: true,
                                    developCommit: env.MECHEL_PREVIOUS_DEVELOP_COMMIT,
                                    mtTarget: settings.nightly.mtTarget, drafts: settings.drafts,
                                    bundle: publishBundle ? env.MECHEL_ARTIFACT_ID : '',
                                    draftSelection: manifestVersion == 3 && params.UPDATE_DRAFT ? 'both' : 'none',
                                    selection: env.MECHEL_BUILD_SELECTION,
                                    mtSelection: params.UPDATE_MT != false ? env.MECHEL_BUILD_SELECTION : 'none',
                                    updateDraft: params.UPDATE_DRAFT,
                                    draftMaintenance: params.DRAFT_FIRST_MAINTENANCE, detailed: params.ENABLE_LOG
                                ]
                            }
                            mechelCi.archiveNightlyManifest()
                        }
                    }
                }

                stage('17/19 Снятие блокировки ночной базы') {
                    when { expression { env.MECHEL_REUSE_SOURCE != 'true' } }
                    steps {
                        script {
                            mechelCi.checkpoint('ready-to-unlock') {}
                            if (mechelCi.checkpointDone('locked')) {
                                mechelCi.checkpoint('nightly-unlocked') {
                                    mechelCi.lock('unlock-with-jobs', env.MECHEL_RESTORE_TARGET, params.TOKEN, params.ENABLE_LOG)
                                }
                            }
                        }
                    }
                }

                stage('18/19 Дымовые тесты ERP') {
                    when { expression { env.MECHEL_REUSE_SOURCE != 'true' && params.START_SMOKE_TESTS } }
                    steps {
                        script {
                            def smokeCompleted = false
                            catchError(buildResult: 'SUCCESS', stageResult: 'UNSTABLE', catchInterruptions: false,
                                message: 'Дымовые тесты завершились с ошибкой. Сборка продолжается. Подробности в Allure и smoke-yaxunit.log.') {
                                try {
                                    timeout(time: 165, unit: 'MINUTES') {
                                        mechelCi.checkpoint('smoke') {
                                            def resultsPath = 'erp-source/allure/smoke'
                                            def resultsDirectory
                                            dir(resultsPath) {
                                                deleteDir()
                                                resultsDirectory = pwd()
                                            }
                                            env.MECHEL_SMOKE_RESULTS = resultsPath
                                            dir(env.MECHEL_RUN_DIR) {
                                                withEnv(["MECHEL_SMOKE_ALLURE_DIR=${resultsDirectory}"]) {
                                                    mechelCi.enterprise('smoke', 'Проверить ERP через YAxUnit', 'smoke.log', params.ENTERPRISE_PASSWORD)
                                                }
                                            }
                                        }
                                    }
                                    smokeCompleted = true
                                } catch (FlowInterruptedException interruption) {
                                    if (interruption.isActualInterruption()) {
                                        throw interruption
                                    }
                                    error('Дымовые тесты не завершились за 165 минут.')
                                }
                            }
                            env.MECHEL_SMOKE_WARNING = (!smokeCompleted).toString()
                        }
                    }
                }

            }
            post {
                cleanup {
                    script {
                        if (currentBuild.currentResult in ['SUCCESS', 'UNSTABLE']) {
                            mechelCi.checkpoint('complete') {}
                        }
                    }
                }
            }
        }
        stage('19/19 Подготовка списка работ develop') {
            steps { script {
                def reportCompleted = false
                catchError(buildResult: 'SUCCESS', stageResult: 'UNSTABLE', catchInterruptions: false,
                    message: 'Не удалось опубликовать список работ. Сборка и запуск зависимых джоб продолжаются.') {
                    try {
                        timeout(time: 5, unit: 'MINUTES') { publishWorkReport(settings) }
                        reportCompleted = true
                    } catch (FlowInterruptedException interruption) {
                        if (interruption.isActualInterruption()) {
                            throw interruption
                        }
                        error('Истекли 5 минут на подготовку списка работ. Проверьте доступ агента к пути nightly.workReport.file.')
                    }
                }
                env.MECHEL_WORK_REPORT_WARNING = (!reportCompleted).toString()
            } }
        }
    }
    post {
        always {
            script {
                def resultsPath = env.MECHEL_SMOKE_RESULTS
                if (resultsPath) {
                    def resultsCount = findFiles(glob: "${resultsPath}/**/*-result.json").length
                    if (resultsCount > 0) {
                        mechelCi.info("Для отчета Allure найдено ${resultsCount} результатов в ${resultsPath}.")
                        def resultBeforeAllure = currentBuild.currentResult
                        def reportPublished = false
                        def resultsArchived = false
                        catchError(buildResult: 'UNSTABLE', stageResult: 'UNSTABLE', catchInterruptions: false,
                            message: 'Не удалось сформировать отчет Allure') {
                            allure jdk: '', report: 'erp-source/allure/report', reportBuildPolicy: 'ALWAYS',
                                results: [[path: resultsPath]]
                            reportPublished = true
                            mechelCi.info('Отчет Allure сформирован.')
                        }
                        catchError(buildResult: 'UNSTABLE', stageResult: 'UNSTABLE', catchInterruptions: false,
                            message: 'Не удалось сохранить исходные результаты Allure') {
                            archiveArtifacts artifacts: "${resultsPath}/**"
                            resultsArchived = true
                        }
                        // Некоторые версии Allure сами выставляют UNSTABLE по результатам тестов.
                        if (reportPublished && resultsArchived && resultBeforeAllure == 'SUCCESS' &&
                            currentBuild.currentResult == 'UNSTABLE') {
                            env.MECHEL_SMOKE_REPORT_WARNING = 'true'
                        }
                    } else {
                        mechelCi.info("В ${resultsPath} нет результатов YAxUnit для отчета Allure.")
                    }
                }
            }
        }
        unsuccessful {
            script {
                if (env.MECHEL_KEEP_BUILD_FILES == 'true' && !mechelCi.checkpointDone('complete')) {
                    mechelCi.info("Для продолжения укажите RESUME_BUILD=${env.MECHEL_LOCK_BUILD_NUMBER} на том же агенте.")
                }
            }
        }
        cleanup {
            script {
                catchError(buildResult: 'FAILURE', catchInterruptions: false, message: 'Ошибка завершения ночной сборки') {
                    def allowedWarning = false
                    try {
                        if (env.MECHEL_WORK_FILES_ID && mechelCi.checkpointDone('complete')) {
                            mechelCi.removeNightlyWorkFiles()
                        }
                        if (currentBuild.currentResult == 'SUCCESS' &&
                            (env.MECHEL_SMOKE_WARNING == 'true' || env.MECHEL_WORK_REPORT_WARNING == 'true')) {
                            currentBuild.result = 'UNSTABLE'
                            allowedWarning = true
                        } else {
                            allowedWarning = env.MECHEL_SMOKE_REPORT_WARNING == 'true'
                        }
                    } finally {
                        mechelCi.finishNightly('', false, '', false)
                    }
                    def complete = env.MECHEL_RUN_DIR && mechelCi.checkpointDone('complete')
                    if (complete && (currentBuild.currentResult == 'SUCCESS' ||
                        (currentBuild.currentResult == 'UNSTABLE' && allowedWarning))) {
                        def baseline = "${env.MECHEL_RUN_DIR}/accepted-develop-commit.txt"
                        def accepted = env.MECHEL_REUSE_SOURCE == 'true' ?
                            (env.MECHEL_PREVIOUS_DEVELOP_COMMIT ?: env.MECHEL_SOURCE_COMMIT) :
                            (env.MECHEL_ERP_COMMIT ?: env.MECHEL_PREVIOUS_DEVELOP_COMMIT)
                        writeFile file: baseline, text: accepted, encoding: 'UTF-8'
                        archiveArtifacts artifacts: baseline
                        def manifest = readJSON file: "${env.MECHEL_RUN_DIR}/nightly-build.json", returnPojo: true
                        def jobs = []
                        if (manifest.mtSelection != 'none') {
                            jobs.add('02_erp_mt_develop_update')
                        }
                        if (manifest.updateDraft &&
                            (manifest.version == 3 ? manifest.draftSelection : manifest.selection) != 'none') {
                            jobs.add('03_erp_trigger_release_drafts')
                        }
                        jobs.each { jobName ->
                            catchError(buildResult: 'FAILURE', catchInterruptions: false,
                                message: "Не удалось запустить ${jobName} по комплекту #${env.BUILD_NUMBER}.") {
                                mechelCi.info("Запускаем ${jobName} по комплекту #${env.BUILD_NUMBER}.")
                                build job: jobName, wait: false, parameters: [
                                    string(name: 'SOURCE_BUILD', value: env.BUILD_NUMBER)
                                ]
                            }
                        }
                    } else if (currentBuild.currentResult == 'UNSTABLE') {
                        mechelCi.info('Есть предупреждение вне дымовых тестов и списка работ. МТ и драфты автоматически не запускаются.')
                    }
                }
                mechelCi.notifyResult(env.MECHEL_MAIL_GROUP ?: 'dev', currentBuild.description ?: '')
            }
        }
    }
}
