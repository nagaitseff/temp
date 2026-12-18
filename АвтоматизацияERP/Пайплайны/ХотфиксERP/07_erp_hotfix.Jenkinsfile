@Library('1c-utils') _

import org.jenkinsci.plugins.workflow.steps.FlowInterruptedException

def prepareHotfix() {
    def settings = mechelCi.loadSettings()
    def hotfix = settings.hotfix
    if (!(hotfix instanceof Map) || !(hotfix.restoreSources instanceof Map)) {
        error('Заполните раздел hotfix в общих настройках ERP.')
    }
    def branch = params.BRANCH_NAME.trim()
    if (!(branch ==~ /hotfix\/\d+\.\d+\.\d+\.\d+_\d{2}/)) {
        error('Укажите ветку hotfix/X.X.X.X_NN.')
    }
    def buildTarget = mechelCi.baseAddress(hotfix.buildTarget, 'hotfix.buildTarget')
    def testTarget = mechelCi.baseAddress(hotfix.testTarget, 'hotfix.testTarget')
    def sources = [:]
    ['ERP_YU', 'ERP_KGOK', 'ERP_YKUZ'].each { name ->
        sources[name] = mechelCi.baseAddress(hotfix.restoreSources[name], "hotfix.restoreSources.${name}")
    }
    if (([buildTarget, testTarget] + sources.values()).toSet().size() != 5) {
        error('Адреса баз хотфикса и источников должны различаться.')
    }
    def root = mechelCi.windowsPath(hotfix.root, 'hotfix.root')
    def supply = mechelCi.windowsPath(hotfix.supplyDirectory, 'hotfix.supplyDirectory')
    def delivery = mechelCi.windowsPath(settings.deliveryRoot, 'deliveryRoot')
    def version = branch.substring('hotfix/'.length())
    mechelCi.nightlyWorkspace(testTarget, params.ENABLE_LOG, 'mechel-hotfix')
    def smokeExtension = mechelCi.configuredFile(settings.plugins?.smokeExtension ?: 'Smoke.cfe',
        env.MECHEL_PLUGINS_DIR, 'plugins.smokeExtension')
    def plan = [branch: branch, buildTarget: buildTarget, testTarget: testTarget,
        buildSource: sources[params.RESTORE_HOTFIX_FROM] ?: '',
        testSource: sources[params.RESTORE_TEST_FROM] ?: '',
        cfu: params.BUILD_CFU, cfe: params.BUILD_CFE, root: root, supply: supply,
        delivery: delivery, repository: env.MECHEL_GIT_URL, platform: settings.platformVersion,
        smokeExtension: smokeExtension, smokeConfig: settings.plugins?.yaxunitSmokeConfig ?: 'yaxunit_smoke.json']
    env.MECHEL_RUN_DIR = mechelCi.openCheckpoint('mechel-hotfix', params.RESUME_BUILD, plan)
    env.MECHEL_HOTFIX_CHECKPOINT_OPEN = 'true'
    dir(env.MECHEL_RUN_DIR) { env.MECHEL_CONFIG_DIR = pwd() }
    env.MECHEL_SUPPLY_DIR = supply
    env.MECHEL_EPF_FILE = env.MECHEL_DEVELOP_EPF
    env.MECHEL_BUILD_SELECTION = mechelCi.fileSelection(false, params.BUILD_CFE)
    env.MECHEL_HOTFIX_BUILD_TARGET = buildTarget
    env.MECHEL_HOTFIX_TEST_TARGET = testTarget
    env.MECHEL_HOTFIX_BUILD_SOURCE = plan.buildSource
    env.MECHEL_HOTFIX_TEST_SOURCE = plan.testSource
    env.MECHEL_HOTFIX_VERSION = version
    env.MECHEL_HOTFIX_STORE = mechelCi.joinPath(root, version)
    env.MECHEL_HOTFIX_DELIVERY = mechelCi.joinPath(mechelCi.joinPath(delivery, 'hotfix'), version)
    env.MECHEL_SMOKE_EXTENSION = smokeExtension
    env.MECHEL_SMOKE_CONFIG_SETTING = plan.smokeConfig
    env.MECHEL_SMOKE_RESULTS = "${env.MECHEL_RUN_DIR}/smoke-allure"
    currentBuild.description = branch
    def revisionFile = "${env.MECHEL_RUN_DIR}/revision.json"
    def commit = fileExists(revisionFile) ? readJSON(file: revisionFile, returnPojo: true).commit : ''
    env.MECHEL_ERP_COMMIT = mechelCi.checkoutErp(branch, commit)
    if (!(env.MECHEL_ERP_COMMIT ==~ /(?:[0-9a-f]{40}|[0-9a-f]{64})/)) {
        error('Git не вернул корректный коммит хотфикса.')
    }
    writeJSON file: revisionFile, json: [commit: env.MECHEL_ERP_COMMIT]
    dir('erp-source') {
        env.MECHEL_CF_SOURCE = mechelCi.joinPath(pwd(), 'src\\cf')
        env.MECHEL_SMOKE_CONFIG = mechelCi.configuredFile(env.MECHEL_SMOKE_CONFIG_SETTING, pwd(), 'plugins.yaxunitSmokeConfig')
    }
    mechelCi.planNightly(params.BUILD_CFE)
    mechelCi.checkNightlyFiles(true, (plan.buildSource || plan.testSource) ? env.MECHEL_EPF_FILE : '')
    if (!fileExists(env.MECHEL_SMOKE_CONFIG)) {
        error("Нет профиля дымовых тестов ${env.MECHEL_SMOKE_CONFIG}.")
    }
    if (plan.testSource) {
        [env.MECHEL_YAXUNIT_CFE, env.MECHEL_SMOKE_EXTENSION, env.MECHEL_TOOLKIT_EPF].each { path ->
            if (!fileExists(path)) { error("Не найден файл ${path}.") }
        }
    }
    if (params.BUILD_CFU && !mechelCi.checkpointDone('built-cfu')) {
        if (!fileExists(mechelCi.joinPath(env.MECHEL_CF_SOURCE, 'Configuration.xml'))) {
            error('В выбранной ветке отсутствуют исходники основной конфигурации.')
        }
        if (!fileExists(supply)) { error("Не найден каталог предыдущих CF ${supply}.") }
    }
}

