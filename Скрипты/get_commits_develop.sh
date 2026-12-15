#!/bin/bash

# Проверяем наличие утилиты jq
if ! command -v jq &> /dev/null; then
    echo "Ошибка: утилита 'jq' не найдена. Пожалуйста, установите ее для работы скрипта."
    exit 1
fi

# Проверяем количество переданных параметров
if [ $# -lt 1 ] || [ $# -gt 2 ]; then
  echo "Использование: $0 <Путь_к_репозиторию> [<ДатаВремя_начала>]"
  echo "  <ДатаВремя_начала>: Относительное время (например, '24 hours ago') или абсолютная дата."
  echo "                       Если не указано, используется '24 hours ago'."
  exit 1
fi

repo_path="$1"
since="${2:-24 hours ago}"  # Используем "24 hours ago" по умолчанию

# Переходим в репозиторий с проверкой
cd "$repo_path" || { echo "Ошибка: Не удалось перейти в репозиторий $repo_path"; exit 1; }

# Проверяем, что это git-репозиторий
if ! git rev-parse --git-dir > /dev/null 2>&1; then
  echo "Ошибка: $repo_path не является git-репозиторием"
  exit 1
fi

# Получаем все необходимые данные за один вызов git log, используя надежные разделители
# \x1E (RS - Record Separator) - разделяет коммиты
# \x1F (US - Unit Separator) - разделяет поля внутри коммита
git_log_output=$(git log --first-parent HEAD --since="$since" --grep="into" --pretty=format:"%H%x1F%an%x1F%B%x1E")

# Проверяем, есть ли коммиты
if [ -z "$git_log_output" ]; then
  echo "[]" > "$repo_path/commits.json"
  echo "Коммитов не найдено. Создан пустой файл commits.json."
  exit 0
fi

# Обрабатываем вывод с помощью awk для извлечения полей и jq для сборки
json_objects=$(echo "$git_log_output" | awk -v RS='\x1E' -v FS='\x1F' '
  NF > 1 {
    author_name = $2;
    full_message = $3;

    # Инициализация
    title = "";
    sppr = "";
    gitlab = "";
    author = author_name;

    if (tolower(full_message) ~ /revert/) {
      match(full_message, /[^\n]+/);
      title = "Работа отменена: " substr(full_message, RSTART, RLENGTH);
    } else {
      # Ищем со-автора
      if (match(full_message, /Co-authored-by: ([^<]+) </, m)) {
        author = m[1];
        # Убираем пробелы по краям
        gsub(/^[ \t]+|[ \t]+$/, "", author);
      }
      
      # Разбираем строки
      n = split(full_message, lines, "\n");
      line_idx = 0;
      sppr_found = 0;  # Флаг для отслеживания найденного sppr
      
      for (i = 3; i <= n; i++) {
        line = lines[i];
        if (line ~ /^[[:space:]]*$/) continue;
        
        # Убираем пробелы в начале строки для проверки sppr
        trimmed_line = line;
        gsub(/^[ \t]+/, "", trimmed_line);
        
        line_idx++;
        if (line_idx == 1) title = line;
        
        # Ищем sppr - строки начинающиеся с e1cib/
        if (!sppr_found && trimmed_line ~ /^e1cib\//) {
          sppr = trimmed_line;
          sppr_found = 1;  # Отмечаем, что sppr найден
        }
        
        if (line ~ /^http/) gitlab = line;
      }
    }

    # Экранируем кавычки для jq
    gsub(/"/, "\\\"", title);
    gsub(/"/, "\\\"", sppr);
    gsub(/"/, "\\\"", author);
    gsub(/"/, "\\\"", gitlab);

    # Передаем переменные в jq
    system("jq -n \
      --arg t \"**" title "**\" \
      --arg s \"" (sppr ? sppr : "") "\" \
      --arg a \"" author "\" \
      --arg g \"" (gitlab ? gitlab : "") "\" \
      '\''{title: $t, sppr: $s, author: $a, gitlab: $g}'\''");
  }
')

# Собираем все JSON-объекты в один массив
echo "$json_objects" | jq -s '.' > "$repo_path/commits.json"
echo "Результаты сохранены в $repo_path/commits.json"

# Копируем результат на сетевой ресурс
network_path="//ukm-sapp108/artifacts/origin/develop"
echo "Копирование файла на сетевой ресурс: $network_path"

# Проверяем, существует ли директория, и создаем ее, если нет
if ! mkdir -p "$network_path"; then
  echo "Ошибка: не удалось создать директорию на сетевом ресурсе. Проверьте доступ."
  exit 1
fi

# Копируем файл с перезаписью
if ! cp "$repo_path/commits.json" "$network_path/commits.json"; then
  echo "Ошибка: не удалось скопировать файл. Проверьте права на запись."
  exit 1
fi

echo "Файл успешно скопирован на сетевой ресурс."
echo "Скрипт выполнен."