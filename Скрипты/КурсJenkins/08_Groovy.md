# Урок 8. Groovy для самостоятельной разработки

[Маршрут курса](README.md) · [Предыдущий урок](07_РазборUniversalBuilder.md) · [Следующий урок](09_Shared_Library.md)

Джоба получает несколько ответов с формы. Код превращает их в план, например «собрать конфигурацию и расширение для develop». Когда план можно вычислить отдельно от Jenkins, его легко проверить десятком быстрых локальных запусков.

## Значения, условия и функции

`def` позволяет Groovy определить тип значения. У параметров методов удобно писать явные типы, если они описывают договоренность с вызывающим кодом. `return` делает место возврата понятным. Булево значение `false`, пустая строка, пустой список, ноль и `null` ведут себя как ложь в условии. Оператор `?:` тоже пользуется этим правилом. Для проверки только отсутствия используйте `value == null`. [Спецификация Groovy](https://groovy-lang.org/documentation.html)

Сохраните пример как `groovy-basics.groovy` и выполните `groovy groovy-basics.groovy`. При успехе выводится `PASS`. В Jenkins такой расчет можно поместить в метод перед `pipeline` и вызвать из `script`.

```groovy local
String selection(boolean cf, boolean cfe) {
    if (cf && cfe) {
        return 'both'
    }
    return cf ? 'cf' : (cfe ? 'cfe' : 'none')
}

boolean readFlag(Map settings, String key, boolean fallback) {
    def value = settings[key]
    if (value == null) {
        return fallback
    }
    if (!(value instanceof Boolean)) {
        throw new IllegalArgumentException("${key} must be a Boolean")
    }
    return value
}

assert selection(false, false) == 'none'
assert selection(true, false) == 'cf'
assert selection(false, true) == 'cfe'
assert selection(true, true) == 'both'
assert readFlag([backup: false], 'backup', true) == false
assert readFlag([:], 'backup', true) == true
assert ('false' ? true : false) // nonempty string
assert !('false'.toBoolean()) // explicit text conversion
println 'PASS'
```

Назовите разницу между `params.NEED_BACKUP` и `env.NEED_BACKUP`. Параметр типа `booleanParam` приходит как Boolean. Переменная окружения приходит как строка, поэтому в условии сравнивайте ее с `'true'` или явно преобразуйте. Выражение `settings.backup ?: true` превратит явное `false` в `true` и может включить действие, которое пользователь выключил.

## Строки и передача параметров

`'develop'` — обычная строка. `"Ветка ${branch}"` подставляет значение при построении строки. `'''...'''` сохраняет несколько строк и оставляет переменные оболочки для самой оболочки. Если переменная нужна дочернему процессу, передайте значение через `withEnv`. Для секретов используется `withCredentials`, а для выбранной программы и подкоманды — фиксированный список допустимых действий.

| Где выполняется выражение | Что встретится в коде |
|---|---|
| Groovy | `"Ветка ${branch}"` и `params.BRANCH_NAME` |
| Windows `cmd.exe` | `%ERP_BRANCH%` и `"%ERP_BRANCH%"` для обычного аргумента |
| POSIX shell | `"$ERP_BRANCH"` |
| OneScript | `ПолучитьПеременнуюСреды("ERP_BRANCH")` |

Кавычки вокруг аргумента решают проблему пробелов для обычного ввода. Для команд сначала ограничьте допустимый ввод и используйте инструменты, которые принимают значения отдельно от текста команды. Переход от одной оболочки к другой меняет правила разбора аргументов. [Использование Jenkinsfile](https://www.jenkins.io/doc/book/pipeline/jenkinsfile/)

## Списки, словари и замыкания

Список хранит элементы по порядку. Словарь хранит значения по ключу. Для ключа из переменной используйте `entry[key]`. Замыкание — фрагмент кода, который можно передать методу для обработки каждого элемента. `find` выбирает первое совпадение, `findAll` возвращает все совпадения, `collect` преобразует каждый элемент, `each` выполняет действие. При отсутствии совпадения `find` возвращает `null`. Оператор `?.` позволяет получить свойство, только когда объект существует.

```groovy local
def entries = [
    [id: 'qa-01', address: 'TEST:1541|ERP_QA_01', enabled: true],
    [id: 'qa-02', address: 'TEST:1541|ERP_QA_02', enabled: false]
]

def ids = entries.findAll { entry -> entry.enabled }
                 .collect { entry -> entry.id }
assert ids == ['qa-01']
assert entries.find { it.id == 'qa-03' }?.address == null
assert entries.every { it.address ==~ /[A-Z]+:[0-9]+[|][A-Z0-9_]+/ }

def valueById = entries.collectEntries { entry ->
    [(entry.id): entry.address]
}
assert valueById['qa-02'] == 'TEST:1541|ERP_QA_02'
```

`==~` проверяет всю строку, `=~` создает объект поиска совпадений. Если пайплайн должен пережить паузу, храните простой итог проверки вроде Boolean. Объект поиска может оказаться непригодным для сохранения состояния сборки. [Ограничения CPS](https://www.jenkins.io/doc/book/pipeline/cps-method-mismatches/)

## От значения к контракту

Подумайте, какой результат удобен следующему этапу. Для задачи с артефактами достаточно словаря из строк и флажков, например `[version: 1, kind: 'cf', dryRun: true]`. Согласуйте заранее, какие поля обязательны, какие типы читатель должен проверить и какие старые версии он принимает. Значения из `readJSON(..., returnPojo: true)` в Jenkins удобно передавать дальше как списки и словари. Из них можно собрать новый словарь, содержащий только нужные поля.

```groovy local
Map plan(Map input) {
    def kind = input.kind
    if (!(kind in ['cf', 'cfe', 'both', 'none'])) {
        throw new IllegalArgumentException('Bad kind')
    }
    if (!(input.dryRun instanceof Boolean)) {
        throw new IllegalArgumentException('dryRun must be a Boolean')
    }
    return [version: 1, kind: kind, dryRun: input.dryRun]
}

assert plan([kind: 'cf', dryRun: false]).dryRun == false
try {
    plan([kind: 'cf', dryRun: 'false'])
    assert false : 'String was accepted'
} catch (IllegalArgumentException ex) {
    assert ex.message == 'dryRun must be a Boolean'
}
```

Метод, который только преобразует вход, можно проверять в обычном Groovy. Метод, который вызывает `bat` или `copyArtifacts`, проверяйте дополнительно в Jenkins. Там есть агент, плагины, права и механизм продолжения сборки.

## Задание и самопроверка

1. Добавьте третий включенный драфт. Получите список включенных ID, сохранив порядок исходного списка.
2. В `plan` добавьте строку `ref`. Принимайте только непустое значение после `trim()`. Дополните пример проверкой разрешенного значения и строки из пробелов.
3. Объясните другому человеку, чем различаются сообщение об ошибке и возвращенное значение. Затем покажите, что получит вызывающий код для `dryRun: false`, `dryRun: 'false'` и отсутствующего `dryRun`.

<details>
<summary>Ответы для самопроверки</summary>

Если добавить `qa-03` после отключенного `qa-02`, фильтр вернет `['qa-01', 'qa-03']`. В `plan` сначала проверьте `input.ref instanceof String`, затем используйте `input.ref.trim()` и остановите обработку пустого результата. Для первого варианта `dryRun` метод вернет Boolean `false`. Для строки и отсутствующего поля он выбросит исключение. Вызывающий код может обработать исключение или дать ему остановить этап Jenkins.

</details>

[Дальше — собственная Shared Library](09_Shared_Library.md)