def withTarget(String target, Closure operation) {
    withEnv(["MECHEL_RESTORE_TARGET=${target}", "MECHEL_TARGET_LOCK=${mechelCi.targetResource(target)}"]) {
        operation()
    }
}

def prepareHotfixBase(String kind, String target, String source) {
    withTarget(target) {
        if (source) {
            mechelCi.checkpoint("restore-${kind}") {
                dir("${env.MECHEL_RUN_DIR}/restore-${kind}") {
                    timeout(time: 125, unit: 'MINUTES') {
                        mechelCi.restoreNightly(source, params.TOKEN, params.ENTERPRISE_PASSWORD, true)
                    }
                }
            }
        }
        if (!mechelCi.checkpointDone('ready-to-unlock')) {
            withEnv(["MECHEL_REQUIRE_OWN_LOCK=${mechelCi.checkpointDone("locked-${kind}")}"]) {
                mechelCi.lock('lock-and-kick', target, params.TOKEN, params.ENABLE_LOG)
            }
            mechelCi.checkpoint("locked-${kind}") {}
        }
        if (source) {
            mechelCi.checkpoint("users-${kind}") {
                dir(env.MECHEL_RUN_DIR) {
                    mechelCi.enterprise('run', 'Создать пользователей Разработчик и Аналитик',
                        "users-${kind}.log", params.ENTERPRISE_PASSWORD)
                }
            }
        }
    }
}

def hotfixEnterpriseStep(String key, String action, String title) {
    mechelCi.checkpoint(key) {
        dir(env.MECHEL_RUN_DIR) {
            mechelCi.enterprise(action, title, "${key}.log", params.ENTERPRISE_PASSWORD)
        }
    }
}

