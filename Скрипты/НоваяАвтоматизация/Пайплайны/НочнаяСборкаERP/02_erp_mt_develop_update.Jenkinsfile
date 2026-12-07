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
        string(name: 'RESUME_BUILD', defaultValue: '', description: 'Номер исходной незавершенной сборки 02. Повторите ее параметры на том же агенте.')
        booleanParam(name: 'ENABLE_LOG', defaultValue: false, description: 'Подробный журнал Mechel уровня DEBUG.')
        credentials(name: 'INFOBASE_CREDENTIALS',
            credentialType: 'com.cloudbees.plugins.credentials.impl.UsernamePasswordCredentialsImpl',
            defaultValue: '', required: false,
            description: 'Необязательно. Учетная запись управления ИБ для оркестратора, если она не настроена на сервере. При восстановлении используйте учетную запись, пароль которой не меняется заявкой.')
        credentials(name: 'TOKEN', credentialType: 'org.jenkinsci.plugins.plaincredentials.impl.StringCredentialsImpl',
            defaultValue: 'erp-restore-api-token', required: true, description: 'Токен оркестратора.')
        credentials(name: 'ENTERPRISE_PASSWORD', credentialType: 'org.jenkinsci.plugins.plaincredentials.impl.StringCredentialsImpl',
            defaultValue: 'erp-dataexchange-password', required: true, description: 'Действующий пароль DataExchange в выбранной базе.')
    }
    stages {
        stage('Получение манифеста сборки develop') {
            steps {
                script {
                    def settings = mechelCi.loadSettings()
                    def target = settings.nightly.mtTarget
                    mechelCi.nightlyWorkspace(target, params.ENABLE_LOG)
                    def plan = [target: target, source: params.SOURCE_BUILD?.trim() ?: '',
                        version: settings.platformVersion, artifactsRoot: settings.artifactsRoot]
                    env.MECHEL_RUN_DIR = mechelCi.openCheckpoint('mechel-mt', params.RESUME_BUILD, plan)
                    env.MECHEL_KEEP_BUILD_FILES = 'true'
                    def useLocal = mechelCi.checkpointDone('manifest')
                    dir(env.MECHEL_RUN_DIR) {
                        env.MECHEL_CONFIG_DIR = pwd()
                        def bundle = mechelCi.readNightlyManifest('01_erp_develop_build', params.SOURCE_BUILD, useLocal)
                        if (bundle.version == 2 && bundle.mtTarget != target) {
                            error('Адрес базы МТ изменился после публикации комплекта. Выберите новый комплект.')
                        }
                        env.MECHEL_ARTIFACT_ID = bundle.bundle
                        env.MECHEL_LOG_LEVEL = params.ENABLE_LOG || bundle.detailed ? 'DEBUG' : 'INFO'
                        env.MECHEL_BUILD_SELECTION = bundle.selection
                        env.MECHEL_DEVELOP_BUILD = bundle.build
                    }
                    mechelCi.checkpoint('manifest') {}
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
                    mechelCi.checkpoint('fetched') { dir(env.MECHEL_RUN_DIR) {
                        mechelCi.oneScript('Скопировать выбранные файлы комплекта', env.MECHEL_PREPARE_SCRIPT, 'fetch')
                    } }
                    mechelCi.checkSelectedFiles()
                    dir(env.MECHEL_RUN_DIR) {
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
                    when { expression { !mechelCi.checkpointDone('ready-to-unlock') } }
                    steps { script {
                        withEnv(["MECHEL_REQUIRE_OWN_LOCK=${mechelCi.checkpointDone('locked')}"]) {
                            mechelCi.lock('lock-and-kick', env.MECHEL_RESTORE_TARGET, params.TOKEN, env.MECHEL_LOG_LEVEL == 'DEBUG', params.INFOBASE_CREDENTIALS)
                        }
                        mechelCi.checkpoint('locked') {}
                    } }
                }
                stage('Загрузка и применение основной конфигурации') {
                    when { expression { env.MECHEL_BUILD_SELECTION in ['cf', 'both'] } }
                    steps { script {
                        mechelCi.checkpoint('apply-cf') { dir(env.MECHEL_RUN_DIR) {
                            mechelCi.enterprise('apply-cf', 'Загрузить и применить 1Cv8.cf', 'apply-cf.log', params.ENTERPRISE_PASSWORD)
                        } }
                    } }
                }
                stage('Загрузка и проверка расширения Mechel') {
                    when { expression { env.MECHEL_BUILD_SELECTION in ['cfe', 'both'] } }
                    steps { script { mechelCi.applyMechel(params.ENTERPRISE_PASSWORD, true) } }
                }
                stage('Монопольное обновление ERP') {
                    steps { script {
                        mechelCi.checkpoint('update') { dir(env.MECHEL_RUN_DIR) {
                            mechelCi.enterprise('update', 'Запустить монопольное обновление', 'update-erp.log', params.ENTERPRISE_PASSWORD)
                        } }
                    } }
                }
                stage('Снятие блокировки базы') {
                    steps { script {
                        mechelCi.checkpoint('ready-to-unlock') {}
                        mechelCi.lock('unlock', env.MECHEL_RESTORE_TARGET, params.TOKEN, env.MECHEL_LOG_LEVEL == 'DEBUG', params.INFOBASE_CREDENTIALS)
                        mechelCi.checkpoint('complete') {}
                    } }
                }
            }
        }
    }
    post {
        success {
            script {
                if (env.MECHEL_BUILD_SELECTION == 'none') {
                    mechelCi.checkpoint('complete') {}
                }
            }
        }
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
