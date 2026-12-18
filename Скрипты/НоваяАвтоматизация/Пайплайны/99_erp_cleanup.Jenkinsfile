@Library('1c-utils') _

pipeline {
    agent { label params.LABEL }
    options {
        skipDefaultCheckout()
        disableConcurrentBuilds()
        disableRestartFromStage()
        timeout(time: 2, unit: 'HOURS')
    }
    triggers {
        cron('TZ=Asia/Krasnoyarsk\nH 9 * * *')
    }
    parameters {
        string(name: 'LABEL', defaultValue: 'erp_nightly', description: 'Windows-агент Jenkins с OneScript и доступом к каталогу сетевых артефактов.')
        booleanParam(name: 'APPLY_CHANGES', defaultValue: true, description: 'Удалять артефакты по правилам хранения. Снимите флажок для запуска в режиме отчета.')
    }
    stages {
        stage('Проверка сроков хранения артефактов ERP') {
            steps {
                script {
                    mechelCi.loadSettings()
                    env.MECHEL_CLEANUP_DIR = "mechel-cleanup/${env.BUILD_NUMBER}"
                    currentBuild.description = params.APPLY_CHANGES ? 'Очистка артефактов ERP' : 'Отчет о сроках хранения ERP'
                    dir(env.MECHEL_CLEANUP_DIR) {
                        mechelCi.oneScript(currentBuild.description, env.MECHEL_PREPARE_SCRIPT,
                            params.APPLY_CHANGES ? 'cleanup-apply' : 'cleanup-report')
                    }
                }
            }
        }
    }
    post {
        always {
            script {
                if (env.MECHEL_CLEANUP_DIR) {
                    archiveArtifacts artifacts: "${env.MECHEL_CLEANUP_DIR}/cleanup.log", allowEmptyArchive: true
                }
            }
        }
        cleanup {
            script {
                try {
                    if (currentBuild.currentResult in ['FAILURE', 'UNSTABLE']) {
                        mechelCi.notifyResult(env.MECHEL_MAIL_GROUP ?: 'dev', currentBuild.description ?: 'Ошибка очистки артефактов ERP')
                    }
                } finally {
                    try {
                        if (env.MECHEL_CLEANUP_DIR) {
                            dir(env.MECHEL_CLEANUP_DIR) { deleteDir() }
                        }
                    } finally {
                        mechelCi.removeSettingsSnapshot()
                    }
                }
            }
        }
    }
}
