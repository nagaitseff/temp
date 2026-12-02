@Library('1c-utils') _

pipeline {
    agent { label params.LABEL }
    options {
        skipDefaultCheckout()
        disableConcurrentBuilds()
        disableRestartFromStage()
    }
    parameters {
        string(name: 'LABEL', defaultValue: 'erp_325', description: 'Метка Windows-агента Jenkins.')
        string(name: 'SOURCE_BUILD', defaultValue: '', description: 'Номер сборки 03_erp_trigger_release_drafts. При автоматическом запуске берется вызвавшая сборка.')
        choice(name: 'BASE_NAME', choices: ['none', 'ERP_YKUZ_RELEASE_DRAFT', 'ERP_KGOK_RELEASE_DRAFT', 'ERP_YU_RELEASE_DRAFT'],
            description: 'Драфт-база для обновления.')
        booleanParam(name: 'LOAD_CF', defaultValue: false, description: 'Загрузить основную конфигурацию из комплекта.')
        booleanParam(name: 'LOAD_EXT', defaultValue: false, description: 'Загрузить и проверить Mechel.cfe из комплекта.')
        booleanParam(name: 'START_UPDATE', defaultValue: true, description: 'После загрузки выполнить монопольное обновление.')
        booleanParam(name: 'NEED_FIRST_MAINTENCE', defaultValue: false, description: 'Создать пользователей Разработчик и Аналитик через fm_draft.epf из api/plugins.')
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
                    def ports = [ERP_YKUZ_RELEASE_DRAFT: '2541', ERP_KGOK_RELEASE_DRAFT: '8541', ERP_YU_RELEASE_DRAFT: '7541']
                    def port = ports[params.BASE_NAME]
                    if (!port) {
                        error('Выберите драфт-базу в BASE_NAME.')
                    }
                    def target = "UKM-SAPP123:${port}|${params.BASE_NAME}"
                    mechelCi.nightlyWorkspace(target, params.ENABLE_LOG)
                    dir(env.MECHEL_RUN_DIR) {
                        def bundle = mechelCi.readNightlyManifest('03_erp_trigger_release_drafts', params.SOURCE_BUILD)
                        env.MECHEL_ARTIFACT_ID = bundle.bundle
                        env.MECHEL_LOG_LEVEL = params.ENABLE_LOG || bundle.detailed ? 'DEBUG' : 'INFO'
                        if ((params.LOAD_CF && !(bundle.selection in ['cf', 'both']))
                            || (params.LOAD_EXT && !(bundle.selection in ['cfe', 'both']))) {
                            error('В комплекте выбранной сборки отсутствует запрошенная CF или CFE.')
                        }
                        env.MECHEL_BUILD_SELECTION = mechelCi.fileSelection(params.LOAD_CF, params.LOAD_EXT)
                        env.MECHEL_BUNDLE_EXPECTED_SELECTION = bundle.selection
                        env.MECHEL_DEVELOP_BUILD = bundle.build
                    }
                    currentBuild.description = "${target}. Комплект develop #${env.MECHEL_DEVELOP_BUILD}"
                }
            }
        }
        stage('Подготовка платформы и файлов') {
            when { expression { env.MECHEL_BUILD_SELECTION != 'none' || params.NEED_FIRST_MAINTENCE } }
            steps {
                script {
                    if (env.MECHEL_BUILD_SELECTION != 'none') {
                        def consumers = [ERP_YKUZ_RELEASE_DRAFT: 'ykuz', ERP_KGOK_RELEASE_DRAFT: 'kgok', ERP_YU_RELEASE_DRAFT: 'yu']
                        mechelCi.startBundleUse(consumers[params.BASE_NAME], env.MECHEL_BUILD_SELECTION == env.MECHEL_BUNDLE_EXPECTED_SELECTION)
                    }
                    mechelCi.planNightly()
                    dir(env.MECHEL_RUN_DIR) {
                        if (env.MECHEL_BUILD_SELECTION != 'none') {
                            mechelCi.oneScript('Скопировать выбранные файлы комплекта', env.MECHEL_PREPARE_SCRIPT, 'fetch')
                        }
                        env.MECHEL_EPF_FILE = params.NEED_FIRST_MAINTENCE ? "${env.MECHEL_PLUGINS_DIR}\\fm_draft.epf" : ''
                        mechelCi.checkNightlyFiles(params.START_UPDATE && env.MECHEL_BUILD_SELECTION != 'none', env.MECHEL_EPF_FILE)
                        mechelCi.enterprise('check-login', 'Проверить параметры входа DataExchange', 'check-login.log', params.ENTERPRISE_PASSWORD)
                    }
                }
            }
        }
        stage('Обновление базы из комплекта develop') {
            when { expression { env.MECHEL_BUILD_SELECTION != 'none' || params.NEED_FIRST_MAINTENCE } }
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
                    when { expression { params.START_UPDATE && env.MECHEL_BUILD_SELECTION != 'none' } }
                    steps { dir(env.MECHEL_RUN_DIR) { script {
                        mechelCi.enterprise('update', 'Запустить монопольное обновление', 'update-erp.log', params.ENTERPRISE_PASSWORD)
                    } } }
                }
                stage('Первоначальная настройка драфт-базы') {
                    when { expression { params.NEED_FIRST_MAINTENCE } }
                    steps { dir(env.MECHEL_RUN_DIR) { script {
                        mechelCi.enterprise('run', 'Выполнить fm_draft.epf', 'fm-draft.log', params.ENTERPRISE_PASSWORD)
                    } } }
                }
                stage('Снятие блокировки базы') {
                    steps { script {
                        mechelCi.lock('unlock-with-jobs', env.MECHEL_RESTORE_TARGET, params.TOKEN, env.MECHEL_LOG_LEVEL == 'DEBUG')
                    } }
                }
            }
        }
    }
    post {
        cleanup {
            script { mechelCi.finishNightly(params.TOKEN, env.MECHEL_LOG_LEVEL == 'DEBUG', 'unlock-with-jobs') }
        }
    }
}