def checkHotfixFile(String name) {
    if (!fileExists("${env.MECHEL_RUN_DIR}/${name}") ||
        findFiles(glob: "${env.MECHEL_RUN_DIR}/${name}").any { it.length == 0 }) {
        error("Нет непустого файла ${name} исходной сборки. Проверьте ее файлы.")
    }
}

def buildHotfixSupply() {
    withTarget(env.MECHEL_HOTFIX_BUILD_TARGET) {
        hotfixEnterpriseStep('load-source-cf', 'load-source-cf', 'Загрузить конфигурацию из исходников хотфикса')
        mechelCi.checkpoint('built-cfu') {
            dir(env.MECHEL_RUN_DIR) {
                bat label: 'Очистить незавершенные файлы поставки', script: '''@echo off
for %%F in (supply.cf 1cv8.cfu) do (
    if exist "%%F" del /f /q "%%F"
    if exist "%%F" exit /b 1
)
'''
                mechelCi.enterprise('create-supply', 'Создать CF и CFU', 'build-cfu.log', params.ENTERPRISE_PASSWORD)
            }
            checkHotfixFile('supply.cf')
            checkHotfixFile('1cv8.cfu')
        }
        checkHotfixFile('supply.cf')
        checkHotfixFile('1cv8.cfu')
    }
}

def installHotfix() {
    withTarget(env.MECHEL_HOTFIX_TEST_TARGET) {
        if (params.BUILD_CFU) {
            hotfixEnterpriseStep('apply-cfu', 'apply-cfu', 'Обновить конфигурацию из CFU')
        }
        if (params.BUILD_CFE) {
            checkHotfixFile('Mechel.cfe')
            mechelCi.applyMechel(params.ENTERPRISE_PASSWORD, true)
        }
        if (env.MECHEL_HOTFIX_TEST_SOURCE) {
            hotfixEnterpriseStep('install-yaxunit', 'install-yaxunit', 'Установить YAxUnit без проверки применимости')
            withEnv(['MECHEL_EXTENSION_NAME=Smoke', "MECHEL_EXTENSION_FILE=${env.MECHEL_SMOKE_EXTENSION}",
                     'MECHEL_SKIP_EXTRA_EXTENSION_APPLICABILITY=true']) {
                hotfixEnterpriseStep('install-smoke', 'install-extension', 'Установить Smoke без проверки применимости')
            }
        }
        if (params.BUILD_CFU || params.BUILD_CFE || env.MECHEL_HOTFIX_TEST_SOURCE) {
            hotfixEnterpriseStep('update', 'update', 'Монопольно обновить ERP')
        }
    }
}

def runHotfixSmoke() {
    mechelCi.checkpoint('smoke') {
        def resultsDirectory
        dir(env.MECHEL_SMOKE_RESULTS) {
            deleteDir()
            resultsDirectory = pwd()
        }
        try {
            withTarget(env.MECHEL_HOTFIX_TEST_TARGET) {
                timeout(time: 165, unit: 'MINUTES') {
                    withEnv(["MECHEL_SMOKE_ALLURE_DIR=${resultsDirectory}"]) {
                        dir(env.MECHEL_RUN_DIR) {
                            mechelCi.enterprise('smoke', 'Дымовые тесты ERP', 'smoke.log', params.ENTERPRISE_PASSWORD)
                        }
                    }
                }
            }
        } catch (FlowInterruptedException interruption) {
            if (interruption.isActualInterruption()) {
                throw interruption
            }
            error('Дымовые тесты не завершились за 165 минут.')
        }
        def results = findFiles(glob: "${env.MECHEL_SMOKE_RESULTS}/**/*-result.json")
        if (!results.length) { error('YAxUnit не сформировал результаты тестов.') }
        results.each { result ->
            def test = readJSON file: result.path, returnPojo: true
            if (test.status != 'passed' && test.status != 'skipped') {
                error("Дымовой тест ${test.name ?: result.name} завершился со статусом ${test.status}.")
            }
        }
    }
}

