# Урок 4. Git и условный этап

Checkout размещает файлы репозитория в рабочем каталоге агента. Если Jenkinsfile загружен из SCM, `checkout scm` использует конфигурацию SCM данной джобы. В `ПодготовитьБазу.Jenkinsfile` репозиторий ERP отдельный, поэтому рабочий код явно задает адрес, ветку и учетные данные. Клон остается в `erp-source`. [Работа с Jenkinsfile](https://www.jenkins.io/doc/book/pipeline/jenkinsfile/)

Возьмите учебный репозиторий с двумя ветками `develop` и `hotfix/training`. В настройках учебной джобы выберите **Pipeline script from SCM**, укажите этот репозиторий, ветку с учебным Jenkinsfile и путь к файлу. Сам Jenkinsfile может храниться на `develop`. В примере `ERP_BRANCH` управляет отдельной рабочей копией. Перед сохранением замените адрес на свой учебный URL. Для чтения закрытого репозитория используйте `credentialsId` в вызове `git`. [Шаги Git](https://www.jenkins.io/doc/pipeline/steps/git/)

```groovy
pipeline {
    agent any
    options {
        skipDefaultCheckout()
    }
    parameters {
        choice(name: 'ERP_BRANCH', choices: ['develop', 'hotfix/training'], description: 'Ветка исходников')
        booleanParam(name: 'RUN_BUILD', defaultValue: true, description: 'Выполнить учебный этап')
    }
    stages {
        stage('Получение исходников') {
            steps {
                dir('lesson4-source') {
                    git branch: params.ERP_BRANCH, url: 'https://git.example.org/training/jenkins.git'
                }
            }
        }
        stage('Сборка') {
            when {
                expression { params.RUN_BUILD }
            }
            steps {
                dir('lesson4-source') {
                    echo "Собираем файлы из ${pwd()}"
                }
            }
        }
    }
}
```

**Задание.** При `RUN_BUILD=false` пропустите и checkout. Запустите джобу дважды. При снятом флажке оба этапа должны получить отметку о пропуске. При включенном смените ветку и найдите в консоли ревизию, которую получил Jenkins. [Условия when](https://www.jenkins.io/doc/book/pipeline/syntax/#when)

## Объясните по Фейнману

Объясните, какая ветка содержит Jenkinsfile и какая используется для сборки. Покажите, где в журнале можно проверить каждую.

## Самопроверка

Перенесите условие `when { expression { params.RUN_BUILD } }` также в этап «Получение исходников». Смена ветки влияет на отдельную рабочую копию исходников внутри `lesson4-source`.

[Предыдущий урок](03_WindowsИOneScript.md) · [К оглавлению](README.md) · [Следующий урок](05_СекретыИАПИ.md)
