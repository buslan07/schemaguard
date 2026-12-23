"""The command-line interface.

Exit codes: 0 - clean, 1 - findings at or above --fail-on, 2 - usage error, a file that
cannot be checked, or an internal error.
"""

import sys
import traceback
from dataclasses import replace
from io import TextIOWrapper
from pathlib import Path
from typing import Annotated, NoReturn

import typer

from schemaguard import __version__
from schemaguard.config import (
    DEFAULT_TARGET_VERSION,
    SUPPORTED_VERSIONS,
    Config,
    ConfigError,
    FailOn,
    load_config,
)
from schemaguard.discovery import find_files
from schemaguard.linter import lint_files
from schemaguard.reporters import RENDERERS, OutputFormat
from schemaguard.rule_docs import render_rule
from schemaguard.rules import all_rules

EXIT_FINDINGS = 1
EXIT_ERROR = 2

app = typer.Typer(
    name="schemaguard",
    help="Find dangerous PostgreSQL migrations before they reach production.",
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_enable=False,
    rich_markup_mode=None,
)


def _show_version(value: bool) -> None:
    if value:
        typer.echo(f"schemaguard {__version__}")
        raise typer.Exit


@app.callback()
def _options(
    version: Annotated[
        bool,
        typer.Option("--version", callback=_show_version, is_eager=True, help="Show the version."),
    ] = False,
) -> None:
    pass


@app.command()
def check(
    paths: Annotated[
        list[Path],
        typer.Argument(exists=True, help="SQL files, or directories to search for *.sql files."),
    ],
    output_format: Annotated[
        OutputFormat, typer.Option("--format", "-f", help="Report format.")
    ] = OutputFormat.TEXT,
    output: Annotated[
        Path | None,
        typer.Option(
            "--output",
            "-o",
            dir_okay=False,
            help="Write the report to a file and show the text report on screen.",
        ),
    ] = None,
    fail_on: Annotated[
        FailOn | None,
        typer.Option(help="Lowest severity that leads to exit code 1.", show_default="error"),
    ] = None,
    target_version: Annotated[
        int | None,
        typer.Option(
            min=SUPPORTED_VERSIONS.start,
            max=SUPPORTED_VERSIONS.stop - 1,
            help="Major version of the production PostgreSQL server.",
            show_default=str(DEFAULT_TARGET_VERSION),
        ),
    ] = None,
    config_file: Annotated[
        Path | None,
        typer.Option("--config", help="Configuration file to use instead of searching for one."),
    ] = None,
) -> None:
    """Check migrations for operations that are dangerous in production."""
    base = Path.cwd()
    try:
        config = load_config(config_file, base)
    except ConfigError as error:
        _fail(str(error))
    config = _override(config, fail_on, target_version)

    files = find_files(paths, exclude=config.exclude, root=config.root)
    if not files:
        typer.echo("No SQL files to check.", err=True)
    report = lint_files(files, config, base)

    rendered = RENDERERS[output_format](report)
    if output is not None:
        try:
            output.write_text(rendered, encoding="utf-8", newline="\n")
        except OSError as error:
            _fail(f"cannot write {output}: {error.strerror or error}")
        rendered = RENDERERS[OutputFormat.TEXT](report)
    typer.echo(rendered, nl=False)

    if report.errors:
        raise typer.Exit(EXIT_ERROR)
    if any(config.fail_on.reached_by(finding.severity) for finding in report.findings):
        raise typer.Exit(EXIT_FINDINGS)


@app.command()
def rules() -> None:
    """List all rules with their default severity."""
    for rule in all_rules().values():
        typer.echo(f"{rule.id}  {rule.severity.value:<7}  {rule.name:<31}  {rule.summary}")


@app.command()
def explain(
    rule_id: Annotated[str, typer.Argument(metavar="ID", help="Rule ID, for example SG001.")],
) -> None:
    """Explain a rule: the risk, a safer alternative and its limitations."""
    rule = all_rules().get(rule_id.upper())
    if rule is None:
        _fail(f"unknown rule {rule_id}, see 'schemaguard rules'")
    typer.echo(render_rule(rule), nl=False)


def _override(config: Config, fail_on: FailOn | None, target_version: int | None) -> Config:
    return replace(
        config,
        fail_on=config.fail_on if fail_on is None else fail_on,
        target_version=config.target_version if target_version is None else target_version,
    )


def _fail(message: str) -> NoReturn:
    typer.echo(f"Error: {message}", err=True)
    raise typer.Exit(EXIT_ERROR)


def main() -> None:
    """Entry point of the ``schemaguard`` command."""
    for stream in (sys.stdout, sys.stderr):
        # A legacy Windows console cannot show every character of an SQL identifier.
        if isinstance(stream, TextIOWrapper):
            stream.reconfigure(errors="backslashreplace")
    try:
        app()
    except Exception:
        # Python would exit with 1, which means "findings" here.
        traceback.print_exc()
        sys.exit(EXIT_ERROR)
