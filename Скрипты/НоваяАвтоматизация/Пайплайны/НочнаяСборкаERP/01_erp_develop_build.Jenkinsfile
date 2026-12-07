@Library('1c-utils') _

def settings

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
)
git log -1 --format=%%H --since="%MECHEL_GIT_LOOKBACK%" HEAD -- "%MECHEL_GIT_PATH%"
''')
        return !changes.trim().isEmpty()
    }
}

pipeline {
    agent { label params.LABEL }
    options {
        skipDefaultCheckout()
        disableConcurrentBuilds()
        disableRestartFromStage()
        copyArtifactPermission('02_erp_mt_develop_update,03_erp_trigger_release_drafts,04_erp_release_draft_update')
    }
    parameters {
        string(name: 'LABEL', defaultValue: 'erp_nightly', description: 'Метка Windows-агента Jenkins.')
        string(name: 'RESUME_BUILD', defaultValue: '', description: 'Номер исходной незавершенной сборки 01. Повторите ее параметры на том же агенте.')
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
        booleanParam(name: 'START_SMOKE_TESTS', defaultValue: true, description: 'После установки выполнить YAxUnit с yaxunit_smoke.json из develop.')
        booleanParam(name: 'START_SYNTAX_CHECK', defaultValue: false, description: 'После установки выполнить синтаксическую проверку.')
        booleanParam(name: 'UPDATE_DRAFT', defaultValue: true, description: 'Разрешить дальнейшее обновление драфт-баз.')
        booleanParam(name: 'DRAFT_FIRST_MAINTENANCE', defaultValue: false, description: 'Выполнить fm_draft.epf из api/plugins в каждой драфт-базе при ее обновлении.')
        booleanParam(name: 'ENABLE_LOG', defaultValue: false, description: 'Подробный журнал Mechel уровня DEBUG.')
        credentials(name: 'INFOBASE_CREDENTIALS',
            credentialType: 'com.cloudbees.plugins.credentials.impl.UsernamePasswordCredentialsImpl',
            defaultValue: '', required: false,
            description: 'Необязательно. Учетная запись управления ИБ для оркестратора, если она не настроена на сервере. При восстановлении используйте учетную запись, пароль которой не меняется заявкой.')
        credentials(name: 'TOKEN', credentialType: 'org.jenkinsci.plugins.plaincredentials.impl.StringCredentialsImpl',
            defaultValue: 'erp-restore-api-token', required: true, description: 'Токен оркестратора.')
        credentials(name: 'ENTERPRISE_PASSWORD', credentialType: 'org.jenkinsci.plugins.plaincredentials.impl.StringCredentialsImpl',
            defaultValue: 'erp-dataexchange-password', required: true, description: 'При восстановлении новый пароль DataExchange, без восстановления действующий. Jenkins Secret Text.')
    }
    stages {
        stage('Подготовка параметров') {
            steps {
                script {
                    settings = mechelCi.loadSettings()
                    mechelCi.nightlyWorkspace(settings.nightly.target, params.ENABLE_LOG)
                    env.MECHEL_ERP_COMMIT = ''
                    def options = ['CHECK_TIME', 'FORCE_BUILD', 'CREATE_CF', 'CREATE_EXT', 'LOAD_CF', 'LOAD_EXT',
                        'RESTORE_COPY', 'NEED_FIRST_MAINTENCE', 'SETUP_TOOLKIT', 'INSTALL_YAXUNIT', 'INSTALL_EXTRA_EXTENSION',
                        'EXTRA_EXTENSION_NAME', 'EXTRA_EXTENSION_PATH', 'SKIP_EXTRA_EXTENSION_APPLICABILITY',
                        'START_UPDATE', 'START_SMOKE_TESTS', 'START_SYNTAX_CHECK', 'UPDATE_DRAFT', 'DRAFT_FIRST_MAINTENANCE']
                    def plan = [target: settings.nightly.target, source: settings.nightly.restoreSource,
                        mtTarget: settings.nightly.mtTarget, drafts: settings.drafts, repository: env.MECHEL_GIT_URL,
                        version: settings.platformVersion, artifactsRoot: settings.artifactsRoot,
                        options: options.collectEntries { name -> [(name): params[name]] }]
                    env.MECHEL_RUN_DIR = mechelCi.openCheckpoint('mechel-nightly', params.RESUME_BUILD, plan)
                    dir(env.MECHEL_RUN_DIR) { env.MECHEL_CONFIG_DIR = pwd() }
                    env.MECHEL_KEEP_BUILD_FILES = 'true'
                    env.MECHEL_SKIP_EXTRA_EXTENSION_APPLICABILITY = (params.SKIP_EXTRA_EXTENSION_APPLICABILITY == true).toString()
                    env.MECHEL_BUILD_SELECTION = 'none'
                    env.MECHEL_INSTALL_SELECTION = 'none'
                    env.MECHEL_EPF_FILE = "${env.MECHEL_PLUGINS_DIR}\\fm_develop.epf"
                    env.MECHEL_TOOLKIT_EPF = "${env.MECHEL_PLUGINS_DIR}\\НастроитьInfostartToolkit.epf"
                    env.MECHEL_TOOLKIT_CFE = "${env.MECHEL_PLUGINS_DIR}\\InfostartToolkitCORP.cfe"
                    env.MECHEL_TOOLKIT_SKIP_MISSING_USERS = 'true'
                    env.MECHEL_YAXUNIT_CFE = "${env.MECHEL_PLUGINS_DIR}\\YAxUnit.cfe"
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
        stage('Обновление репозитория develop') {
            when { expression { params.CREATE_CF || params.CREATE_EXT || (params.INSTALL_YAXUNIT && params.START_SMOKE_TESTS) } }
            steps {
                script {
                    def lookback = params.CHECK_TIME.trim().replaceAll(/^"|"$/, '')
                    if (!(lookback ==~ /[1-9][0-9]{0,3} (hours?|days?|weeks?) ago/)) {
                        error('CHECK_TIME должен быть в формате 24 hours ago, 2 days ago или 1 week ago.')
                    }
                    def revisionFile = "${env.MECHEL_RUN_DIR}/revision.json"
                    if (fileExists(revisionFile)) {
                        def revision = readJSON file: revisionFile, returnPojo: true
                        mechelCi.checkoutErp('develop', revision.commit)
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
                            def checkoutResult = checkout([$class: 'GitSCM', branches: [[name: '*/develop']],
                                extensions: [[$class: 'CloneOption', timeout: 90], [$class: 'CheckoutOption', timeout: 90]],
                                userRemoteConfigs: [[url: env.MECHEL_GIT_URL, credentialsId: env.GIT_CREDENTIALS_ID]]])
                            env.MECHEL_ERP_COMMIT = checkoutResult.GIT_COMMIT
                            def baseline = checkoutResult.GIT_PREVIOUS_SUCCESSFUL_COMMIT ?: (env.GIT_PREVIOUS_SUCCESSFUL_COMMIT ?: '')
                            def hash = /(?:[0-9a-f]{40}|[0-9a-f]{64})/
                            if (!(env.MECHEL_ERP_COMMIT ==~ hash) || (baseline && !(baseline ==~ hash))) {
                                error('Git не вернул корректный коммит для сборки develop.')
                            }
                            def force = params.FORCE_BUILD || !baseline
                            mechelCi.debug("Проверка Git от ${baseline ?: 'первой сборки'}. Окно ${lookback}. Принудительная сборка: ${force}.")
                            def cf = params.CREATE_CF && (force || gitChanges('src/cf', baseline, lookback))
                            def cfe = params.CREATE_EXT && (force || gitChanges('src/cfe/Mechel', baseline, lookback))
                            env.MECHEL_BUILD_SELECTION = mechelCi.fileSelection(cf, cfe)
                            env.MECHEL_INSTALL_SELECTION = mechelCi.fileSelection(cf && params.LOAD_CF, cfe && params.LOAD_EXT)
                        }
                        writeJSON file: revisionFile, json: [commit: env.MECHEL_ERP_COMMIT,
                            build: env.MECHEL_BUILD_SELECTION, install: env.MECHEL_INSTALL_SELECTION]
                    }
                    dir('erp-source') { env.MECHEL_SMOKE_CONFIG = pwd() + '/yaxunit_smoke.json' }
                    mechelCi.info("Коммит ${env.MECHEL_ERP_COMMIT}. Сборка ${env.MECHEL_BUILD_SELECTION}, установка ${env.MECHEL_INSTALL_SELECTION}.")
                }
            }
        }
        stage('Проверка платформы и файлов на агенте') {
            steps {
                script {
                    def install = env.MECHEL_INSTALL_SELECTION != 'none'
                    def build = env.MECHEL_BUILD_SELECTION != 'none'
                    def update = params.START_UPDATE && (install || params.SETUP_TOOLKIT || params.INSTALL_YAXUNIT ||
                        params.INSTALL_EXTRA_EXTENSION || (!params.CREATE_CF && !params.CREATE_EXT))
                    def smoke = params.START_SMOKE_TESTS && (install || params.INSTALL_YAXUNIT)
                    def prepare = install || update || params.NEED_FIRST_MAINTENCE || params.SETUP_TOOLKIT ||
                        params.INSTALL_EXTRA_EXTENSION || params.INSTALL_YAXUNIT
                    env.MECHEL_RUN_UPDATE = update.toString()
                    env.MECHEL_RUN_SMOKE = smoke.toString()
                    env.MECHEL_PREPARE_NIGHTLY = prepare.toString()
                    if (build || prepare || params.RESTORE_COPY) {
                        env.MECHEL_ARTIFACT_ID = mechelCi.planNightly(build)
                    }
                    if (prepare || params.RESTORE_COPY) {
                        mechelCi.checkNightlyFiles(update, params.NEED_FIRST_MAINTENCE ? env.MECHEL_EPF_FILE : '')
                        if ((params.SETUP_TOOLKIT || params.INSTALL_EXTRA_EXTENSION || params.INSTALL_YAXUNIT) && !fileExists(env.MECHEL_TOOLKIT_EPF)) {
                            error("Для установки расширений нужна обработка ${env.MECHEL_TOOLKIT_EPF}.")
                        }
                        if (smoke && !fileExists(env.MECHEL_SMOKE_CONFIG)) {
                            error("Не найден файл плана дымовых тестов ${env.MECHEL_SMOKE_CONFIG}.")
                        }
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
        stage('Восстановление ночной базы') {
            when { expression { params.RESTORE_COPY } }
            options { timeout(time: 125, unit: 'MINUTES') }
            steps { script {
                mechelCi.checkpoint('restore') {
                    dir(env.MECHEL_RUN_DIR) {
                        mechelCi.restoreNightly(settings.nightly.restoreSource, params.TOKEN, params.ENTERPRISE_PASSWORD,
                            params.INFOBASE_CREDENTIALS)
                    }
                }
            } }
        }
        stage('Блокировка ночной базы и завершение сеансов') {
            when { expression { !mechelCi.checkpointDone('ready-to-unlock') && (env.MECHEL_PREPARE_NIGHTLY == 'true' || params.RESTORE_COPY) } }
            steps { script {
                withEnv(["MECHEL_REQUIRE_OWN_LOCK=${mechelCi.checkpointDone('locked')}"]) {
                    mechelCi.lock('lock-and-kick', env.MECHEL_RESTORE_TARGET, params.TOKEN, params.ENABLE_LOG, params.INFOBASE_CREDENTIALS)
                }
                mechelCi.checkpoint('locked') {}
            } }
        }
        stage('Сборка файлов CF и CFE') {
            when { expression { env.MECHEL_BUILD_SELECTION != 'none' } }
            steps {
                script {
                    mechelCi.buildSelectedFiles('из develop')
                }
            }
            post {
                unsuccessful {
                    script {
                        dir('erp-source') {
                            catchError(buildResult: 'FAILURE', catchInterruptions: false, message: 'Ошибка очистки временных баз сборки') {
                                mechelCi.oneScript('Удалить временные базы сборки', env.MECHEL_BUILD_SCRIPT, 'cleanup')
                            }
                        }
                    }
                }
            }
        }
        stage('Подготовка ночной базы') {
            when { expression { env.MECHEL_PREPARE_NIGHTLY == 'true' } }
            options { timeout(time: 165, unit: 'MINUTES') }
            stages {
                stage('Создание пользователей Разработчик и Аналитик') {
                    when { expression { params.NEED_FIRST_MAINTENCE } }
                    steps { script {
                        mechelCi.checkpoint('users') { dir(env.MECHEL_RUN_DIR) {
                            mechelCi.enterprise('run', 'Выполнить fm_develop.epf', 'fm-develop.log', params.ENTERPRISE_PASSWORD)
                        } }
                    } }
                }
                stage('Загрузка и применение основной конфигурации') {
                    when { expression { env.MECHEL_INSTALL_SELECTION in ['cf', 'both'] } }
                    steps { script {
                        mechelCi.checkpoint('apply-cf') { dir(env.MECHEL_RUN_DIR) {
                            mechelCi.enterprise('apply-cf', 'Загрузить и применить 1Cv8.cf', 'apply-cf.log', params.ENTERPRISE_PASSWORD)
                        } }
                    } }
                }
                stage('Загрузка и проверка расширения Mechel') {
                    when { expression { env.MECHEL_INSTALL_SELECTION in ['cfe', 'both'] } }
                    steps { script { mechelCi.applyMechel(params.ENTERPRISE_PASSWORD, true) } }
                }
                stage('Установка Infostart Toolkit') {
                    when { expression { params.SETUP_TOOLKIT } }
                    steps { script {
                        mechelCi.checkpoint('toolkit') { dir(env.MECHEL_RUN_DIR) {
                            mechelCi.enterprise('install-toolkit', 'Проверить наличие и установить Toolkit', 'install-toolkit.log', params.ENTERPRISE_PASSWORD)
                        } }
                    } }
                }
                stage('Установка YAxUnit') {
                    when { expression { params.INSTALL_YAXUNIT } }
                    steps { script {
                        mechelCi.checkpoint('yaxunit') { dir(env.MECHEL_RUN_DIR) {
                            mechelCi.enterprise('install-yaxunit', 'Проверить и установить YAxUnit', 'install-yaxunit.log', params.ENTERPRISE_PASSWORD)
                        } }
                    } }
                }
                stage('Установка дополнительного расширения') {
                    when { expression { params.INSTALL_EXTRA_EXTENSION } }
                    steps { script {
                        mechelCi.checkpoint('extension') { dir(env.MECHEL_RUN_DIR) {
                            mechelCi.enterprise('install-extension', 'Установить дополнительное расширение', 'install-extension.log', params.ENTERPRISE_PASSWORD)
                        } }
                    } }
                }
                stage('Монопольное обновление ERP') {
                    when { expression { env.MECHEL_RUN_UPDATE == 'true' } }
                    steps { script {
                        mechelCi.checkpoint('update') { dir(env.MECHEL_RUN_DIR) {
                            mechelCi.enterprise('update', 'Запустить монопольное обновление', 'update-erp.log', params.ENTERPRISE_PASSWORD)
                        } }
                    } }
                }
                stage('Назначение прав Infostart Toolkit') {
                    when { expression { params.SETUP_TOOLKIT } }
                    steps { script {
                        mechelCi.checkpoint('toolkit-roles') { dir(env.MECHEL_RUN_DIR) {
                            mechelCi.enterprise('toolkit-roles', 'Назначить роль Toolkit', 'toolkit-roles.log', params.ENTERPRISE_PASSWORD)
                        } }
                    } }
                }
                stage('Дымовые тесты ERP') {
                    when { expression { env.MECHEL_RUN_SMOKE == 'true' } }
                    steps { script {
                        mechelCi.checkpoint('smoke') { dir(env.MECHEL_RUN_DIR) {
                            mechelCi.enterprise('smoke', 'Проверить ERP через YAxUnit', 'smoke.log', params.ENTERPRISE_PASSWORD)
                        } }
                    } }
                }
                stage('Синтаксическая проверка') {
                    when { expression { params.START_SYNTAX_CHECK && env.MECHEL_INSTALL_SELECTION != 'none' } }
                    steps { script {
                        if (env.MECHEL_INSTALL_SELECTION in ['cf', 'both']) {
                            mechelCi.checkpoint('syntax') { dir(env.MECHEL_RUN_DIR) { mechelCi.enterprise('syntax', 'Проверить основную конфигурацию', 'syntax.log', params.ENTERPRISE_PASSWORD) } }
                        }
                        if (env.MECHEL_INSTALL_SELECTION in ['cfe', 'both']) {
                            mechelCi.checkpoint('syntax-cfe') { dir(env.MECHEL_RUN_DIR) { mechelCi.enterprise('syntax-cfe', 'Проверить расширение Mechel', 'syntax-mechel.log', params.ENTERPRISE_PASSWORD) } }
                        }
                    } }
                }
            }
        }
        stage('Публикация комплекта develop') {
            options { timeout(time: 4, unit: 'HOURS') }
            steps {
                script {
                    if (env.MECHEL_BUILD_SELECTION != 'none') {
                        def publishedFile = "${env.MECHEL_RUN_DIR}/published-id.txt"
                        if (!fileExists(publishedFile)) {
                            def policy = (['mt'] + (params.UPDATE_DRAFT ? settings.drafts.collect { it.id } : [])).join(',')
                            dir(env.MECHEL_RUN_DIR) {
                                withEnv(["MECHEL_BUNDLE_POLICY=${policy}"]) {
                                    mechelCi.oneScript('Опубликовать комплект этой сборки и файлы для разработчиков', env.MECHEL_PREPARE_SCRIPT, 'publish')
                                }
                            }
                            writeFile file: publishedFile, text: env.MECHEL_ARTIFACT_ID, encoding: 'UTF-8'
                        }
                        env.MECHEL_ARTIFACT_ID = readFile(file: publishedFile, encoding: 'UTF-8').trim()
                    }
                    dir(env.MECHEL_RUN_DIR) {
                        writeJSON file: 'nightly-build.json', json: [
                            version: 2, job: env.JOB_NAME, build: env.BUILD_NUMBER, commit: env.MECHEL_ERP_COMMIT ?: '',
                            mtTarget: settings.nightly.mtTarget, drafts: settings.drafts,
                            bundle: env.MECHEL_BUILD_SELECTION == 'none' ? '' : env.MECHEL_ARTIFACT_ID,
                            selection: env.MECHEL_BUILD_SELECTION, updateDraft: params.UPDATE_DRAFT,
                            draftMaintenance: params.DRAFT_FIRST_MAINTENANCE, detailed: params.ENABLE_LOG
                        ]
                    }
                    mechelCi.archiveNightlyManifest()
                }
            }
        }
        stage('Завершение ночной сборки') {
            steps { script {
                mechelCi.checkpoint('ready-to-unlock') {}
                if (mechelCi.checkpointDone('locked')) {
                    mechelCi.lock('unlock-with-jobs', env.MECHEL_RESTORE_TARGET, params.TOKEN, params.ENABLE_LOG, params.INFOBASE_CREDENTIALS)
                }
                mechelCi.checkpoint('complete') {}
            } }
        }
    }
    post {
        unsuccessful {
            script {
                if (env.MECHEL_KEEP_BUILD_FILES == 'true') {
                    mechelCi.info("Для продолжения укажите RESUME_BUILD=${env.MECHEL_LOCK_BUILD_NUMBER} на том же агенте.")
                }
            }
        }
        cleanup {
            script { mechelCi.finishNightly() }
        }
    }
}
