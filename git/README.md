# Git for Windows и выгрузка 1С:ERP

Комплект рассчитан на Git `2.56.1.windows.1` и выгрузку из Конфигуратора. `.gitattributes` и `.gitignore` — правила репозитория. `.gitconfig` — локальный профиль для `C:/REP/erp`. В нём нет учётных данных и привязки к удалённому серверу.

## Установка на рабочем компьютере

1. В чистой ветке сравните `.gitattributes` и `.gitignore` из комплекта с фактическими файлами репозитория. Перенесите правила в корень и оформите их отдельным коммитом, если есть изменения. Если файлы различаются между выпусками вендора, проверьте, чтобы импорт новой чистой выгрузки сохранял правила Git (см. проверку ниже).
2. Скопируйте профиль внутрь каталога Git и подключите его локально. Следующие команды рассчитаны на запуск из основного checkout. Подставьте путь к скопированному комплекту.

   ```powershell
   Set-Location 'C:/REP/erp'
   $kit = 'C:/путь/git-erp-1c'
   $gitDir = git rev-parse --absolute-git-dir
   Copy-Item -LiteralPath (Join-Path $kit '.gitconfig') -Destination (Join-Path $gitDir 'erp-1c.gitconfig')
   if ('erp-1c.gitconfig' -notin @(git config --local --get-all include.path)) {
       git config --local --add include.path erp-1c.gitconfig
   }
   git config --show-origin --get alias.mer
   git config --show-origin --get core.autocrlf
   git config --show-origin --get maintenance.strategy
   ```

   Локальный профиль применяется поверх глобальных правил. Узнать, откуда взялось конкретное значение, можно через `git config --show-origin --get <ключ>`. Чтобы отключить профиль, выполните `git config --local --fixed-value --unset-all include.path erp-1c.gitconfig`.
