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

def checkPublicationWithWinHttp(String scope, String testBase = '') {
    def checkBlock = scope == 'winhttp-base'
    def method = checkBlock ? 'GetInfobaseBlock' : 'GetAgents'
    def policy = scope == 'winhttp-default' ? 'политика Windows по умолчанию' : 'SetAutoLogonPolicy(0)'
    def requestUrl = "${env.MECHEL_API_URL}Objects1C/${method}"
    if (checkBlock) {
        requestUrl += '?infobase=' + java.net.URLEncoder.encode(testBase, 'UTF-8')
    }
    mechelCi.info("WinHTTP: GET Objects1C/${method}, ${policy}.")
    dir(env.MECHEL_SETTINGS_DIR) {
        def responsePath = mechelCi.joinPath(pwd().replace('/', '\\'), 'winhttp-response.json')
        writeFile file: 'winhttp-check.vbs', encoding: 'US-ASCII', text: '''Option Explicit
Dim operation
On Error Resume Next
Call CheckResponse()
If Err.Number <> 0 Then
    WScript.StdErr.WriteLine "WinHTTP: " & operation & " failed (0x" & Hex(Err.Number) & ")."
    WScript.Quit 1
End If
On Error GoTo 0
WScript.Quit 0

Sub CheckResponse()
    Dim environment, mode, url, request, token, body, responseFile
    operation = "read process settings"
    WScript.Echo "WinHTTP: script started."
    Set environment = CreateObject("WScript.Shell").Environment("Process")
    mode = WScript.Arguments(0)
    url = environment("MECHEL_WINHTTP_URL")
    If LCase(Left(url, 8)) <> "https://" Then
        WScript.StdErr.WriteLine "WinHTTP requires HTTPS."
        WScript.Quit 1
    End If
    operation = "initialize WinHttp.WinHttpRequest.5.1"
    Set request = CreateObject("WinHttp.WinHttpRequest.5.1")
    request.Open "GET", url, False
    request.SetTimeouts 5000, 5000, 5000, 10000
    request.Option(4) = 0
    request.Option(6) = False
    If mode <> "winhttp-default" Then request.SetAutoLogonPolicy 0
    request.SetRequestHeader "Accept", "application/json"
    If mode = "winhttp-base" Then
        token = environment("MECHEL_API_TOKEN")
        If Len(Trim(token)) = 0 Then WScript.Quit 4
        operation = "set API token header"
        request.SetRequestHeader "token", token
    End If
    operation = "send HTTPS request"
    WScript.Echo "WinHTTP: sending request."
    request.Send

    operation = "read HTTP status"
    WScript.Echo "WinHTTP: HTTP " & request.Status
    If request.Status = 401 Then WScript.Quit 5
    If request.Status <> 200 Then WScript.Quit 2
    operation = "read response body"
    body = request.ResponseBody
    If IsEmpty(body) Then WScript.Quit 3

    ' ResponseText depends on the response charset. Save the original JSON bytes.
    operation = "save response body"
    Set responseFile = CreateObject("ADODB.Stream")
    responseFile.Type = 1
    responseFile.Open
    responseFile.Write body
    responseFile.SaveToFile WScript.Arguments(1), 2
    responseFile.Close
    WScript.Echo "WinHTTP response saved."
End Sub
'''
        mechelCi.info('Запускаем WinHTTP через cscript.exe.')
        def exitCode = withEnv(["MECHEL_WINHTTP_SCOPE=${scope}", "MECHEL_WINHTTP_RESPONSE=${responsePath}",
                                "MECHEL_WINHTTP_URL=${requestUrl}"]) {
            bat(label: "Выполнить ${method} через WinHTTP", returnStatus: true, encoding: 'UTF-8', script: '''@echo off
"%SystemRoot%\\System32\\cscript.exe" //NoLogo "winhttp-check.vbs" "%MECHEL_WINHTTP_SCOPE%" "%MECHEL_WINHTTP_RESPONSE%"
exit /b %ERRORLEVEL%
''')
        }
        def exitReasons = [
            2: 'Веб-публикация вернула HTTP-статус, отличный от 200. Статус указан выше.',
            3: 'Веб-публикация вернула HTTP 200 без тела ответа.',
            4: 'Jenkins передал пустой API-токен.',
            5: 'Веб-публикация вернула HTTP 401 при Windows-аутентификации. Проверьте доступ агента к публикации.'
        ]
        if (exitCode != 0) {
            def reason = exitReasons[exitCode] ?: "cscript.exe завершился с кодом ${exitCode}. Смотрите последнюю строку WinHTTP выше."
            error("WinHTTP ${method}. ${reason}")
        }
        if (!fileExists('winhttp-response.json')) {
            error("WinHTTP не сохранил файл ответа ${responsePath}. Проверьте строки после HTTP-статуса и права записи в каталог.")
        }
        def responseText
        try {
            responseText = readFile(file: 'winhttp-response.json', encoding: 'UTF-8')
        } catch (IOException ignored) {
            error("Не удалось прочитать файл ответа WinHTTP ${responsePath}.")
        }
        responseText = responseText.replaceFirst(/^\uFEFF/, '')
        if (!responseText.trim()) {
            error("WinHTTP ${method}. Веб-публикация вернула HTTP 200 с пустым телом ответа.")
        }
        def response
        try {
            response = readJSON text: responseText, returnPojo: true
        } catch (RuntimeException ignored) {
            error("WinHTTP ${method}. При HTTP 200 ожидался JSON оркестратора. Проверьте ответ публикации на стороне сервера.")
        }
        def code = response instanceof Map ? response.code?.toString() : null
        if (!(code in ['0', '00.00', '00:00'])) {
            def safeCode = code ==~ /[0-9]{1,2}(?:\.[0-9]{2})?/ ? code : 'не распознан'
            def hints = [
                '5': 'Оркестратор не получил параметр token.',
                '6': 'Оркестратор не распознал токен. Проверьте выбранный TOKEN.',
                '7': 'Токен недействителен.',
                '8': 'У токена нет прав на чтение блокировки.',
                '9': 'Проверьте имя ИБ и кластера в MECHEL_TEST_INFOBASE.',
                '10': 'Найдено несколько баз. Укажите имя кластера вместе с именем ИБ.',
                '11': 'У токена нет прав на проект этой ИБ.',
                '12': 'Оркестратор не получил параметры блокировки. Проверьте настроенную учетную запись управления ИБ.'
            ]
            def hint = checkBlock && hints[safeCode] ? ' ' + hints[safeCode] : ''
            error("Оркестратор ${method} через WinHTTP. Код API ${safeCode}.${hint}")
        }
        if (checkBlock && !(response.result instanceof Map)) {
            error('GetInfobaseBlock вернул успешный код без объекта параметров блокировки.')
        }
        if (!checkBlock && response.result == null) {
            error('GetAgents вернул успешный код без списка агентов.')
        }
        mechelCi.info(checkBlock ? 'WinHTTP: параметры блокировки прочитаны.' : 'WinHTTP: список агентов получен.')
    }
}

