@Library('1c-utils') _

// Адрес появится после проверки параметров. Jenkins использует эту карту при входе в этап.
def targetLockOptions = [variable: 'MECHEL_TARGET_LOCK']

String draftWorkspaceName(String baseName) {
    def name = baseName?.trim()?.toUpperCase()
    return name ==~ /[A-Z_][A-Z0-9_]{0,127}/ ? name : 'invalid-parameter'
}

pipeline {
    agent none
    options {
        skipDefaultCheckout()
        disableRestartFromStage()
    }
    parameters {
        string(name: 'LABEL', defaultValue: 'erp_325', description: 'Метка Windows-агента Jenkins.')
        choice(name: 'ARTIFACT_SOURCE', choices: ['dispatcher', 'nightly', 'develop', 'branch'],
            description: 'dispatcher — комплект из 03, nightly — комплект напрямую из 01, develop — готовые файлы из artifactsRoot/develop, branch — самостоятельная сборка из ветки ERP.')
        string(name: 'SOURCE_BUILD', defaultValue: '', description: 'Номер 03 для dispatcher или номер 01 для nightly. При автозапуске dispatcher берет вызвавшую сборку. Для develop и branch оставьте пустым.')
        string(name: 'BRANCH_NAME', defaultValue: 'develop', description: 'Ветка ERP для самостоятельной сборки branch, например hotfix/2.5.27.107.')
        string(name: 'RESUME_BUILD', defaultValue: '', description: 'Номер исходной незавершенной сборки 04. Повторите ее параметры на том же агенте.')
        string(name: 'BASE_NAME', defaultValue: '', description: 'Имя драфт-базы из erp-automation.json. При автозапуске передает джоба 03.')
        booleanParam(name: 'NEED_BACKUP', defaultValue: true, description: 'После блокировки создать бэкап через оркестратор и дождаться готовности файла перед изменениями базы.')
        booleanParam(name: 'LOAD_CF', defaultValue: false, description: 'Загрузить основную конфигурацию из комплекта.')
        booleanParam(name: 'LOAD_EXT', defaultValue: false, description: 'Загрузить и проверить Mechel.cfe из комплекта.')
        booleanParam(name: 'START_UPDATE', defaultValue: true, description: 'После загрузки выполнить монопольное обновление.')
        booleanParam(name: 'NEED_FIRST_MAINTENCE', defaultValue: false, description: 'Создать пользователей Разработчик и Аналитик через fm_draft.epf из api/plugins.')
        booleanParam(name: 'ENABLE_LOG', defaultValue: false, description: 'Подробный журнал Mechel уровня DEBUG.')
        credentials(name: 'TOKEN', credentialType: 'org.jenkinsci.plugins.plaincredentials.impl.StringCredentialsImpl',
            defaultValue: 'erp-restore-api-token', required: true, description: 'Токен оркестратора для блокировки и завершения сеансов. При NEED_BACKUP нужны права на backup/new и backup/status.')
        credentials(name: 'ENTERPRISE_PASSWORD', credentialType: 'org.jenkinsci.plugins.plaincredentials.impl.StringCredentialsImpl',
            defaultValue: 'erp-dataexchange-password', required: true, description: 'Действующий пароль DataExchange в выбранной базе.')
    }
    stages {
        stage('Выполнение сборки драфта') {
            options {
                // Ждем очередь до выделения workspace, чтобы повтор той же базы не получил каталог с суффиксом @2.
                lock(resource: "mechel-draft-workspace-${draftWorkspaceName(params.BASE_NAME)}")
            }
            agent {
                node {
                    label params.LABEL
                    customWorkspace "workspace/${env.JOB_NAME}/draft-workspaces/${draftWorkspaceName(params.BASE_NAME)}"
                }
            }
            stages {
                stage('1/11 Выбор источника файлов драфта') {
                    steps {
                        echo '''Этапы сборки
1/11 Выбор источника файлов драфта
2/11 Подготовка платформы и файлов
3/11 Самостоятельная сборка файлов драфта
4/11 Проверка файлов драфта
5/11 Блокировка драфт-базы и завершение сеансов
6/11 Архивирование драфт-базы
7/11 Загрузка и применение основной конфигурации
8/11 Загрузка и проверка расширения Mechel
9/11 Монопольное обновление ERP
10/11 Первоначальная настройка драфт-базы
11/11 Снятие блокировки базы'''
                        script {
                            def settings = mechelCi.loadSettings()
                            def draft = settings.drafts.find { it.name == draftWorkspaceName(params.BASE_NAME) }
                            if (!draft) {
                                error("Укажите в BASE_NAME одну из настроенных баз. Доступны ${settings.drafts.collect { it.name }.join(', ')}.")
                            }
                            def mode = params.ARTIFACT_SOURCE ?: 'dispatcher'
                            def source = params.SOURCE_BUILD?.trim() ?: ''
                            def branch = params.BRANCH_NAME?.trim() ?: 'develop'
                            if (mode == 'nightly' && !(source ==~ /[1-9][0-9]*/)) {
                                error('Для nightly укажите номер сборки 01 в SOURCE_BUILD.')
                            }
                            if (mode == 'branch' && (source || !mechelCi.isErpBranchNameValid(branch))) {
                                error('Для branch заполните корректный BRANCH_NAME и оставьте SOURCE_BUILD пустым.')
                            }
                            if (mode == 'develop' && source) {
                                error('Для develop оставьте SOURCE_BUILD пустым.')
                            }
                            def selection = mechelCi.fileSelection(params.LOAD_CF == true, params.LOAD_EXT == true)
                            if (selection == 'none' && !params.NEED_FIRST_MAINTENCE) {
                                error('Выберите LOAD_CF, LOAD_EXT или NEED_FIRST_MAINTENCE.')
                            }
                            mechelCi.nightlyWorkspace(draft.address, params.ENABLE_LOG)
                            targetLockOptions.resource = mechelCi.targetResource(env.MECHEL_RESTORE_TARGET)
                            def plan = [target: draft.address, draftId: draft.id, mode: mode, source: source, branch: branch,
                                selection: selection, backup: params.NEED_BACKUP != false, maintenance: params.NEED_FIRST_MAINTENCE == true,
                                update: params.START_UPDATE != false, version: settings.platformVersion,
                                repository: env.MECHEL_GIT_URL, artifactsRoot: settings.artifactsRoot]
                            env.MECHEL_RUN_DIR = mechelCi.openCheckpoint('mechel-draft', params.RESUME_BUILD, plan)
                            dir(env.MECHEL_RUN_DIR) { env.MECHEL_CONFIG_DIR = pwd() }
                            env.MECHEL_KEEP_BUILD_FILES = 'true'
                            env.MECHEL_ARTIFACT_SOURCE = mode
                            env.MECHEL_DRAFT_CONSUMER = draft.id
                            env.MECHEL_DRAFT_BASE_NAME = draft.name
                            env.MECHEL_BUILD_SELECTION = selection
                            if (mode == 'branch') {
                                env.MECHEL_ERP_BRANCH = branch
                                currentBuild.description = "${draft.address}. Сборка из ${branch}"
                            } else if (selection != 'none') {
                                def useLocal = mechelCi.checkpointDone('manifest')
                                dir(env.MECHEL_RUN_DIR) {
                                    def job = mode == 'nightly' ? '01_erp_develop_build' : '03_erp_trigger_release_drafts'
                                    def bundle
                                    if (mode == 'develop' && !useLocal && !fileExists('nightly-build.json')) {
                                        bundle = mechelCi.publishReadyDevelop(settings, [draft.id])
                                        writeJSON file: 'nightly-build.json', json: bundle
                                    } else {
                                        bundle = mechelCi.readNightlyManifest(job, source, useLocal || mode == 'develop')
                                    }
                                    if (bundle.version >= 2 && !bundle.drafts.any { it.id == draft.id && it.address == draft.address }) {
                                        error('Драфт отсутствует в манифесте комплекта или его id либо адрес изменились. Выберите новый комплект или branch.')
                                    }
                                    def available = bundle.draftSelection == 'both' ? 'both' : bundle.selection
                                    if ((params.LOAD_CF && !(available in ['cf', 'both'])) ||
                                        (params.LOAD_EXT && !(available in ['cfe', 'both']))) {
                                        error('В комплекте выбранной сборки отсутствует запрошенная CF или CFE.')
                                    }
                                    env.MECHEL_ARTIFACT_ID = bundle.bundle
                                    env.MECHEL_LOG_LEVEL = params.ENABLE_LOG || bundle.detailed ? 'DEBUG' : 'INFO'
                                    env.MECHEL_BUNDLE_EXPECTED_SELECTION = available
                                    currentBuild.description = mode == 'develop' ? "${draft.address}. Готовые файлы develop" :
                                        "${draft.address}. Комплект develop #${bundle.build}"
                                }
                                mechelCi.checkpoint('manifest') {}
                            }
                        }
                    }
                }
                stage('2/11 Подготовка платформы и файлов') {
                    steps {
                        script {
                            def build = env.MECHEL_ARTIFACT_SOURCE == 'branch' && env.MECHEL_BUILD_SELECTION != 'none'
                            def id = mechelCi.planNightly(build)
                            def legacyCopy = env.MECHEL_ARTIFACT_ID && mechelCi.checkpointDone('fetched')
                            def copyCF = env.MECHEL_ARTIFACT_ID && !legacyCopy && (env.MECHEL_BUILD_SELECTION in ['cf', 'both'])
                            if (build || copyCF) {
                                env.MECHEL_WORK_FILES_ID = id
                                env.MECHEL_FILES_DIR = mechelCi.nightlyFilesDirectory(id, true)
                            }
                            if (env.MECHEL_ARTIFACT_ID) {
                                def completeSelection = env.MECHEL_BUILD_SELECTION == env.MECHEL_BUNDLE_EXPECTED_SELECTION
                                if (!legacyCopy) {
                                    mechelCi.startBundleUse(env.MECHEL_DRAFT_CONSUMER, completeSelection)
                                    mechelCi.oneScript('Проверить файлы драфта в сетевом комплекте', env.MECHEL_PREPARE_SCRIPT, 'check-bundle')
                                    env.MECHEL_CFE_DIR = mechelCi.nightlyFilesDirectory(env.MECHEL_ARTIFACT_ID)
                                    if (copyCF) {
                                        env.MECHEL_DRAFT_CF_NAME = "${env.MECHEL_DRAFT_BASE_NAME}.cf"
                                        withEnv(['MECHEL_BUILD_SELECTION=cf']) {
                                            mechelCi.oneScript('Скопировать CF в сетевую папку под именем драфт-базы', env.MECHEL_PREPARE_SCRIPT, 'fetch')
                                        }
                                    }
                                } else {
                                    mechelCi.fetchNightlyFiles(env.MECHEL_DRAFT_CONSUMER, completeSelection)
                                }
                            }
                            def checkBackup = params.NEED_BACKUP != false && !mechelCi.checkpointDone('backup')
                            dir(env.MECHEL_RUN_DIR) {
                                if (checkBackup) {
                                    mechelCi.archiveDraft('check', params.TOKEN)
                                }
                                env.MECHEL_EPF_FILE = params.NEED_FIRST_MAINTENCE ? env.MECHEL_DRAFT_EPF : ''
                                mechelCi.checkNightlyFiles(params.START_UPDATE && env.MECHEL_BUILD_SELECTION != 'none', env.MECHEL_EPF_FILE)
                                mechelCi.enterprise('check-login', 'Проверить параметры входа DataExchange', 'check-login.log', params.ENTERPRISE_PASSWORD)
                            }
                        }
                    }
                }
                stage('3/11 Самостоятельная сборка файлов драфта') {
                    when { expression { env.MECHEL_ARTIFACT_SOURCE == 'branch' && env.MECHEL_BUILD_SELECTION != 'none' } }
                    steps {
                        script {
                            def commitFile = "${env.MECHEL_RUN_DIR}/erp-commit.txt"
                            def commit = fileExists(commitFile) ? readFile(file: commitFile, encoding: 'UTF-8').trim() : ''
                            if (mechelCi.needsSelectedBuilds()) {
                                def checkedOut = mechelCi.checkoutErp(env.MECHEL_ERP_BRANCH, commit)
                                if (!commit) {
                                    writeFile file: commitFile, text: checkedOut, encoding: 'UTF-8'
                                }
                                mechelCi.buildSelectedFiles("из ${env.MECHEL_ERP_BRANCH}")
                            }
                        }
                    }
                    post {
                        unsuccessful {
                            script {
                                dir('erp-source') {
                                    catchError(buildResult: 'FAILURE', catchInterruptions: false) {
                                        mechelCi.oneScript('Удалить временные базы сборки', env.MECHEL_BUILD_SCRIPT, 'cleanup')
                                    }
                                }
                            }
                        }
                    }
                }
                stage('4/11 Проверка файлов драфта') {
                    steps { script { mechelCi.checkSelectedFiles() } }
                }
                stage('Работа с драфт-базой') {
                    when {
                        beforeOptions true
                        expression { env.MECHEL_BUILD_SELECTION != 'none' || params.NEED_FIRST_MAINTENCE }
                    }
                    options {
                        lock(targetLockOptions)
                    }
                    stages {
                        stage('5/11 Блокировка драфт-базы и завершение сеансов') {
                            when { expression { !mechelCi.checkpointDone('ready-to-unlock') } }
                            steps {
                                script {
                                    withEnv(["MECHEL_REQUIRE_OWN_LOCK=${mechelCi.checkpointDone('locked')}"]) {
                                        mechelCi.lock('lock-and-kick', env.MECHEL_RESTORE_TARGET, params.TOKEN, env.MECHEL_LOG_LEVEL == 'DEBUG')
                                    }
                                    mechelCi.checkpoint('locked') {}
                                }
                            }
                        }

                        stage('6/11 Архивирование драфт-базы') {
                            when {
                                beforeOptions true
                                expression { params.NEED_BACKUP != false }
                            }
                            options {
                                timeout(time: 120, unit: 'MINUTES')
                            }
                            steps {
                                script {
                                    mechelCi.checkpoint('backup') { dir(env.MECHEL_RUN_DIR) {
                                        mechelCi.archiveDraft('backup', params.TOKEN)
                                    } }
                                }
                            }
                        }

                        stage('Обновление драфт-базы') {
                            options {
                                timeout(time: 165, unit: 'MINUTES')
                            }
                            stages {
                                stage('7/11 Загрузка и применение основной конфигурации') {
                                    when { expression { env.MECHEL_BUILD_SELECTION in ['cf', 'both'] } }
                                    steps {
                                        script {
                                            mechelCi.checkpoint('apply-cf') { dir(env.MECHEL_RUN_DIR) {
                                                mechelCi.enterprise('apply-cf', 'Загрузить и применить CF драфта', 'apply-cf.log', params.ENTERPRISE_PASSWORD)
                                            } }
                                        }
                                    }
                                }

                                stage('8/11 Загрузка и проверка расширения Mechel') {
                                    when { expression { env.MECHEL_BUILD_SELECTION in ['cfe', 'both'] } }
                                    steps {
                                        script {
                                            mechelCi.applyMechel(params.ENTERPRISE_PASSWORD, true)
                                        }
                                    }
                                }

                                stage('9/11 Монопольное обновление ERP') {
                                    when { expression { params.START_UPDATE && env.MECHEL_BUILD_SELECTION != 'none' } }
                                    steps {
                                        script {
                                            mechelCi.checkpoint('update') { dir(env.MECHEL_RUN_DIR) {
                                                mechelCi.enterprise('update', 'Запустить монопольное обновление', 'update-erp.log', params.ENTERPRISE_PASSWORD)
                                            } }
                                        }
                                    }
                                }

                                stage('10/11 Первоначальная настройка драфт-базы') {
                                    when { expression { params.NEED_FIRST_MAINTENCE } }
                                    steps {
                                        script {
                                            mechelCi.checkpoint('users') { dir(env.MECHEL_RUN_DIR) {
                                                mechelCi.enterprise('run', 'Выполнить fm_draft.epf', 'fm-draft.log', params.ENTERPRISE_PASSWORD)
                                            } }
                                        }
                                    }
                                }

                                stage('11/11 Снятие блокировки базы') {
                                    steps {
                                        script {
                                            mechelCi.checkpoint('ready-to-unlock') {}
                                            mechelCi.lock('unlock-with-jobs', env.MECHEL_RESTORE_TARGET, params.TOKEN, env.MECHEL_LOG_LEVEL == 'DEBUG')
                                            mechelCi.checkpoint('complete') {}
                                        }
                                    }
                                }
                            }
                        }
                    }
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
                    script {
                        try {
                            mechelCi.removeNightlyWorkFiles()
                        } finally {
                            mechelCi.finishNightly()
                        }
                    }
                }
            }
        }
    }
}
