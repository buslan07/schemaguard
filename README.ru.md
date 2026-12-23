# SchemaGuard

Консольный линтер, который находит опасные миграции PostgreSQL до того, как они попадут в
production.

[English](README.md) | Русский

```console
$ schemaguard check examples/migrations/002_add_status.sql
examples/migrations/002_add_status.sql:1:1: warning SG012 ALTER TABLE may wait for its lock forever: lock_timeout is not set
    help: start the migration with SET lock_timeout = '5s'
examples/migrations/002_add_status.sql:2:5: error SG004 adding required column "status" without a default fails if table "orders" has rows
    help: add a constant DEFAULT, or add the column as nullable and backfill it
examples/migrations/002_add_status.sql:3:5: error SG005 the volatile default gen_random_uuid() in column "token" rewrites table "orders"
    help: add the column without a default, then SET DEFAULT and backfill in batches
examples/migrations/002_add_status.sql:5:1: error SG002 building this index blocks writes to table "orders"
    help: use CREATE INDEX CONCURRENTLY, outside a transaction

3 errors, 1 warning in 1 file
```

## Зачем это нужно

Миграция, которая на базе разработчика выполняется за миллисекунды, в production может на минуты
заблокировать большую таблицу. `CREATE INDEX` блокирует запись, `SET NOT NULL` сканирует таблицу под
эксклюзивной блокировкой, а новый столбец с изменчивым (volatile) значением по умолчанию
переписывает каждую строку. В самом SQL ничего подозрительного не видно, поэтому на ревью такое
легко пропустить.

SchemaGuard читает SQL-файлы, сообщает о таких командах и подсказывает более безопасный способ. К
базе данных он не подключается.