3. Проверьте LFS и Beyond Compare. Для уже работающего LFS переустановка не нужна. Если рабочий клон ещё не настроен, используйте `git lfs install --local`. При наличии своего pre-push hook посмотрите `git lfs install --manual`, чтобы сохранить его логику. Git ищет Beyond Compare как встроенный инструмент `bc`. Если существующий `mergetool.bc.cmd` указывает на рабочий `BComp.exe`, он продолжит использоваться. Команда `git mergetool --tool-help` покажет доступные инструменты. [Git LFS](https://github.com/git-lfs/git-lfs/blob/main/docs/man/git-lfs-install.adoc) · [Интеграция Beyond Compare](https://www.scootersoftware.com/kb/vcs).

## Переносы строк и выгрузка

После выгрузки нормальная картина для текстов 1С — `i/lf w/crlf attr/text eol=lf` в выводе `git ls-files --eol`. `i/` показывает байты в индексе, а `w/` — содержимое на диске. При `git add` Git применяет правила атрибутов. Изменения только в CRLF/LF могут исчезнуть из списка изменений, даже если сам файл на диске остался с CRLF. [Документация `git ls-files --eol`](https://git-scm.com/docs/git-ls-files).

```powershell
git ls-files --eol -- '*.xml' '*.bsl' | Select-String '^i/(crlf|mixed)\s'
git ls-files -ci --exclude-standard
```

Первая команда ищет CRLF и смешанные окончания в индексе текущей ветки. Вторая показывает уже отслеживаемые пути, попадающие под `.gitignore`. Новое правило игнорирования само по себе такие файлы из Git не удаляет.

Если нужен разовый переход для уже закоммиченных XML и BSL, сделайте его отдельным коммитом из чистого дерева. Запустите `git add --renormalize -- ':(glob)**/*.xml' ':(glob)**/*.bsl'`, затем проверьте `git diff --cached --stat` и `git diff --cached --ignore-cr-at-eol` до фиксации. Если индекс уже содержит LF, постоянная перенормализация после каждой выгрузки не нужна. [Документация `gitattributes`](https://git-scm.com/docs/gitattributes).

Полную перевыгрузку конфигурации и расширений после смены версии платформы оформляйте отдельно от функциональных изменений. Она может менять содержимое заголовков XML. `-Xrenormalize` обрабатывает окончания строк и другие преобразования Git при добавлении файлов.

В комплекте сохранены исключения для `ConfigDumpInfo.xml`, `tests/smoke/` и `tools/epf/`. Убрано общее исключение `/*.txt`, которое скрывало и корневой `renames.txt`. Если конкретный отчёт в корне генерируется локально, добавьте его точное имя в `.git/info/exclude`. Правило LFS охватывает прежние `*.cf`. Миграция истории под LFS не требуется. `*.bin`, включая `ParentConfigurations.bin`, остаются бинарными.

## Обновление 2.5.27.82 → 2.5.27.98

В чистом рабочем дереве создайте ветку обновления от уже актуального `master`. Если ветка уже создана, переключитесь на неё вместо создания.

```powershell
git switch -c update/2.5.27.98 master
git merge-base --all HEAD vendor/2.5.27.98
git rev-parse vendor/2.5.27.82
git diff --name-status vendor/2.5.27.82 vendor/2.5.27.98 -- .gitattributes .gitignore
```

При ожидаемой истории первые два результата с хешами совпадают. Если база отличается, найдите причину по истории, особенно если прежнее обновление попало в `master` через squash. Команда `git diff` показывает, вносит ли чистый релиз изменения в сами правила Git.

```powershell
git merge-preview HEAD vendor/2.5.27.98
$defaultExit = $LASTEXITCODE
git merge-preview-eol HEAD vendor/2.5.27.98
$eolExit = $LASTEXITCODE
```

У каждого прогона первая строка — ID дерева результата. При конфликтах дальше идут пути и сообщения о типах конфликтов. Код `0` означает чистое слияние, `1` — конфликты, остальные коды сообщают об ошибке. По списку сравните, какие файлы перестали конфликтовать. Предпросмотр создаёт объекты Git, но не меняет ветки, индекс или рабочие файлы. [Документация `merge-tree`](https://git-scm.com/docs/git-merge-tree).

Если прогон с нормализацией убирает конфликты из-за переносов, запустите `git mer-eol vendor/2.5.27.98`. В остальных случаях начните с `git mer vendor/2.5.27.98`. `ort` уже использует `histogram` для слияния. `renormalize` применяет атрибуты при трёхстороннем слиянии файлов, в том числе правила фильтров. Если в репозитории есть дополнительные фильтры, учитывайте их в оценке. [Стратегии слияния Git](https://git-scm.com/docs/merge-strategies).

Разберите оставшиеся конфликты через `git conflicts` и `git mergetool -t bc -- 'путь/к/файлу.xml'`. Если после редактирования конкретный файл ещё числится конфликтным, выполните `git merge-resolved -- 'путь/к/файлу.xml'`. Возможность Git 2.56 проверяет маркеры конфликта до добавления в индекс. Бинарные файлы выбирайте явно, поскольку в них маркеров нет. Проверьте результат `git merge-check` и загрузите выгрузку в тестовую базу 1С. Для отмены используйте `git merge-abort`. [Новшества Git 2.56](https://blog.github.com/open-source/git/highlights-from-git-2-56/).

После проверки завершите merge-коммит в `update/2.5.27.98`. Перенесите ветку в `master` обычным merge-коммитом или fast-forward. Так сохранится предок `vendor/2.5.27.98`, который понадобится при следующем обновлении. Если политика проекта требует squash, это ограничение нужно учесть до вливания. [Документация `git merge`](https://git-scm.com/docs/git-merge).

## Производительность на рабочем ПК

- Профиль включает сжатие путей в индексе v4 для новых индексов, сохраняет контрольную сумму индекса и обновляет commit-graph после fetch. Существующий индекс можно преобразовать командой `git update-index --index-version 4`, проверив, что его читают все используемые инструменты. [Документация `git config`](https://git-scm.com/docs/git-config).
- На локальном диске Windows попробуйте `git config --local core.fsmonitor true` и сравните повторные замеры `Measure-Command { git status --porcelain=v1 | Out-Null }`. Проверьте Git из IDE. При ошибках IPC используйте `git config --local core.fsmonitor false`. Для кеша неотслеживаемых файлов сначала выполните `git update-index --test-untracked-cache`, при успехе включите `git config --local core.untrackedCache true`. Если эти опции уже заданы глобально, они действуют до локального переопределения. [FSMonitor](https://git-scm.com/docs/git-fsmonitor--daemon) · [Untracked cache](https://git-scm.com/docs/git-update-index).
- Для базы объектов выбран `maintenance.strategy=geometric`. Ручное обслуживание можно запустить командой `git maintenance run` в свободное время. Планировщик Windows включайте отдельно при необходимости через `git maintenance start`. Проверьте уже подключённые репозитории через `git config --global --get-all maintenance.repo`. [Документация `git maintenance`](https://git-scm.com/docs/git-maintenance).
- В старом глобальном файле `http.postBuffer=524288000` и `pack.windowMemory=1024m` стоит оставить только при подтверждённой необходимости. Если они больше не нужны ни одному репозиторию, удалите их из исходного глобального файла. `merge.strategy` и `i18n.filesEncoding` не задают стратегию слияния и кодировку файлов рабочего дерева соответственно. Глобальные настройки удалённых серверов, учётных данных и личные алиасы остаются в вашем профиле. Для релизных обновлений используйте явный merge. Старый `git up` вызывает `pull --rebase` явно. [Документация `git config`](https://git-scm.com/docs/git-config).
