@Library('1c-utils') _

pipeline {
    agent { label "${params.LABEL}" }

    options { skipDefaultCheckout() }

    parameters {
        string(name: 'LABEL', defaultValue: 'erp_nightly', description: 'Windows-агент Jenkins')
        choice(name: 'CHECK_SCOPE', choices: ['base', 'publication'],
               description: 'base — список агентов и блокировка ИБ. publication — только доступ Windows к публикации, можно оставить базу и токен пустыми.')
        string(name: 'MECHEL_TEST_INFOBASE', defaultValue: '', description: 'Имя тестовой ИБ или СЕРВЕР:ПОРТ|ИмяИБ')
        choice(name: 'MECHEL_SOURCE', choices: ['agent', 'checkout'],
               description: 'agent — установленная библиотека по настройкам ERP; checkout — исходники из SCM')
        credentials(name: 'INFOBASE_CREDENTIALS',
            credentialType: 'com.cloudbees.plugins.credentials.impl.UsernamePasswordCredentialsImpl',
            defaultValue: '', required: false,
            description: 'Необязательно. Учетная запись управления ИБ для оркестратора, если она не настроена на сервере. При восстановлении используйте учетную запись, пароль которой не меняется заявкой.')
        credentials(
            name: 'TOKEN',
            credentialType: 'org.jenkinsci.plugins.plaincredentials.impl.StringCredentialsImpl',
            defaultValue: 'erp-restore-api-token',
            required: false,
            description: 'API-токен для блокировки информационной базы'
        )
    }

    stages {
        stage('Проверка API оркестратора') {
            steps {
                script {
                    def checkBase = params.CHECK_SCOPE != 'publication'
                    def testBase = checkBase ? params.MECHEL_TEST_INFOBASE?.trim() : ''
                    if (checkBase && !testBase) {
                        error('Заполните MECHEL_TEST_INFOBASE.')
                    }
                    if (checkBase && !params.TOKEN) {
                        error('Выберите Secret text в параметре TOKEN.')
                    }

                    mechelCi.loadSettings()
                    def scriptPath = env.MECHEL_DIAGNOSTIC_SCRIPT
                    def sourceMode = params.MECHEL_SOURCE ?: 'agent'
                    if (sourceMode == 'checkout') {
                        checkout scm
                        scriptPath = 'НоваяАвтоматизация\\Скрипты\\Примеры\\ПроверитьАПИ.os'
                        if (!fileExists(scriptPath)) {
                            scriptPath = 'Скрипты\\' + scriptPath
                        }
                        scriptPath = pwd() + '/' + scriptPath
                    }
                    if (!fileExists(scriptPath)) {
                        error("Скрипт не найден по пути ${scriptPath}. Проверьте MECHEL_SOURCE и размещение файлов.")
                    }
                    echo "Агент ${env.NODE_NAME}. Режим ${sourceMode}. Скрипт ${scriptPath}."
                    bat label: 'Определить учетную запись Windows агента', script: '@whoami'

                    withEnv(['MECHEL_TEST_INFOBASE=' + testBase]) {
                        if (!checkBase) {
                            mechelCi.oneScript('Проверить API оркестратора', scriptPath)
                        } else {
                            withCredentials([string(credentialsId: params.TOKEN, variable: 'MECHEL_API_TOKEN')]) {
                                mechelCi.withInfobaseCredentials(params.INFOBASE_CREDENTIALS) {
                                    mechelCi.oneScript('Проверить API оркестратора', scriptPath)
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    post {
        cleanup {
            script { mechelCi.removeSettingsSnapshot() }
        }
    }
}
