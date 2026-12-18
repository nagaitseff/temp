@Library('1c-utils') _

def targets = []
def delayMinutes = 3

pipeline {
    agent { label params.LABEL }
    options {
        skipDefaultCheckout()
        disableConcurrentBuilds()
        disableRestartFromStage()
        timeout(time: 8, unit: 'HOURS')
        copyArtifactPermission('04_erp_release_draft_update')
    }
    parameters {
        string(name: 'LABEL', defaultValue: 'erp_325', description: 'Метка Windows-агента для диспетчера.')
        string(name: 'DRAFT_LABEL', defaultValue: 'erp_325', description: 'Метка Windows-агентов для обновления драфтов.')
        choice(name: 'ARTIFACT_SOURCE', choices: ['nightly', 'develop'],
            description: 'nightly — комплект сборки 01; develop — оба готовых файла из artifactsRoot/develop без запуска 01.')
        string(name: 'SOURCE_BUILD', defaultValue: '', description: 'Номер сборки 01_erp_develop_build. При автоматическом запуске берется вызвавшая сборка.')
        booleanParam(name: 'FORCE_DRAFT_UPDATE', defaultValue: false, description: 'Запустить обновление всех текущих драфтов из выбранной ночной сборки, даже если в ней UPDATE_DRAFT был отключен. Нужны оба файла.')
        booleanParam(name: 'NEED_FIRST_MAINTENCE', defaultValue: false, description: 'В режиме develop или FORCE_DRAFT_UPDATE создать пользователей во всех драфтах через fm_draft.epf.')
    }
    stages {
        stage('1/2 Получение манифеста сборки develop') {
            steps {
                echo '''Этапы сборки
1/2 Получение манифеста сборки develop
2/2 Постановка обновлений драфт-баз в очередь'''
                script {
                    def settings = mechelCi.loadSettings()
                    def readyDevelop = params.ARTIFACT_SOURCE == 'develop'
                    if (readyDevelop && params.SOURCE_BUILD?.trim()) {
                        error('Для develop оставьте SOURCE_BUILD пустым.')
                    }
                    if (params.FORCE_DRAFT_UPDATE && (readyDevelop || !params.SOURCE_BUILD?.trim())) {
                        error('Для FORCE_DRAFT_UPDATE выберите nightly и укажите SOURCE_BUILD.')
                    }
                    mechelCi.nightlyWorkspace('', false)
                    dir(env.MECHEL_RUN_DIR) {
                        def bundle
                        if (readyDevelop) {
                            bundle = mechelCi.publishReadyDevelop(settings, settings.drafts.collect { it.id })
                            bundle.draftMaintenance = params.NEED_FIRST_MAINTENCE == true
                            writeJSON file: 'nightly-build.json', json: bundle
                        } else {
                            bundle = mechelCi.readNightlyManifest('01_erp_develop_build', params.SOURCE_BUILD)
                            if (params.FORCE_DRAFT_UPDATE) {
                                if (bundle.draftSelection != 'both' && bundle.selection != 'both') {
                                    error('В выбранном комплекте должны быть оба файла CF и CFE для драфтов.')
                                }
                                bundle.version = 3
                                bundle.mtTarget = settings.nightly.mtTarget
                                bundle.drafts = settings.drafts
                                bundle.draftSelection = 'both'
                                bundle.updateDraft = true
                                bundle.draftMaintenance = params.NEED_FIRST_MAINTENCE == true
                                writeJSON file: 'nightly-build.json', json: bundle
                            }
                        }
                        env.MECHEL_BUILD_SELECTION = bundle.version == 3 ? bundle.draftSelection : bundle.selection
                        // Старый автоматический триггер может один раз сработать после перехода на вызов из 01.
                        if (!readyDevelop && !params.SOURCE_BUILD?.trim() && bundle.dispatchExplicitly == true) {
                            env.MECHEL_BUILD_SELECTION = 'none'
                            mechelCi.info('Комплект уже передается из 01 отдельным вызовом. Повторный автоматический запуск пропущен.')
                        }
                        env.MECHEL_ARTIFACT_ID = bundle.bundle
                        env.MECHEL_DRAFT_MAINTENANCE = bundle.draftMaintenance.toString()
                        env.MECHEL_DRAFT_VERBOSE = bundle.detailed.toString()
                        if (env.MECHEL_BUILD_SELECTION != 'none' && bundle.updateDraft) {
                            targets = bundle.version >= 2 ? bundle.drafts : mechelCi.legacyDraftTargets(bundle, settings.drafts)
                            if (bundle.version == 3 && targets) {
                                mechelCi.oneScript('Проверить CF и Mechel.cfe для драфтов', env.MECHEL_PREPARE_SCRIPT, 'check-bundle')
                            }
                        }
                        def dispatch = settings.draftDispatch ?: [:]
                        delayMinutes = dispatch.containsKey('delayMinutes') ? dispatch.delayMinutes : 3
                        if (!(delayMinutes instanceof Integer) || delayMinutes < 0 || delayMinutes > 60) {
                            error('В draftDispatch.delayMinutes укажите целое число от 0 до 60.')
                        }
                        currentBuild.description = readyDevelop ? 'Готовые файлы develop для драфтов' :
                            "Комплект develop #${bundle.build}, ${env.MECHEL_BUILD_SELECTION}"
                    }
                    mechelCi.archiveNightlyManifest()
                    if (!targets) {
                        mechelCi.info('Обновление драфтов не требуется для этого комплекта.')
                    }
                }
            }
        }
        stage('2/2 Постановка обновлений драфт-баз в очередь') {
            when { expression { !targets.isEmpty() } }
            steps {
                script {
                    targets.eachWithIndex { target, index ->
                        def base = target.name
                        if (index > 0 && delayMinutes > 0) {
                            mechelCi.info("Пауза ${delayMinutes} мин. перед постановкой ${base} в очередь.")
                            sleep time: delayMinutes, unit: 'MINUTES'
                        }
                        mechelCi.info("Постановка ${base} в очередь по манифесту сборки #${env.BUILD_NUMBER}.")
                        build job: '04_erp_release_draft_update', wait: false, parameters: [
                            string(name: 'ARTIFACT_SOURCE', value: 'dispatcher'),
                            string(name: 'SOURCE_BUILD', value: env.BUILD_NUMBER),
                            string(name: 'LABEL', value: params.DRAFT_LABEL),
                            string(name: 'BASE_NAME', value: base),
                            booleanParam(name: 'LOAD_CF', value: env.MECHEL_BUILD_SELECTION in ['cf', 'both']),
                            booleanParam(name: 'LOAD_EXT', value: env.MECHEL_BUILD_SELECTION in ['cfe', 'both']),
                            booleanParam(name: 'NEED_FIRST_MAINTENCE', value: env.MECHEL_DRAFT_MAINTENANCE == 'true'),
                            booleanParam(name: 'ENABLE_LOG', value: env.MECHEL_DRAFT_VERBOSE == 'true')
                        ]
                    }
                    mechelCi.info('Задания переданы Jenkins. Результаты обновления доступны в сборках 04.')
                }
            }
        }
    }
    post {
        cleanup {
            script {
                if (env.MECHEL_RUN_DIR) {
                    catchError(buildResult: 'FAILURE', catchInterruptions: false, message: 'Не удалось сохранить журналы диспетчера') {
                        archiveArtifacts artifacts: "${env.MECHEL_RUN_DIR}/*.log", allowEmptyArchive: true
                    }
                }
                mechelCi.notifyResult(env.MECHEL_MAIL_GROUP ?: 'dev', currentBuild.description ?: '')
                mechelCi.removeSettingsSnapshot()
            }
        }
    }
}
