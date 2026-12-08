@Library('1c-utils') _

def comparePublicationWithCurl() {
    def curlPath = 'C:\\tools\\curl\\bin\\curl.exe'
    if (!fileExists(curlPath)) {
        echo "WARN: на агенте ${env.NODE_NAME} не найден ${curlPath}. Продолжаем проверку в OneScript."
        return
    }

    mechelCi.info("Клиент ${curlPath}. GET Objects1C/GetAgents через Windows Negotiate. Таймаут запроса 20 секунд.")
    mechelCi.info('curl использует хранилище сертификатов Windows для проверки HTTPS.')
    def curlStatus = withEnv(["MECHEL_COMPARE_CURL=${curlPath}"]) {
        bat(label: 'Проверить публикацию через curl.exe', returnStatus: true, encoding: 'UTF-8', script: '''@echo off
"%MECHEL_COMPARE_CURL%" --disable --version
if errorlevel 1 exit /b %ERRORLEVEL%
"%MECHEL_COMPARE_CURL%" --disable --proto "=https" --ca-native --silent --show-error --connect-timeout 8 --max-time 20 --negotiate --user ":" --header "Accept: application/json" --output NUL --write-out "curl.exe: HTTP %%{http_code}, Content-Type %%{content_type}\\n" "%MECHEL_API_URL%Objects1C/GetAgents"
exit /b %ERRORLEVEL%
''')
    }
    if (curlStatus == 60) {
        echo 'WARN: curl.exe не подтвердил сертификат HTTPS (код 60). Проверьте цепочку сертификатов публикации и доверие к корпоративному УЦ на агенте. Продолжаем проверку в OneScript.'
    } else if (curlStatus != 0) {
        echo "WARN: curl.exe завершился с кодом ${curlStatus}. Проверьте сообщение curl выше. Продолжаем проверку в OneScript."
    }
}

def checkPublicationWithWinHttp() {
    mechelCi.info('WinHTTP: GET Objects1C/GetAgents с SetAutoLogonPolicy(0) под учетной записью агента.')
    dir(env.MECHEL_SETTINGS_DIR) {
        writeFile file: 'winhttp-check.vbs', encoding: 'US-ASCII', text: '''Option Explicit
Dim url, request, contentType
url = WScript.Arguments(0)
If LCase(Left(url, 8)) <> "https://" Then
    WScript.StdErr.WriteLine "WinHTTP requires HTTPS."
    WScript.Quit 1
End If

Set request = CreateObject("WinHttp.WinHttpRequest.5.1")
request.Open "GET", url, False
request.SetTimeouts 5000, 5000, 5000, 10000
request.Option(4) = 0
request.Option(6) = False
request.SetAutoLogonPolicy 0
request.SetRequestHeader "Accept", "application/json"
request.Send

WScript.Echo "WinHTTP: HTTP " & request.Status
If request.Status <> 200 Then WScript.Quit 1
contentType = request.GetResponseHeader("Content-Type")
WScript.Echo "WinHTTP: Content-Type " & contentType
If InStr(1, contentType, "application/json", vbTextCompare) = 0 Then
    WScript.StdErr.WriteLine "WinHTTP expected a JSON response from GetAgents."
    WScript.Quit 1
End If
'''
        bat label: 'Проверить публикацию через WinHTTP', encoding: 'UTF-8', script: '''@echo off
"%SystemRoot%\\System32\\cscript.exe" //NoLogo "winhttp-check.vbs" "%MECHEL_API_URL%Objects1C/GetAgents"
exit /b %ERRORLEVEL%
'''
    }
}

pipeline {
    agent none

    options { skipDefaultCheckout() }

    parameters {
        string(name: 'LABEL', defaultValue: 'erp_nightly', description: 'Windows-агент Jenkins')
        choice(name: 'CHECK_SCOPE', choices: ['base', 'publication', 'compare', 'winhttp'],
               description: 'base — список агентов и блокировка ИБ. publication — доступ через OneScript. compare — сравнение OneScript и curl.exe. winhttp — запрос через WinHTTP. База и токен нужны только для base.')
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
                    def compareClients = scope == 'compare'
                    def testBase = checkBase ? params.MECHEL_TEST_INFOBASE?.trim() : ''
                    if (checkBase && !testBase) {
                        error('Заполните MECHEL_TEST_INFOBASE.')
                    }
                    if (checkBase && !params.TOKEN) {
                        error('Выберите Secret text в параметре TOKEN.')
                    }

                    def checks = checkBase ? 'доступ к публикации и чтение блокировки' : 'доступ к публикации'
                    if (compareClients) {
                        checks = 'доступ к публикации через curl.exe и OneScript'
                    } else if (scope == 'winhttp') {
                        checks = 'доступ к публикации через WinHTTP'
                    }
                    currentBuild.description = checkBase ? "${scope}. ${testBase}" : scope
                    mechelCi.info("Агент ${env.NODE_NAME}. CHECK_SCOPE=${scope}. Проверяем ${checks}.")

                    mechelCi.info('Загружаем общие настройки ERP. Общий лимит 2 минуты.')
                    timeout(time: 2, unit: 'MINUTES') {
                        mechelCi.loadSettings()
                    }
                    if (scope == 'winhttp') {
                        timeout(time: 1, unit: 'MINUTES') {
                            checkPublicationWithWinHttp()
                        }
                        mechelCi.info('WinHTTP получил HTTP 200 с типом ответа JSON.')
                        return
                    }
                    if (compareClients) {
                        timeout(time: 1, unit: 'MINUTES') {
                            comparePublicationWithCurl()
                        }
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
