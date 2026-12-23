# SchemaGuard

A command-line linter that finds dangerous PostgreSQL migrations before they reach production.

English | [Русский](README.ru.md)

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

## Why

A migration that takes milliseconds on a development database can lock a large production table
for minutes. `CREATE INDEX` blocks writes, `SET NOT NULL` scans the table under an exclusive lock,
and a new column with a volatile default rewrites every row. Nothing in the SQL looks wrong, so
these problems are easy to miss in review.

SchemaGuard reads the SQL files, reports such statements and suggests a safer way to do the same
thing. It does not connect to a database.

- It uses PostgreSQL's own grammar through [pglast](https://github.com/lelit/pglast), not regular
  expressions over SQL.
- It follows the migration from top to bottom. An index on a table created in the same file is
  fine, and so is `SET NOT NULL` after a validated `CHECK` constraint.
- It takes the PostgreSQL version into account: `ADD COLUMN ... DEFAULT 0` rewrites the table on
  version 10, but not on 11 and later.
- It writes text, JSON and SARIF 2.1.0 for GitHub code scanning.

## Installation

SchemaGuard is not published on PyPI. The PyPI package called `schemaguard` is an unrelated
project, so do not run `pip install schemaguard`.

Install it from a clone of this repository with Python 3.11 or newer:

```console
$ python -m venv .venv
$ source .venv/bin/activate        # Windows: .venv\Scripts\activate
$ pip install .
$ schemaguard --version
schemaguard 0.1.0
```

## Usage

```console
$ schemaguard check migrations/                      # all *.sql files in a directory
$ schemaguard check a.sql b.sql --fail-on warning    # fail on warnings too
$ schemaguard check migrations/ --target-version 12  # version of the production server
$ schemaguard check migrations/ --format sarif --output schemaguard.sarif
$ schemaguard rules                                  # list the rules
$ schemaguard explain SG007                          # risk, alternative and limitations
```

With `--output` the report goes to the file and the text report is still printed.

| Exit code | Meaning |
| --- | --- |
| 0 | No findings at or above `--fail-on` (default: `error`) |
| 1 | At least one finding at or above `--fail-on` |
| 2 | Wrong usage or configuration, a file that cannot be read or parsed, an invalid suppression comment, or an internal error |

Code 2 wins over code 1: an incomplete check must not look like a complete one.

## Rules

<!-- rules:start -->
| ID | Name | Severity | What it finds |
| --- | --- | --- | --- |
| [SG001](docs/rules/SG001.md) | `drop-table-or-column` | error | Dropping a table or column loses data and breaks code that still uses it. |
| [SG002](docs/rules/SG002.md) | `index-without-concurrently` | error | CREATE INDEX without CONCURRENTLY blocks writes while the index is built. |
| [SG003](docs/rules/SG003.md) | `concurrently-in-transaction` | error | CONCURRENTLY commands fail inside a transaction block. |
| [SG004](docs/rules/SG004.md) | `not-null-column-without-default` | error | Adding a NOT NULL column without a default fails if the table has rows. |
| [SG005](docs/rules/SG005.md) | `add-column-rewrites-table` | error | Some new columns force PostgreSQL to rewrite the whole table. |
| [SG006](docs/rules/SG006.md) | `change-column-type` | error | Changing a column type usually rewrites the table and its indexes. |
| [SG007](docs/rules/SG007.md) | `set-not-null` | error | SET NOT NULL scans the whole table while blocking reads and writes. |
| [SG008](docs/rules/SG008.md) | `constraint-without-not-valid` | error | A foreign key or CHECK without NOT VALID scans the table while blocking writes. |
| [SG009](docs/rules/SG009.md) | `constraint-builds-index` | error | PRIMARY KEY, UNIQUE and EXCLUDE build an index while blocking reads and writes. |
| [SG010](docs/rules/SG010.md) | `rename-table-or-column` | error | Renaming a table or column breaks the application version that is still running. |
| [SG011](docs/rules/SG011.md) | `update-delete-without-where` | error | UPDATE or DELETE without WHERE changes every row in one transaction. |
| [SG012](docs/rules/SG012.md) | `missing-lock-timeout` | warning | Without lock_timeout a blocked migration can make all queries on a table wait. |
<!-- rules:end -->

Each page explains the risk, shows a safer alternative and lists the limitations of the rule.
Lock behaviour was checked against the PostgreSQL documentation, which every page links to.

## Configuration

SchemaGuard looks for `schemaguard.toml`, or a `[tool.schemaguard]` table in `pyproject.toml`, in
the current directory and its parents up to the repository root. The nearest one is used. All
settings are optional:

```toml
# schemaguard.toml
target-version = 15          # 10 to 18, default 15
assume-transaction = false   # true if your tool wraps each file in a transaction
fail-on = "error"            # error, warning, info or never
disable = ["SG010"]
exclude = ["legacy/", "*.down.sql"]   # .gitignore syntax, relative to this file

[severity]
SG012 = "error"
```

