@Library('1c-utils') _

pipeline {
    agent none

    options { skipDefaultCheckout() }

    parameters {
        string(name: 'LABEL', defaultValue: 'erp_nightly', description: 'Windows-агент Jenkins')
        choice(name: 'CHECK_SCOPE', choices: ['base', 'publication'],
               description: 'base — список агентов и блокировка ИБ. publication — только доступ Windows к публикации, можно оставить базу и токен пустыми.')
        string(name: 'MECHEL_TEST_INFOBASE', defaultValue: '', description: 'Имя тестовой ИБ или СЕРВЕР:ПОРТ|ИмяИБ')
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
            agent {
                node {
                    label "${params.LABEL?.trim() ?: 'erp_nightly'}"
                    customWorkspace 'mechel-api-check'
                }
            }
            options { timeout(time: 8, unit: 'MINUTES') }

            steps {
                script {
                    def scope = params.CHECK_SCOPE ?: 'base'
                    def checkBase = scope == 'base'
                    def testBase = checkBase ? params.MECHEL_TEST_INFOBASE?.trim() : ''
                    if (checkBase && !testBase) {
                        error('Заполните MECHEL_TEST_INFOBASE.')
                    }
                    if (checkBase && !params.TOKEN) {
                        error('Выберите Secret text в параметре TOKEN.')
                    }

                    def checks = checkBase ? 'доступ к публикации и чтение блокировки' : 'доступ к публикации'
                    currentBuild.description = checkBase ? "${scope}. ${testBase}" : scope
                    mechelCi.info("Агент ${env.NODE_NAME}. CHECK_SCOPE=${scope}. Проверяем ${checks}.")

                    mechelCi.info('Загружаем общие настройки ERP. Общий лимит 2 минуты.')
                    timeout(time: 2, unit: 'MINUTES') {
                        mechelCi.loadSettings()
                    }
                    def scriptPath = env.MECHEL_DIAGNOSTIC_SCRIPT
                    mechelCi.info("Запускаем OneScript. Скрипт ${scriptPath}. Лимит 5 минут.")
                    timeout(time: 5, unit: 'MINUTES') {
                        if (!fileExists(scriptPath)) {
                            error("На агенте не найден ${scriptPath}. Скопируйте агентский ПроверитьАПИ.os в каталог скриптов.")
                        }
                        withEnv(['MECHEL_TEST_INFOBASE=' + testBase]) {
                            if (!checkBase) {
                                mechelCi.oneScript('Проверить API оркестратора', scriptPath)
                            } else {
                                withCredentials([string(credentialsId: params.TOKEN, variable: 'MECHEL_API_TOKEN')]) {
                                    mechelCi.oneScript('Проверить API оркестратора', scriptPath)
                                }
                            }
                        }
                    }
                    mechelCi.info("Проверка CHECK_SCOPE=${scope} завершена успешно.")
                }
            }
            post {
                cleanup {
                    script {
                        if (env.MECHEL_SETTINGS_DIR) {
                            mechelCi.info('Удаляем копию настроек с агента. Лимит 30 секунд.')
                            timeout(time: 30, unit: 'SECONDS') {
                                mechelCi.removeSettingsSnapshot()
                            }
                        }
                    }
                }
            }
        }
    }
}
