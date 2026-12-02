@Library('1c-utils') _

def configuredTarget = 'UKM-SAPP124:6541|ERP_UNION_NIGHTLY'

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
        copyArtifactPermission('02_erp_mt_develop_update')
    }
    parameters {
        string(name: 'LABEL', defaultValue: 'erp_nightly', description: 'Метка Windows-агента Jenkins.')
        string(name: 'CHECK_TIME', defaultValue: '24 hours ago', description: 'Период дополнительной проверки изменений, например 24 hours ago.')
        booleanParam(name: 'FORCE_BUILD', defaultValue: false, description: 'Собрать выбранные CF и CFE при отсутствии изменений.')
        booleanParam(name: 'CREATE_CF', defaultValue: true, description: 'Собирать основную конфигурацию при изменениях src/cf.')
        booleanParam(name: 'CREATE_EXT', defaultValue: true, description: 'Собирать Mechel при изменениях src/cfe/Mechel.')
        booleanParam(name: 'LOAD_CF', defaultValue: true, description: 'Применить собранную CF в ERP_UNION_NIGHTLY.')
        booleanParam(name: 'LOAD_EXT', defaultValue: true, description: 'Проверить применимость и установить собранное расширение.')
        booleanParam(name: 'START_UPDATE', defaultValue: true, description: 'После установки выполнить монопольное обновление.')
        booleanParam(name: 'NEED_FIRST_MAINTENCE', defaultValue: false, description: 'Выполнить tools/OS/fm_develop.epf в ночной базе.')
        booleanParam(name: 'START_SMOKE_TESTS', defaultValue: true, description: 'После установки выполнить YAxUnit с yaxunit_smoke.json из develop.')
        booleanParam(name: 'START_SYNTAX_CHECK', defaultValue: false, description: 'После установки выполнить синтаксическую проверку.')
        booleanParam(name: 'UPDATE_DRAFT', defaultValue: true, description: 'Разрешить дальнейшее обновление драфт-баз.')
        booleanParam(name: 'DRAFT_FIRST_MAINTENANCE', defaultValue: false, description: 'Выполнить fm_release_draft.epf в каждой драфт-базе.')
        booleanParam(name: 'ENABLE_LOG', defaultValue: false, description: 'Подробный журнал Mechel уровня DEBUG.')
        credentials(name: 'TOKEN', credentialType: 'org.jenkinsci.plugins.plaincredentials.impl.StringCredentialsImpl',
            defaultValue: 'erp-restore-api-token', required: true, description: 'Токен оркестратора.')
        credentials(name: 'ENTERPRISE_PASSWORD', credentialType: 'org.jenkinsci.plugins.plaincredentials.impl.StringCredentialsImpl',
            defaultValue: 'erp-dataexchange-password', required: true, description: 'Действующий пароль DataExchange в ночной базе.')
    }
    stages {
        stage('Обновление репозитория develop') {
            steps {
                script {
                    mechelCi.nightlyWorkspace(configuredTarget, params.ENABLE_LOG)
                    def lookback = params.CHECK_TIME.trim().replaceAll(/^"|"$/, '')
                    if (!(lookback ==~ /[1-9][0-9]{0,3} (hours?|days?|weeks?) ago/)) {
                        error('CHECK_TIME должен быть в формате 24 hours ago, 2 days ago или 1 week ago.')
                    }
                    dir('erp-source') {
                        def checkoutResult = checkout([$class: 'GitSCM', branches: [[name: '*/develop']],
                            extensions: [[$class: 'CloneOption', timeout: 90], [$class: 'CheckoutOption', timeout: 90]],
                            userRemoteConfigs: [[url: 'http://UKM-SAPP115/mechel/erp.git', credentialsId: 'JenkinsReader']]])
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
                        env.MECHEL_EPF_FILE = pwd() + '/tools/OS/fm_develop.epf'
                        def draftEpf = pwd() + '/tools/OS/fm_release_draft.epf'
                        env.MECHEL_DRAFT_EPF_SOURCE = fileExists(draftEpf) ? draftEpf : ''
                        if (params.DRAFT_FIRST_MAINTENANCE && params.UPDATE_DRAFT && env.MECHEL_BUILD_SELECTION != 'none'
                            && !env.MECHEL_DRAFT_EPF_SOURCE) {
                            error("В develop отсутствует ${draftEpf}.")
                        }
                    }
                    mechelCi.info("Коммит ${env.MECHEL_ERP_COMMIT}. Сборка ${env.MECHEL_BUILD_SELECTION}, установка ${env.MECHEL_INSTALL_SELECTION}.")
                }
            }
        }
        stage('Проверка платформы и файлов на агенте') {
            when { expression { env.MECHEL_BUILD_SELECTION != 'none' || params.NEED_FIRST_MAINTENCE } }
            steps {
                script {
                    env.MECHEL_ARTIFACT_ID = mechelCi.planNightly(env.MECHEL_BUILD_SELECTION != 'none')
                    if (env.MECHEL_INSTALL_SELECTION != 'none' || params.NEED_FIRST_MAINTENCE) {
                        mechelCi.checkNightlyFiles(params.START_UPDATE && env.MECHEL_INSTALL_SELECTION != 'none',
                            params.NEED_FIRST_MAINTENCE ? env.MECHEL_EPF_FILE : '')
                        if (params.START_SMOKE_TESTS && env.MECHEL_INSTALL_SELECTION != 'none' && !fileExists(env.MECHEL_SMOKE_CONFIG)) {
                            error("Не найден файл плана дымовых тестов ${env.MECHEL_SMOKE_CONFIG}.")
                        }
                        dir(env.MECHEL_RUN_DIR) {
                            mechelCi.enterprise('check-login', 'Проверить параметры входа DataExchange', 'check-login.log', params.ENTERPRISE_PASSWORD)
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
        stage('Подготовка ERP_UNION_NIGHTLY') {
            when { expression { env.MECHEL_INSTALL_SELECTION != 'none' || params.NEED_FIRST_MAINTENCE } }
            options { timeout(time: 165, unit: 'MINUTES') }
            stages {
                stage('Блокировка ночной базы и завершение сеансов') {
                    steps { script { mechelCi.lock('lock-and-kick', env.MECHEL_RESTORE_TARGET, params.TOKEN, params.ENABLE_LOG) } }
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
                stage('Монопольное обновление ERP') {
                    when { expression { params.START_UPDATE && env.MECHEL_INSTALL_SELECTION != 'none' } }
                    steps { dir(env.MECHEL_RUN_DIR) { script {
                        mechelCi.enterprise('update', 'Запустить монопольное обновление', 'update-erp.log', params.ENTERPRISE_PASSWORD)
                    } } }
                }
                stage('Первоначальная настройка ночной базы') {
                    when { expression { params.NEED_FIRST_MAINTENCE } }
                    steps { dir(env.MECHEL_RUN_DIR) { script {
                        mechelCi.enterprise('run', 'Выполнить fm_develop.epf', 'fm-develop.log', params.ENTERPRISE_PASSWORD)
                    } } }
                }
                stage('Дымовые тесты ERP') {
                    when { expression { params.START_SMOKE_TESTS && env.MECHEL_INSTALL_SELECTION != 'none' } }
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
            steps {
                script {
                    dir(env.MECHEL_RUN_DIR) {
                        if (env.MECHEL_BUILD_SELECTION != 'none') {
                            mechelCi.oneScript('Опубликовать комплект этой сборки', env.MECHEL_PREPARE_SCRIPT, 'publish')
                        }
                        writeJSON file: 'nightly-build.json', json: [
                            version: 1, job: env.JOB_NAME, build: env.BUILD_NUMBER, commit: env.MECHEL_ERP_COMMIT,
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