Unknown settings and rule IDs are errors, so a typo cannot silently turn off a check. Command-line
options override the file. `exclude` also applies to files named on the command line, because
pre-commit passes every changed file.

### Suppressing a finding

Name the rule in a comment, preferably with a reason:

```sql
-- schemaguard:ignore SG001 -- not read since the previous release
ALTER TABLE orders DROP COLUMN total;

DROP TABLE old_a, old_b; -- schemaguard:ignore SG001, SG012
```

A comment on its own line before a statement covers the whole statement. Inside a statement it
covers the next line, and after code it covers its own line. A comment without a rule ID is an
error.

## Continuous integration

The examples use `OWNER/schemaguard` and `REF` as placeholders for the repository that hosts your
copy and the tag or commit to use.

GitHub Actions, with the results shown in code scanning:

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

The action also accepts `fail-on`, `config` and `python-version`. `paths` takes one path per line.

[pre-commit](https://pre-commit.com):

```yaml
repos:
  - repo: https://github.com/OWNER/schemaguard
    rev: REF
    hooks:
      - id: schemaguard
```

## Architecture

```mermaid
flowchart LR
    CLI[cli.py] --> Config[config.py<br>settings]
    CLI --> Discovery[discovery.py<br>files, exclude]
    CLI --> Linter[linter.py]
    Linter --> Source[source.py<br>decoding, line numbers]
    Linter --> Parsing[parsing.py<br>pglast, positions]
    Linter --> Suppressions[suppressions.py<br>comments]
    Linter --> Rules[rules/sg*.py]
    Rules -. ask .-> Context[context.py<br>new tables, transaction,<br>lock_timeout, constraints]
    Linter -- applies each statement --> Context
    CLI --> Reporters[reporters/<br>text, JSON, SARIF]
```

For each statement the linter first asks every rule for violations and then applies the statement
to the context. A rule therefore sees the state of the database just before its statement runs.

## Development

```console
$ uv sync
$ uv run pytest
$ uv run ruff check .
$ uv run ruff format --check .
$ uv run mypy
```

### Adding a rule

1. Create `src/schemaguard/rules/sg013_short_name.py` with a class that extends `Rule`, has the
   `@register` decorator and defines the metadata and `check()`. Modules named `sg*.py` are found
   automatically. `sg006_change_column_type.py` is a short example.
2. Add `tests/rules/test_sg013.py` with SQL that must be reported and SQL that must not.
3. Run `uv run python scripts/generate_docs.py` to update the rule pages and the table above.

The test suite also checks that the metadata is complete, that the unsafe example of every rule is
reported, that its safe example is clean, and that the generated pages are up to date.

## Design decisions

- **PostgreSQL's grammar instead of a generic SQL parser.** pglast wraps the parser of PostgreSQL
  18, so valid syntax is understood and the tree has the details that rules need. The price is a
  native dependency and its license, see [License](#license).
- **Positions from the token stream.** The PostgreSQL tree has no location for the single actions
  of an `ALTER TABLE`. SchemaGuard finds them in the tokens to report the exact line.
- **No database connection.** The linter works in any CI job and needs no credentials. In return it
  cannot know table sizes, current column types or existing constraints.
- **One file is one unit.** Files are checked independently, so the result does not depend on which
  other files are passed.
- **`lock_timeout` is a warning.** It matters, but many teams set it outside the migration files.
- **Documentation comes from the code.** `explain`, the SARIF help texts and `docs/rules` use the
  same metadata.

## Limitations

- Only plain SQL is supported. Files with `psql` commands such as `\connect`, `COPY ... FROM stdin`
  data or template placeholders fail to parse and lead to exit code 2.
- Up and down migrations in one file (dbmate, goose) are read as one script, so the down part is
  reported as well.
- SQL inside `DO` blocks, function bodies and `EXECUTE` strings is not analysed.
- Names without a schema are treated as `public`; `search_path` is ignored. `CREATE TABLE IF NOT
  EXISTS` is assumed to create the table. `ROLLBACK TO SAVEPOINT` does not undo anything.
- Every type change is reported, because the old type is unknown (SG006). Volatile user-defined
  functions are not recognised (SG005).
- `TRUNCATE`, `DROP SCHEMA` and `DROP DATABASE` are not reported as data loss.
- An expression with many thousands of nested operators can crash the native parser. The process
  then ends with an error code, not with a clean result.

## Roadmap

Ideas, not promises:

- `up` and `down` sections of dbmate and goose files
- a rule for `TRUNCATE` and `DROP SCHEMA ... CASCADE`
- a report of suppression comments that are no longer needed

## License

SchemaGuard's own code is available under the [MIT License](LICENSE).

Its dependency pglast is licensed under GPL-3.0-or-later. It is not bundled here; the installer
downloads it. If you distribute a product that includes SchemaGuard together with pglast, the terms
of the GPL apply to that combination.