- Использует грамматику самого PostgreSQL через [pglast](https://github.com/lelit/pglast), а не
  регулярные выражения по тексту SQL.
- Проходит миграцию сверху вниз. Индекс на таблице, созданной в этом же файле, не считается
  ошибкой, как и `SET NOT NULL` после проверенного ограничения `CHECK`.
- Учитывает версию PostgreSQL: `ADD COLUMN ... DEFAULT 0` переписывает таблицу в версии 10, но не в
  11 и новее.
- Выводит отчёт в виде текста, JSON и SARIF 2.1.0 для GitHub code scanning.

## Установка

SchemaGuard не опубликован на PyPI. Пакет `schemaguard` на PyPI — это другой, не связанный с ним
проект, поэтому не запускайте `pip install schemaguard`.

Установка из клона репозитория, нужен Python 3.11 или новее:

```console
$ python -m venv .venv
$ source .venv/bin/activate        # Windows: .venv\Scripts\activate
$ pip install .
$ schemaguard --version
schemaguard 0.1.0
```

## Использование

```console
$ schemaguard check migrations/                      # все файлы *.sql в каталоге
$ schemaguard check a.sql b.sql --fail-on warning    # ошибка и при предупреждениях
$ schemaguard check migrations/ --target-version 12  # версия сервера в production
$ schemaguard check migrations/ --format sarif --output schemaguard.sarif
$ schemaguard rules                                  # список правил
$ schemaguard explain SG007                          # риск, альтернатива и ограничения
```

С `--output` отчёт записывается в файл, а текстовый отчёт всё равно выводится на экран.

| Код выхода | Значение |
| --- | --- |
| 0 | Нет замечаний уровня `--fail-on` и выше (по умолчанию `error`) |
| 1 | Есть хотя бы одно замечание уровня `--fail-on` или выше |
| 2 | Ошибка в аргументах или настройках, файл не удалось прочитать или разобрать, неверный комментарий подавления или внутренняя ошибка |

Код 2 важнее кода 1: неполная проверка не должна выглядеть как полная.

## Правила

| ID | Название | Уровень | Что находит |
| --- | --- | --- | --- |
| [SG001](docs/rules/SG001.md) | `drop-table-or-column` | error | Удаление таблицы или столбца: данные теряются, а код, который их использует, ломается |
| [SG002](docs/rules/SG002.md) | `index-without-concurrently` | error | `CREATE INDEX` без `CONCURRENTLY` блокирует запись на время построения индекса |
| [SG003](docs/rules/SG003.md) | `concurrently-in-transaction` | error | Команды `CONCURRENTLY` внутри транзакции завершаются ошибкой |
| [SG004](docs/rules/SG004.md) | `not-null-column-without-default` | error | Новый столбец `NOT NULL` без значения по умолчанию: ошибка, если в таблице есть строки |
| [SG005](docs/rules/SG005.md) | `add-column-rewrites-table` | error | Новый столбец, из-за которого переписывается вся таблица (например, `DEFAULT gen_random_uuid()`) |
| [SG006](docs/rules/SG006.md) | `change-column-type` | error | Смена типа столбца обычно переписывает таблицу и её индексы |
| [SG007](docs/rules/SG007.md) | `set-not-null` | error | `SET NOT NULL` сканирует всю таблицу и блокирует чтение и запись |
| [SG008](docs/rules/SG008.md) | `constraint-without-not-valid` | error | Внешний ключ или `CHECK` без `NOT VALID` сканирует таблицу и блокирует запись |
| [SG009](docs/rules/SG009.md) | `constraint-builds-index` | error | `PRIMARY KEY`, `UNIQUE` и `EXCLUDE` строят индекс и блокируют чтение и запись |
| [SG010](docs/rules/SG010.md) | `rename-table-or-column` | error | Переименование таблицы или столбца ломает ещё работающую версию приложения |
| [SG011](docs/rules/SG011.md) | `update-delete-without-where` | error | `UPDATE` или `DELETE` без `WHERE` меняет все строки в одной транзакции |
| [SG012](docs/rules/SG012.md) | `missing-lock-timeout` | warning | Без `lock_timeout` ожидающая миграция может остановить все запросы к таблице |

На странице каждого правила (на английском) описаны риск, безопасная альтернатива и ограничения.
Поведение блокировок сверено с документацией PostgreSQL, ссылки есть на каждой странице.

## Настройка

SchemaGuard ищет `schemaguard.toml` или таблицу `[tool.schemaguard]` в `pyproject.toml` в текущем
каталоге и выше, до корня репозитория. Используется ближайший файл. Все настройки необязательны:

```toml
# schemaguard.toml
target-version = 15          # от 10 до 18, по умолчанию 15
assume-transaction = false   # true, если инструмент миграций сам открывает транзакцию
fail-on = "error"            # error, warning, info или never
disable = ["SG010"]
exclude = ["legacy/", "*.down.sql"]   # синтаксис .gitignore, относительно этого файла

[severity]
SG012 = "error"
```

Неизвестные настройки и ID правил считаются ошибкой, чтобы опечатка не отключила проверку незаметно.
Параметры командной строки важнее файла. `exclude` действует и на файлы, указанные явно, потому что
pre-commit передаёт все изменённые файлы.

### Подавление замечания

Укажите правило в комментарии, желательно с причиной:

```sql
-- schemaguard:ignore SG001 -- не читается с прошлого релиза
ALTER TABLE orders DROP COLUMN total;

DROP TABLE old_a, old_b; -- schemaguard:ignore SG001, SG012
```

Комментарий на отдельной строке перед командой действует на всю команду, внутри команды — на
следующую строку, а после кода — на свою строку. Комментарий без ID правила считается ошибкой.

## Непрерывная интеграция

`OWNER/schemaguard` и `REF` в примерах нужно заменить на репозиторий с вашей копией и на тег или
коммит.

GitHub Actions с выводом результатов в code scanning:

```yaml
name: Migrations
on: pull_request

permissions:
  contents: read
  security-events: write

jobs:
  schemaguard:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: OWNER/schemaguard@REF
        with:
          paths: migrations
          format: sarif
          output: schemaguard.sarif
      - uses: github/codeql-action/upload-sarif@v4
        if: always()
        with:
          sarif_file: schemaguard.sarif
```

Action также принимает `fail-on`, `config` и `python-version`. В `paths` указывается по одному пути
на строку.

[pre-commit](https://pre-commit.com):

```yaml
repos:
  - repo: https://github.com/OWNER/schemaguard
    rev: REF
    hooks:
      - id: schemaguard
```

## Архитектура

```mermaid
flowchart LR
    CLI[cli.py] --> Config[config.py<br>настройки]
    CLI --> Discovery[discovery.py<br>файлы, exclude]
    CLI --> Linter[linter.py]
    Linter --> Source[source.py<br>чтение, номера строк]
    Linter --> Parsing[parsing.py<br>pglast, позиции]
    Linter --> Suppressions[suppressions.py<br>комментарии]
    Linter --> Rules[rules/sg*.py]
    Rules -. запрос .-> Context[context.py<br>новые таблицы, транзакция,<br>lock_timeout, ограничения]
    Linter -- применяет каждую команду --> Context
    CLI --> Reporters[reporters/<br>text, JSON, SARIF]
```

Для каждой команды линтер сначала опрашивает все правила, а затем применяет команду к контексту.
Поэтому правило видит состояние базы непосредственно перед выполнением команды.

## Разработка

```console
$ uv sync
$ uv run pytest
$ uv run ruff check .
$ uv run ruff format --check .
$ uv run mypy
```

### Как добавить правило

1. Создайте `src/schemaguard/rules/sg013_short_name.py` с классом-наследником `Rule` с декоратором
   `@register`, метаданными и методом `check()`. Модули `sg*.py` подключаются автоматически.
   Короткий пример — `sg006_change_column_type.py`.
2. Добавьте `tests/rules/test_sg013.py`: SQL, на который правило должно сработать, и SQL, на который
   не должно.
3. Запустите `uv run python scripts/generate_docs.py`, чтобы обновить страницы правил и таблицу в
   README.md. Таблицу в этом файле нужно дополнить вручную.

Тесты также проверяют, что метаданные заполнены, что на опасный пример правило срабатывает, что в
безопасном примере нет замечаний и что сгенерированные страницы актуальны.

## Проектные решения

- **Грамматика PostgreSQL вместо универсального парсера SQL.** pglast использует парсер
  PostgreSQL 18, поэтому понимает весь допустимый синтаксис и даёт нужные правилам подробности. Цена
  — нативная зависимость и её лицензия, см. раздел [Лицензия](#лицензия).
- **Позиции из потока токенов.** В дереве PostgreSQL нет позиций отдельных действий `ALTER TABLE`.
  SchemaGuard находит их по токенам, чтобы указать точную строку.
- **Без подключения к базе.** Линтер работает в любом CI и не требует паролей. Зато он не знает
  размеров таблиц, текущих типов столбцов и существующих ограничений.
- **Один файл — одна единица проверки.** Файлы проверяются независимо, и результат не зависит от
  того, какие ещё файлы переданы.
- **`lock_timeout` — предупреждение.** Он важен, но многие команды задают его вне файлов миграций.
- **Документация берётся из кода.** `explain`, справка в SARIF и `docs/rules` используют одни и те же
  метаданные.

## Ограничения

- Поддерживается только чистый SQL. Файлы с командами `psql` (`\connect`), данными `COPY ... FROM
  stdin` или шаблонами не разбираются, код выхода будет 2.
- Миграции up и down в одном файле (dbmate, goose) читаются как один скрипт, поэтому замечания будут
  и по части down.
- SQL внутри блоков `DO`, тел функций и строк `EXECUTE` не анализируется.
- Имена без схемы относятся к `public`, `search_path` не учитывается. Считается, что `CREATE TABLE IF
  NOT EXISTS` создаёт таблицу. `ROLLBACK TO SAVEPOINT` ничего не отменяет.
- Замечание выдаётся на любую смену типа, потому что старый тип неизвестен (SG006). Изменчивые
  пользовательские функции не распознаются (SG005).
- `TRUNCATE`, `DROP SCHEMA` и `DROP DATABASE` не отмечаются как потеря данных.
- Выражение с многими тысячами вложенных операторов может аварийно завершить нативный парсер. Процесс
  вернёт код ошибки, а не «чистый» результат.

## Планы

Идеи, а не обещания:

- секции `up` и `down` в файлах dbmate и goose;
- правило для `TRUNCATE` и `DROP SCHEMA ... CASCADE`;
- отчёт о комментариях подавления, которые больше не нужны.

## Лицензия

Собственный код SchemaGuard распространяется по [лицензии MIT](LICENSE).

Зависимость pglast распространяется по GPL-3.0-or-later. В репозиторий она не входит, её скачивает
установщик. Если вы распространяете продукт, в который входят SchemaGuard и pglast, к такому
сочетанию применяются условия GPL.
