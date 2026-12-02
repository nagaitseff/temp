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
        copyArtifactPermission('02_erp_mt_develop_update,03_erp_trigger_release_drafts')
    }
    parameters {
        string(name: 'LABEL', defaultValue: 'erp_nightly', description: 'Метка Windows-агента Jenkins.')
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
        booleanParam(name: 'START_UPDATE', defaultValue: true, description: 'Выполнить монопольное обновление после установок. Если сборка CF/CFE выключена, можно запустить отдельно.')
        booleanParam(name: 'START_SMOKE_TESTS', defaultValue: true, description: 'После установки выполнить YAxUnit с yaxunit_smoke.json из develop.')
        booleanParam(name: 'START_SYNTAX_CHECK', defaultValue: false, description: 'После установки выполнить синтаксическую проверку.')
        booleanParam(name: 'UPDATE_DRAFT', defaultValue: true, description: 'Разрешить дальнейшее обновление драфт-баз.')
        booleanParam(name: 'DRAFT_FIRST_MAINTENANCE', defaultValue: false, description: 'Выполнить fm_draft.epf из api/plugins в каждой драфт-базе при ее обновлении.')
        booleanParam(name: 'ENABLE_LOG', defaultValue: false, description: 'Подробный журнал Mechel уровня DEBUG.')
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
                        env.MECHEL_SMOKE_CONFIG = pwd() + '/yaxunit_smoke.json'
                    }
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
        stage('Сборка файлов CF и CFE') {
            when { expression { env.MECHEL_BUILD_SELECTION != 'none' } }
            steps {
                script {
                    dir('erp-source') {
                        mechelCi.oneScript('Собрать выбранные файлы из develop', env.MECHEL_BUILD_SCRIPT, 'build')
                    }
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
        stage('Восстановление ночной базы') {
            when { expression { params.RESTORE_COPY } }
            options { timeout(time: 125, unit: 'MINUTES') }
            steps { dir(env.MECHEL_RUN_DIR) { script {
                mechelCi.restoreNightly(settings.nightly.restoreSource, params.TOKEN, params.ENTERPRISE_PASSWORD)
            } } }
        }
        stage('Подготовка ночной базы') {
            when { expression { env.MECHEL_PREPARE_NIGHTLY == 'true' } }
            options { timeout(time: 165, unit: 'MINUTES') }
            stages {
                stage('Блокировка ночной базы и завершение сеансов') {
                    steps { script { mechelCi.lock('lock-and-kick', env.MECHEL_RESTORE_TARGET, params.TOKEN, params.ENABLE_LOG) } }
                }
                stage('Создание пользователей Разработчик и Аналитик') {
                    when { expression { params.NEED_FIRST_MAINTENCE } }
                    steps { dir(env.MECHEL_RUN_DIR) { script {
                        mechelCi.enterprise('run', 'Выполнить fm_develop.epf', 'fm-develop.log', params.ENTERPRISE_PASSWORD)
                    } } }
                }
                stage('Загрузка и применение основной конфигурации') {
                    when { expression { env.MECHEL_INSTALL_SELECTION in ['cf', 'both'] } }
                    steps { dir(env.MECHEL_RUN_DIR) { script {
                        mechelCi.enterprise('apply-cf', 'Загрузить и применить 1Cv8.cf', 'apply-cf.log', params.ENTERPRISE_PASSWORD)
                    } } }
                }
                stage('Загрузка и проверка расширения Mechel') {
                    when { expression { env.MECHEL_INSTALL_SELECTION in ['cfe', 'both'] } }
                    steps { dir(env.MECHEL_RUN_DIR) { script { mechelCi.applyMechel(params.ENTERPRISE_PASSWORD) } } }
                }
                stage('Установка Infostart Toolkit') {
                    when { expression { params.SETUP_TOOLKIT } }
                    steps { dir(env.MECHEL_RUN_DIR) { script {
                        mechelCi.enterprise('install-toolkit', 'Проверить наличие и установить Toolkit', 'install-toolkit.log', params.ENTERPRISE_PASSWORD)
                    } } }
                }
                stage('Установка YAxUnit') {
                    when { expression { params.INSTALL_YAXUNIT } }
                    steps { dir(env.MECHEL_RUN_DIR) { script {
                        mechelCi.enterprise('install-yaxunit', 'Проверить и установить YAxUnit', 'install-yaxunit.log', params.ENTERPRISE_PASSWORD)
                    } } }
                }
                stage('Установка дополнительного расширения') {
                    when { expression { params.INSTALL_EXTRA_EXTENSION } }
                    steps { dir(env.MECHEL_RUN_DIR) { script {
                        mechelCi.enterprise('install-extension', 'Проверить и установить дополнительное расширение', 'install-extension.log', params.ENTERPRISE_PASSWORD)
                    } } }
                }
                stage('Монопольное обновление ERP') {
                    when { expression { env.MECHEL_RUN_UPDATE == 'true' } }
                    steps { dir(env.MECHEL_RUN_DIR) { script {
                        mechelCi.enterprise('update', 'Запустить монопольное обновление', 'update-erp.log', params.ENTERPRISE_PASSWORD)
                    } } }
                }
                stage('Назначение прав Infostart Toolkit') {
                    when { expression { params.SETUP_TOOLKIT } }
                    steps { dir(env.MECHEL_RUN_DIR) { script {
                        mechelCi.enterprise('toolkit-roles', 'Назначить роль Toolkit', 'toolkit-roles.log', params.ENTERPRISE_PASSWORD)
                    } } }
                }
                stage('Дымовые тесты ERP') {
                    when { expression { env.MECHEL_RUN_SMOKE == 'true' } }
                    steps { dir(env.MECHEL_RUN_DIR) { script {
                        mechelCi.enterprise('smoke', 'Проверить ERP через YAxUnit', 'smoke.log', params.ENTERPRISE_PASSWORD)
                    } } }
                }
                stage('Синтаксическая проверка') {
                    when { expression { params.START_SYNTAX_CHECK && env.MECHEL_INSTALL_SELECTION != 'none' } }
                    steps { dir(env.MECHEL_RUN_DIR) { script {
                        if (env.MECHEL_INSTALL_SELECTION in ['cf', 'both']) {
                            mechelCi.enterprise('syntax', 'Проверить основную конфигурацию', 'syntax.log', params.ENTERPRISE_PASSWORD)
                        }
                        if (env.MECHEL_INSTALL_SELECTION in ['cfe', 'both']) {
                            mechelCi.enterprise('syntax-cfe', 'Проверить расширение Mechel', 'syntax-mechel.log', params.ENTERPRISE_PASSWORD)
                        }
                    } } }
                }
                stage('Снятие блокировки ночной базы') {
                    steps { script { mechelCi.lock('unlock-with-jobs', env.MECHEL_RESTORE_TARGET, params.TOKEN, params.ENABLE_LOG) } }
                }
            }
        }
        stage('Публикация комплекта develop') {
            options { timeout(time: 4, unit: 'HOURS') }
            steps {
                script {
                    dir(env.MECHEL_RUN_DIR) {
                        if (env.MECHEL_BUILD_SELECTION != 'none') {
                            def policy = (['mt'] + (params.UPDATE_DRAFT ? settings.drafts.collect { it.id } : [])).join(',')
                            withEnv(["MECHEL_BUNDLE_POLICY=${policy}"]) {
                                mechelCi.oneScript('Опубликовать комплект этой сборки и файлы для разработчиков', env.MECHEL_PREPARE_SCRIPT, 'publish')
                            }
                        }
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
    }
    post {
        cleanup {
            script { mechelCi.finishNightly(params.TOKEN, params.ENABLE_LOG, 'unlock-with-jobs') }
        }
    }
}
