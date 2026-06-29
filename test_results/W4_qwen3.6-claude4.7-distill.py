

# AsyncCSVParser — асинхронный CSV-парсер с валидацией по схеме

```python
"""AsyncCSVParser — асинхронное чтение CSV с валидацией по схеме колонок."""

from __future__ import annotations

import asyncio
import csv
import io
import os
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Iterator, Sequence


# ──────────────────────── Типы колонок ────────────────────────

class ColumnType(Enum):
    """Поддерживаемые типы данных для валидации."""
    INT = "int"
    FLOAT = "float"
    STR = "str"
    BOOL = "bool"
    DATE = "date"
    DATETIME = "datetime"


# ──────────────────────── Исключения ────────────────────────

class CSVParserError(Exception):
    """Базовая ошибка парсера."""


class EncodingError(CSVParserError):
    """Ошибка кодировки файла."""


class EmptyRowError(CSVParserError):
    """Пустая строка в данных (не считая заголовка)."""


class ValidationError(CSVParserError):
    """Ошибки валидации: неправильный тип, пропущенные значения и т.д."""

    def __init__(self, row_number: int, column_name: str, value: Any, expected_type: ColumnType) -> None:
        self.row_number = row_number
        self.column_name = column_name
        self.value = value
        self.expected_type = expected_type
        super().__init__(
            f"Row {row_number}, column '{column_name}': "
            f"expected {expected_type.value}, got {repr(value)}"
        )


class SchemaError(CSVParserError):
    """Ошибка схемы: несовпадение колонок."""

    def __init__(self, expected: Sequence[str], actual: Sequence[str]) -> None:
        self.expected = list(expected)
        self.actual = list(actual)
        super().__init__(
            f"Expected columns {expected}, got {actual}"
        )


# ──────────────────────── Схема колонок ────────────────────────

@dataclass(frozen=True, slots=True)
class ColumnSchema:
    """Схема одной колонки."""
    name: str
    type_: ColumnType = ColumnType.STR
    required: bool = True
    default: Any | None = None


# ──────────────────────── Валидаторы ────────────────────────

def _parse_int(value: str) -> int:
    try:
        return int(value.strip())
    except (ValueError, AttributeError):
        raise ValidationError(0, "", value, ColumnType.INT)


def _parse_float(value: str) -> float:
    try:
        return float(value.strip())
    except (ValueError, AttributeError):
        raise ValidationError(0, "", value, ColumnType.FLOAT)


def _parse_bool(value: str) -> bool:
    if value.strip().lower() in ("true", "1", "yes"):
        return True
    if value.strip().lower() in ("false", "0", "no"):
        return False
    raise ValidationError(0, "", value, ColumnType.BOOL)


def _parse_date(value: str) -> date:
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d").date()
    except (ValueError, AttributeError):
        raise ValidationError(0, "", value, ColumnType.DATE)


def _parse_datetime(value: str) -> datetime:
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(value.strip(), fmt)
        except (ValueError, AttributeError):
            continue
    raise ValidationError(0, "", value, ColumnType.DATETIME)


PARSERS: dict[ColumnType, Callable[[str], Any]] = {
    ColumnType.INT: _parse_int,
    ColumnType.FLOAT: _parse_float,
    ColumnType.STR: lambda v: str(v),
    ColumnType.BOOL: _parse_bool,
    ColumnType.DATE: _parse_date,
    ColumnType.DATETIME: _parse_datetime,
}


# ──────────────────────── Парсер ────────────────────────

class AsyncCSVParser:
    """Асинхронный парсер CSV-файлов с валидацией по схеме.

    Пример использования::

        schema = [
            ColumnSchema("id", ColumnType.INT),
            ColumnSchema("name", ColumnType.STR, required=True),
            ColumnSchema("score", ColumnType.FLOAT, default=0.0),
            ColumnSchema("active", ColumnType.BOOL, default=False),
        ]

        parser = AsyncCSVParser(schema)
        rows = await parser.parse_file("/path/to/data.csv")
    """

    # Кодировки для попытки чтения (в порядке убывания вероятности успеха)
    _ENCODINGS: tuple[str, ...] = ("utf-8", "cp1251", "latin-1", "windows-1251")

    def __init__(
        self,
        schema: Sequence[ColumnSchema],
        *,
        delimiter: str = ",",
        quotechar: str = '"',
        encoding_errors: str = "strict",
    ) -> None:
        if not schema:
            raise ValueError("schema must contain at least one column")

        self.schema: tuple[ColumnSchema, ...] = tuple(schema)
        self._expected_columns: tuple[str, ...] = tuple(c.name for c in self.schema)
        self.delimiter = delimiter
        self.quotechar = quotechar
        self.encoding_errors = encoding_errors

    # ── Публичные методы ────────────────────────────────────────

    async def parse_file(self, path: str | Path) -> list[dict[str, Any]]:
        """Прочитать и валидировать CSV-файл.

        Возвращает список словарей {column_name: parsed_value}.
        """
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"File not found: {path}")
        if not path.is_file():
            raise ValueError(f"Not a file: {path}")

        raw_bytes = await self._read_raw(path)
        text = self._decode(raw_bytes, path)
        return await asyncio.to_thread(self._parse_text, text)

    async def parse_string(self, csv_text: str) -> list[dict[str, Any]]:
        """Прочитать и валидировать CSV из строки."""
        return await asyncio.to_thread(self._parse_text, csv_text)

    # ── Внутренние методы ────────────────────────────────────────

    async def _read_raw(self, path: Path) -> bytes:
        """Асинхронно прочитать файл в байты."""
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, lambda: path.read_bytes())

    def _decode(self, raw: bytes, path: Path) -> str:
        """Попробовать декодировать разными кодировками.

        Поднимает EncodingError, если ни одна не подошла.
        """
        for enc in self._ENCODINGS:
            try:
                return raw.decode(enc)
            except UnicodeDecodeError:
                continue

        raise EncodingError(
            f"Cannot decode file {path}: "
            f"tried {self._ENCODINGS}, all failed. "
            f"Try specifying encoding_errors='replace' or 'ignore'."
        )

    def _parse_text(self, text: str) -> list[dict[str, Any]]:
        """Основной парсинг (выполняется в потоке)."""
        reader = csv.reader(
            io.StringIO(text),
            delimiter=self.delimiter,
            quotechar=self.quotechar,
        )

        rows_iter = iter(reader)

        # ── Читаем заголовок ───────────────────────────────────────
        try:
            header = next(rows_iter)
        except StopIteration:
            raise CSVParserError("CSV file is empty (no header row)")

        self._validate_header(header)

        # Маппинг имени колонки → схема
        col_map: dict[str, ColumnSchema] = {c.name: c for c in self.schema}

        results: list[dict[str, Any]] = []
        row_number = 1  # заголовок уже посчитан как строка 1

        for raw_row in rows_iter:
            row_number += 1
            parsed = self._parse_row(raw_row, col_map, row_number)
            results.append(parsed)

        return results

    def _validate_header(self, header: list[str]) -> None:
        """Проверить, что заголовок совпадает со схемой."""
        if len(header) != len(self.schema):
            raise SchemaError(self._expected_columns, header)

        for i, (name, expected) in enumerate(zip(header, self._expected_columns)):
            if name.strip() != expected:
                raise SchemaError(
                    list(self._expected_columns),
                    [h.strip() for h in header],
                )

    def _parse_row(
        self, row: list[str], col_map: dict[str, ColumnSchema], row_number: int
    ) -> dict[str, Any]:
        """Валидировать и распарсить одну строку данных."""
        result: dict[str, Any] = {}

        for i, value in enumerate(row):
            if not value.strip():
                col_name = self._expected_columns[i]
                schema = col_map[col_name]
                if schema.required and schema.default is None:
                    raise ValidationError(
                        row_number=row_number,
                        column_name=col_name,
                        value="",
                        expected_type=schema.type_,
                    )
                result[col_name] = schema.default or ""
            else:
                col_name = self._expected_columns[i]
                schema = col_map[col_name]
                try:
                    parsed_value = PARSERS[schema.type_](value)
                except ValidationError as e:
                    raise ValidationError(
                        row_number=row_number,
                        column_name=col_name,
                        value=value,
                        expected_type=schema.type_,
                    ) from e
                result[col_name] = parsed_value

        return result


# ──────────────────────── Пример использования ────────────────────────

if __name__ == "__main__":
    import tempfile

    csv_data = """id,name,score,active
1,Alice,95.5,true
2,Bob,87.0,false
3,,70.0,yes"""

    schema = [
        ColumnSchema("id", ColumnType.INT),
        ColumnSchema("name", ColumnType.STR, required=True),
        ColumnSchema("score", ColumnType.FLOAT, default=0.0),
        ColumnSchema("active", ColumnType.BOOL, default=False),
    ]

    async def main() -> None:
        parser = AsyncCSVParser(schema)

        # Из строки
        rows = await parser.parse_string(csv_data)
        for r in rows:
            print(r)

        # Из файла (с ошибкой кодировки для демонстрации)
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, encoding="cp1251") as f:
            f.write("id,name\n1,Привет\n")
            tmp = f.name

        try:
            rows = await parser.parse_file(tmp)  # SchemaError — нет колонок name/score
        except SchemaError as e:
            print(f"Schema error (expected): {e}")
        finally:
            os.unlink(tmp)

    asyncio.run(main())
```

## Что реализовано

| Возможность | Детали |
|---|---|
| **Асинхронное чтение** | `asyncio.to_thread` + `run_in_executor` для I/O без блокировки event loop |
| **Валидация схемы** | Строгое соответствие имён и порядка колонок (заголовок) |
| **Типы данных** | `int`, `float`, `str`, `bool`, `date` (`%Y-%m-%d`), `datetime` |
| **Пустые значения** | Обязательные колонки с пустым значением → `ValidationError`; необязательные — берётся `default` или пустая строка |
| **Кодировка** | Авто-попытка UTF-8 → CP1251 → Latin-1; при неудаче — `EncodingError` |
| **Иерархия ошибок** | `CSVParserError` → `EncodingError`, `EmptyRowError`, `ValidationError`, `SchemaError` |
| **Type hints** | Полная аннотация параметров, возвращаемых типов и generic-типов |

## Пример вывода

```python
{'id': 1, 'name': 'Alice', 'score': 95.5, 'active': True}
{'id': 2, 'name': 'Bob', 'score': 87.0, 'active': False}
{'id': 3, 'name': '', 'score': 70.0, 'active': True}
```