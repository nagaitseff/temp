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
    triggers {
        upstream(upstreamProjects: '01_erp_develop_build', threshold: hudson.model.Result.SUCCESS)
    }
    parameters {
        string(name: 'LABEL', defaultValue: 'erp_325', description: 'Метка Windows-агента для диспетчера.')
        string(name: 'DRAFT_LABEL', defaultValue: 'erp_325', description: 'Метка Windows-агентов для обновления драфтов.')
        string(name: 'SOURCE_BUILD', defaultValue: '', description: 'Номер сборки 01_erp_develop_build. При автоматическом запуске берется вызвавшая сборка.')
    }
    stages {
        stage('1/2 Получение манифеста сборки develop') {
            steps {
                echo '''Этапы сборки
1/2 Получение манифеста сборки develop
2/2 Постановка обновлений драфт-баз в очередь'''
                script {
                    def settings = mechelCi.loadSettings()
                    mechelCi.nightlyWorkspace('', false)
                    dir(env.MECHEL_RUN_DIR) {
                        def bundle = mechelCi.readNightlyManifest('01_erp_develop_build', params.SOURCE_BUILD)
                        env.MECHEL_BUILD_SELECTION = bundle.version == 3 ? bundle.draftSelection : bundle.selection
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
                        currentBuild.description = "Комплект develop #${bundle.build}, ${env.MECHEL_BUILD_SELECTION}"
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
                mechelCi.notifyResult(env.MECHEL_MAIL_GROUP ?: 'dev', currentBuild.description ?: '')
                mechelCi.removeSettingsSnapshot()
            }
        }
    }
}
