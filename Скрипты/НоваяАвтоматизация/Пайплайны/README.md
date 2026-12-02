# Пайплайны Jenkins

При первом запуске проверьте, что агент читает API для вашей тестовой ИБ. Для изменений в базе откройте инструкцию к нужной джобе. [Проверка API](../Библиотека/mechel/docs/ПРОВЕРКА.md#проверить-доступ-к-базе-в-jenkins)

| Джоба | Назначение |
|---|---|
| **Pipeline Universal builder** | Подготовить свою тестовую ИБ, установить CF/CFE и при необходимости восстановить копию. [Запуск и параметры](ПодготовитьБазу.md) · [Jenkinsfile](ПодготовитьБазу.Jenkinsfile) |
| **01_erp_develop_build** | Собрать файлы из develop, обновить ночную базу и опубликовать комплект для МТ и драфтов. [Jenkinsfile](НочнаяСборкаERP/01_erp_develop_build.Jenkinsfile) |
| **02_erp_mt_develop_update** | Обновить ERP_MT_DEVELOP комплектом из 01. [Jenkinsfile](НочнаяСборкаERP/02_erp_mt_develop_update.Jenkinsfile) |
| **03_erp_trigger_release_drafts** | Передать комплект из 01 в очередь обновления драфтов. [Jenkinsfile](НочнаяСборкаERP/03_erp_trigger_release_drafts.Jenkinsfile) |
| **04_erp_release_draft_update** | Сделать SQL-копию и обновить один драфт. [Jenkinsfile](НочнаяСборкаERP/04_erp_release_draft_update.Jenkinsfile) |
| **99_erp_cleanup** | Проверить сроки хранения и очистить сетевые артефакты ERP. Для отчета снимите `APPLY_CHANGES`. [Правила хранения](НочнаяСборкаERP/README.md#очистка-сетевых-артефактов) · [Jenkinsfile](99_erp_cleanup.Jenkinsfile) |
| **ПроверитьАПИ** | Прочитать список агентов и параметры блокировки тестовой ИБ. [Установка и проверка API](../Библиотека/mechel/docs/ПРОВЕРКА.md) · [Jenkinsfile](ПроверитьАПИ.Jenkinsfile) |

Сценарии ночной линии, общие настройки, повтор и SQL-копии описаны отдельно. [Ночная сборка ERP и обновление драфтов](НочнаяСборкаERP/README.md)

Для разработки используйте [справочник 1c-utils](1c-utils/README.md) и [курс Jenkins и Groovy](../../КурсJenkins/README.md).