def publishHotfixAllure() {
    if (!env.MECHEL_SMOKE_RESULTS || !findFiles(glob: "${env.MECHEL_SMOKE_RESULTS}/**/*-result.json").length) {
        return
    }
    archiveArtifacts artifacts: "${env.MECHEL_SMOKE_RESULTS}/**"
    allure jdk: '', report: "${env.MECHEL_RUN_DIR}/allure-report", reportBuildPolicy: 'ALWAYS',
        results: [[path: env.MECHEL_SMOKE_RESULTS]]
    env.MECHEL_HOTFIX_ALLURE = "${env.BUILD_URL}allure/"
}

def publishHotfixFile(String name, String destination, String publishedName) {
    checkHotfixFile(name)
    dir(env.MECHEL_RUN_DIR) {
        withEnv(["HOTFIX_SOURCE=${name}", "HOTFIX_DEST=${destination}", "HOTFIX_NAME=${publishedName}"]) {
            bat label: "Опубликовать ${publishedName}", script: '''@echo off
if not exist "%HOTFIX_DEST%\\." mkdir "%HOTFIX_DEST%" || exit /b 1
copy /b /y "%HOTFIX_SOURCE%" "%HOTFIX_DEST%\\%HOTFIX_NAME%.partial" >nul || exit /b 1
move /y "%HOTFIX_DEST%\\%HOTFIX_NAME%.partial" "%HOTFIX_DEST%\\%HOTFIX_NAME%" >nul || exit /b 1
'''
        }
    }
}

def publishHotfix() {
    mechelCi.checkpoint('published') {
        if (params.BUILD_CFU) {
            def revision = env.MECHEL_ERP_COMMIT.take(12)
            publishHotfixFile('supply.cf', env.MECHEL_SUPPLY_DIR,
                "${env.MECHEL_HOTFIX_VERSION}_${revision}_${env.MECHEL_LOCK_BUILD_NUMBER}_1Cv8.cf")
            publishHotfixFile('1cv8.cfu', env.MECHEL_HOTFIX_STORE, '1cv8.cfu')
            publishHotfixFile('1cv8.cfu', env.MECHEL_HOTFIX_DELIVERY, '1cv8.cfu')
        }
        if (params.BUILD_CFE) {
            publishHotfixFile('Mechel.cfe', env.MECHEL_HOTFIX_STORE, 'Mechel.cfe')
            publishHotfixFile('Mechel.cfe', env.MECHEL_HOTFIX_DELIVERY, 'Mechel.cfe')
        }
    }
}

def runHotfix() {
    def buildTarget = env.MECHEL_HOTFIX_BUILD_TARGET
    def testTarget = env.MECHEL_HOTFIX_TEST_TARGET
    lock(resource: mechelCi.targetResource(buildTarget)) {
        lock(resource: mechelCi.targetResource(testTarget)) {
            stage('Восстановление и блокировка баз') {
                prepareHotfixBase('build', buildTarget, env.MECHEL_HOTFIX_BUILD_SOURCE)
                prepareHotfixBase('test', testTarget, env.MECHEL_HOTFIX_TEST_SOURCE)
            }
            stage('Сборка CFU и CFE') {
                if (params.BUILD_CFU) { buildHotfixSupply() }
                if (params.BUILD_CFE) { mechelCi.buildSelectedFiles('хотфикса') }
            }
            stage('Установка и обновление ERP_HOTFIX_TEST') {
                installHotfix()
            }
            stage('Дымовые тесты') {
                runHotfixSmoke()
                publishHotfixAllure()
                if (currentBuild.currentResult != 'SUCCESS') {
                    error('Дымовые тесты и отчет Allure должны завершиться успешно.')
                }
            }
            stage('Публикация поставки') {
                publishHotfix()
            }
            stage('Разблокировка тестовой базы') {
                mechelCi.checkpoint('ready-to-unlock') {}
                mechelCi.checkpoint('test-unlocked') {
                    withTarget(testTarget) {
                        mechelCi.lock('unlock-with-jobs', testTarget, params.TOKEN, params.ENABLE_LOG)
                    }
                }
                mechelCi.checkpoint('complete') {}
            }
        }
    }
}