pipeline {
    agent none

    options { skipDefaultCheckout() }

    parameters {
        string(name: 'LABEL', defaultValue: 'erp_nightly', description: 'Windows-агент Jenkins')
        choice(name: 'CHECK_SCOPE', choices: ['base', 'publication', 'compare', 'winhttp', 'winhttp-default', 'winhttp-base'],
               description: 'base и winhttp-base читают блокировку ИБ и требуют базу и токен. publication проверяет доступ через OneScript. compare сравнивает OneScript и curl.exe. winhttp использует политику 0, winhttp-default — политику WinHTTP по умолчанию.')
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
                    customWorkspace 'workspace/mechel-api-check'
                }
            }
            options { timeout(time: 8, unit: 'MINUTES') }

            steps {
                script {
                    def scope = params.CHECK_SCOPE ?: 'base'
                    def checkWinHttp = scope in ['winhttp', 'winhttp-default', 'winhttp-base']
                    def checkBase = scope in ['base', 'winhttp-base']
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
                    } else if (checkWinHttp) {
                        checks = checkBase ? 'чтение блокировки через WinHTTP' : 'доступ к публикации через WinHTTP'
                    }
                    currentBuild.description = checkBase ? "${scope}. ${testBase}" : scope
                    mechelCi.info("Агент ${env.NODE_NAME}. CHECK_SCOPE=${scope}. Проверяем ${checks}.")

                    mechelCi.info('Загружаем общие настройки ERP. Общий лимит 2 минуты.')
                    timeout(time: 2, unit: 'MINUTES') {
                        mechelCi.loadSettings()
                    }
                    if (checkWinHttp) {
                        timeout(time: 1, unit: 'MINUTES') {
                            if (checkBase) {
                                withCredentials([string(credentialsId: params.TOKEN, variable: 'MECHEL_API_TOKEN')]) {
                                    checkPublicationWithWinHttp(scope, testBase)
                                }
                            } else {
                                checkPublicationWithWinHttp(scope)
                            }
                        }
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
