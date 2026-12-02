@Library('1c-utils') _

pipeline {
    agent { label params.LABEL }
    options {
        skipDefaultCheckout()
        disableConcurrentBuilds()
        disableRestartFromStage()
        timeout(time: 1, unit: 'HOURS')
        copyArtifactPermission('04_erp_release_draft_update')
    }
    triggers {
        upstream(upstreamProjects: '02_erp_mt_develop_update', threshold: hudson.model.Result.SUCCESS)
    }
    parameters {
        string(name: 'LABEL', defaultValue: 'erp_325', description: 'Метка Windows-агента для диспетчера.')
        string(name: 'DRAFT_LABEL', defaultValue: 'erp_325', description: 'Метка Windows-агентов для обновления драфтов.')
        string(name: 'SOURCE_BUILD', defaultValue: '', description: 'Номер сборки 02. При автоматическом запуске берется вызвавшая сборка.')
    }
    stages {
        stage('Получение манифеста от обновления ERP_MT_DEVELOP') {
            steps {
                script {
                    mechelCi.nightlyWorkspace('', false)
                    dir(env.MECHEL_RUN_DIR) {
                        def bundle = mechelCi.readNightlyManifest('02_erp_mt_develop_update', params.SOURCE_BUILD)
                        env.MECHEL_BUILD_SELECTION = bundle.selection
                        env.MECHEL_UPDATE_DRAFT = bundle.updateDraft.toString()
                        env.MECHEL_DRAFT_MAINTENANCE = bundle.draftMaintenance.toString()
                        env.MECHEL_DRAFT_VERBOSE = bundle.detailed.toString()
                        currentBuild.description = "Комплект develop #${bundle.build}, ${bundle.selection}"
                    }
                    mechelCi.archiveNightlyManifest()
                    if (env.MECHEL_BUILD_SELECTION == 'none' || env.MECHEL_UPDATE_DRAFT != 'true') {
                        mechelCi.info('Обновление драфтов не требуется для этого комплекта.')
                    }
                }
            }
        }
        stage('Постановка обновлений драфт-баз в очередь') {
            when { expression { env.MECHEL_UPDATE_DRAFT == 'true' && env.MECHEL_BUILD_SELECTION != 'none' } }
            steps {
                script {
                    def bases = ['ERP_YKUZ_RELEASE_DRAFT', 'ERP_YU_RELEASE_DRAFT', 'ERP_KGOK_RELEASE_DRAFT']
                    bases.eachWithIndex { base, index ->
                        if (index > 0) {
                            mechelCi.info("Пауза 5 минут перед постановкой ${base} в очередь.")
                            sleep time: 5, unit: 'MINUTES'
                        }
                        mechelCi.info("Постановка ${base} в очередь по манифесту сборки #${env.BUILD_NUMBER}.")
                        build job: '04_erp_release_draft_update', wait: false, parameters: [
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
            script { mechelCi.notifyResult('dev', currentBuild.description ?: '') }
        }
    }
}