def finishHotfix() {
    try {
        if (!env.MECHEL_HOTFIX_ALLURE) {
            catchError(buildResult: 'FAILURE', catchInterruptions: false, message: 'Ошибка публикации Allure') {
                publishHotfixAllure()
            }
        }
        if (env.MECHEL_HOTFIX_CHECKPOINT_OPEN == 'true') {
            catchError(buildResult: 'FAILURE', catchInterruptions: false, message: 'Ошибка сохранения журналов') {
                archiveArtifacts artifacts: "${env.MECHEL_RUN_DIR}/*.log,${env.MECHEL_RUN_DIR}/restore-*/restore-guid.txt,${env.MECHEL_RUN_DIR}/revision.json",
                    allowEmptyArchive: true
            }
            if (mechelCi.checkpointDone('complete')) {
                dir(env.MECHEL_RUN_DIR) {
                    bat label: 'Удалить локальные файлы успешной сборки', script: '''@echo off
for %%F in (supply.cf 1cv8.cfu Mechel.cfe) do (
    if exist "%%F" del /f /q "%%F"
    if exist "%%F" exit /b 1
)
'''
                }
            } else {
                mechelCi.info("Для продолжения используйте RESUME_BUILD=${env.MECHEL_LOCK_BUILD_NUMBER} на исходном агенте.")
            }
        }
    } finally {
        mechelCi.notifyResult('hotfix', [currentBuild.description, env.MECHEL_HOTFIX_ALLURE ? "Allure: ${env.MECHEL_HOTFIX_ALLURE}" : ''].findAll { it }.join('\n'))
        mechelCi.removeSettingsSnapshot()
    }
}

pipeline {
    agent { label params.LABEL }
    options {
        skipDefaultCheckout()
        disableConcurrentBuilds()
        timestamps()
    }
    parameters {
        string(name: 'LABEL', defaultValue: 'erp_325', description: 'Windows-агент Jenkins.')
        string(name: 'BRANCH_NAME', defaultValue: 'hotfix/', description: 'Ветка хотфикса, например hotfix/2.5.26.17_01.')
        booleanParam(name: 'BUILD_CFU', defaultValue: true, description: 'Собрать CFU основной конфигурации.')
        booleanParam(name: 'BUILD_CFE', defaultValue: true, description: 'Собрать и проверить Mechel.cfe.')
        choice(name: 'RESTORE_HOTFIX_FROM', choices: ['Не восстанавливать', 'ERP_YU', 'ERP_KGOK', 'ERP_YKUZ'],
            description: 'Источник онлайн-восстановления ERP_HOTFIX.')
        choice(name: 'RESTORE_TEST_FROM', choices: ['Не восстанавливать', 'ERP_YU', 'ERP_KGOK', 'ERP_YKUZ'],
            description: 'Источник онлайн-восстановления ERP_HOTFIX_TEST.')
        string(name: 'RESUME_BUILD', defaultValue: '', description: 'Номер исходной незавершенной сборки. Повторите ее параметры на том же агенте.')
        booleanParam(name: 'ENABLE_LOG', defaultValue: false, description: 'Подробный журнал уровня DEBUG.')
        credentials(name: 'TOKEN', credentialType: 'org.jenkinsci.plugins.plaincredentials.impl.StringCredentialsImpl',
            defaultValue: 'erp-restore-api-token', required: true, description: 'Токен оркестратора.')
        credentials(name: 'ENTERPRISE_PASSWORD', credentialType: 'org.jenkinsci.plugins.plaincredentials.impl.StringCredentialsImpl',
            defaultValue: 'erp-dataexchange-password', required: true, description: 'Пароль DataExchange.')
    }
    stages {
        stage('Подготовка параметров') {
            steps { script { prepareHotfix() } }
        }
        stage('Выполнение хотфикса') {
            steps { script { runHotfix() } }
        }
    }
    post {
        always {
            script { finishHotfix() }
        }
    }
}
