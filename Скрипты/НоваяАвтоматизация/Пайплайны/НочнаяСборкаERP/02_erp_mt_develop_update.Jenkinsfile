@Library('1c-utils') _

pipeline {
    agent { label params.LABEL }
    options {
        skipDefaultCheckout()
        disableConcurrentBuilds()
        disableRestartFromStage()
    }
    triggers {
        upstream(upstreamProjects: '01_erp_develop_build', threshold: hudson.model.Result.SUCCESS)
    }
    parameters {
        string(name: 'LABEL', defaultValue: 'erp_nightly', description: 'Метка Windows-агента Jenkins.')
        string(name: 'SOURCE_BUILD', defaultValue: '', description: 'Номер сборки 01_erp_develop_build. При автоматическом запуске берется вызвавшая сборка.')
        booleanParam(name: 'ENABLE_LOG', defaultValue: false, description: 'Подробный журнал Mechel уровня DEBUG.')
        credentials(name: 'TOKEN', credentialType: 'org.jenkinsci.plugins.plaincredentials.impl.StringCredentialsImpl',
            defaultValue: 'erp-restore-api-token', required: true, description: 'Токен оркестратора.')
        credentials(name: 'ENTERPRISE_PASSWORD', credentialType: 'org.jenkinsci.plugins.plaincredentials.impl.StringCredentialsImpl',
            defaultValue: 'erp-dataexchange-password', required: true, description: 'Действующий пароль DataExchange в выбранной базе.')
    }
    stages {
        stage('Получение манифеста сборки develop') {
            steps {
                script {
                    def target = mechelCi.loadSettings().nightly.mtTarget
                    mechelCi.nightlyWorkspace(target, params.ENABLE_LOG)
                    dir(env.MECHEL_RUN_DIR) {
                        def bundle = mechelCi.readNightlyManifest('01_erp_develop_build', params.SOURCE_BUILD)
                        if (bundle.version == 2 && bundle.mtTarget != target) {
                            error('Адрес базы МТ изменился после публикации комплекта. Выберите новый комплект.')
                        }
                        env.MECHEL_ARTIFACT_ID = bundle.bundle
                        env.MECHEL_LOG_LEVEL = params.ENABLE_LOG || bundle.detailed ? 'DEBUG' : 'INFO'
                        env.MECHEL_BUILD_SELECTION = bundle.selection
                        env.MECHEL_DEVELOP_BUILD = bundle.build
                    }
                    currentBuild.description = "${target}. Комплект develop #${env.MECHEL_DEVELOP_BUILD}"
                }
            }
        }
        stage('Подготовка платформы и файлов') {
            when { expression { env.MECHEL_BUILD_SELECTION != 'none' } }
            steps {
                script {
                    mechelCi.startBundleUse('mt')
                    mechelCi.planNightly()
                    dir(env.MECHEL_RUN_DIR) {
                        mechelCi.oneScript('Скопировать выбранные файлы комплекта', env.MECHEL_PREPARE_SCRIPT, 'fetch')
                        mechelCi.checkNightlyFiles(true)
                        mechelCi.enterprise('check-login', 'Проверить параметры входа DataExchange', 'check-login.log', params.ENTERPRISE_PASSWORD)
                    }
                }
            }
        }
        stage('Обновление базы из комплекта develop') {
            when { expression { env.MECHEL_BUILD_SELECTION != 'none' } }
            options { timeout(time: 165, unit: 'MINUTES') }
            stages {
                stage('Блокировка базы и завершение сеансов') {
                    steps { script {
                        mechelCi.lock('lock-and-kick', env.MECHEL_RESTORE_TARGET, params.TOKEN, env.MECHEL_LOG_LEVEL == 'DEBUG')
                    } }
                }
                stage('Загрузка и применение основной конфигурации') {
                    when { expression { env.MECHEL_BUILD_SELECTION in ['cf', 'both'] } }
                    steps { dir(env.MECHEL_RUN_DIR) { script {
                        mechelCi.enterprise('apply-cf', 'Загрузить и применить 1Cv8.cf', 'apply-cf.log', params.ENTERPRISE_PASSWORD)
                    } } }
                }
                stage('Загрузка и проверка расширения Mechel') {
                    when { expression { env.MECHEL_BUILD_SELECTION in ['cfe', 'both'] } }
                    steps { dir(env.MECHEL_RUN_DIR) { script { mechelCi.applyMechel(params.ENTERPRISE_PASSWORD) } } }
                }
                stage('Монопольное обновление ERP') {
                    steps { dir(env.MECHEL_RUN_DIR) { script {
                        mechelCi.enterprise('update', 'Запустить монопольное обновление', 'update-erp.log', params.ENTERPRISE_PASSWORD)
                    } } }
                }
                stage('Снятие блокировки базы') {
                    steps { script {
                        mechelCi.lock('unlock', env.MECHEL_RESTORE_TARGET, params.TOKEN, env.MECHEL_LOG_LEVEL == 'DEBUG')
                    } }
                }
            }
        }
    }
    post {
        cleanup {
            script { mechelCi.finishNightly(params.TOKEN, env.MECHEL_LOG_LEVEL == 'DEBUG', 'unlock') }
        }
    }
}
