import csv
import io
import math
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import MetaData, Table, create_engine, inspect, select
from sqlalchemy.engine import URL, Engine, make_url

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 5_000
MAX_COLUMNS = 64
EXAMPLES = {"Iris": "Iris.dat", "Glass": "glass.dat", "Yacht": "yacht.dat"}


def read_delimited(content: bytes, delimiter: str = ",") -> tuple[list[str], list[list[str]]]:
    reader = csv.reader(io.StringIO(content.decode("utf-8-sig")), delimiter=delimiter, strict=True)
    names = next(reader, [])
    validate_names(names)
    rows: list[list[str]] = []
    for row in reader:
        if len(row) != len(names):
            raise ValueError(f"Wrong number of fields on line {len(rows) + 2}")
        rows.append(row)
        if len(rows) > MAX_ROWS:
            raise ValueError("Too many rows")
    if not rows:
        raise ValueError("Empty dataset")
    return names, rows


def validate_names(names: list[str]) -> None:
    if (
        not names
        or len(names) > MAX_COLUMNS
        or len(set(names)) != len(names)
        or any(not name.strip() or any(char in name for char in "\t\n\r") for name in names)
    ):
        raise ValueError("Invalid column names or too many columns")


def numbers(
    names: list[str],
    rows: list[list[str]],
    attributes: list[str],
) -> list[list[float]]:
    if len(set(attributes)) != len(attributes) or not set(attributes).issubset(names):
        raise ValueError("Selected attributes must be distinct and present")
    indices = [names.index(name) for name in attributes]
    result = []
    for index, row in enumerate(rows, start=1):
        output = []
        for column in indices:
            try:
                value = float(row[column])
                if not math.isfinite(value):
                    raise ValueError
            except ValueError:
                raise ValueError(
                    f"Missing or invalid number in row {index}, column {names[column]}"
                ) from None
            output.append(value)
        result.append(output)
    return result


@contextmanager
def database(path: Path | None) -> Iterator[Engine]:
    if path:
        url = URL.create("sqlite", database=f"file:{path}", query={"mode": "ro", "uri": "true"})
    else:
        setting = os.getenv("SAMPLER_POSTGRES_URL")
        if not setting:
            raise ValueError("PostgreSQL connection is unavailable")
        url = make_url(setting)
        if url.get_backend_name() != "postgresql":
            raise ValueError("Expected a PostgreSQL connection")
        url = url.set(drivername="postgresql+psycopg")
    options = (
        {}
        if path
        else {
            "connect_timeout": 5,
            "client_encoding": "UTF8",
            "options": "-c statement_timeout=5000 -c default_transaction_read_only=on",
        }
    )
    engine = create_engine(url, connect_args=options)
    try:
        yield engine
    finally:
        engine.dispose()


def list_tables(path: Path | None) -> list[str]:
    with database(path) as engine:
        return inspect(engine).get_table_names()


def read_table(path: Path | None, table_name: str) -> tuple[list[str], list[list[str]]]:
    with database(path) as engine, engine.connect() as connection:
        if table_name not in inspect(connection).get_table_names():
            raise ValueError("Unknown table")
        table = Table(table_name, MetaData(), autoload_with=connection, resolve_fks=False)
        names = list(table.columns.keys())
        validate_names(names)
        order = list(table.primary_key.columns) or list(table.columns)
        statement = select(table).order_by(*order).limit(MAX_ROWS + 1)
        rows = []
        for row in connection.execute(statement):
            rows.append(["" if value is None else str(value) for value in row])
        if not rows or len(rows) > MAX_ROWS:
            raise ValueError("Table is empty or exceeds the row limit")
        return names, rows
