Вот реализация класса `AsyncCSVParser` с асинхронным чтением CSV-файла, валидацией по схеме (типы колонок), обработкой ошибок и полными `type hints`.

```python
import asyncio
from typing import (
    Dict,
    List,
    Any,
    Optional,
    Callable,
    Type,
    Union,
    Tuple,
)
from pathlib import Path
import csv
import io
import codecs


class ValidationError(Exception):
    """Исключение для ошибок валидации."""
    def __init__(self, message: str, row_num: int, raw_row: Optional[str] = None):
        super().__init__(message)
        self.row_num = row_num
        self.raw_row = raw_row


class AsyncCSVParser:
    """
    Асинхронный парсер CSV-файлов с валидацией по заданной схеме типов колонок.

    Пример использования:
        parser = AsyncCSVParser(
            schema={
                "name": str,
                "age": int,
                "salary": float
            },
            required_columns={"name", "age"}
        )
        records = await parser.parse("data.csv")
    """

    def __init__(
        self,
        schema: Dict[str, Type[Any]],
        encoding: str = "utf-8",
        delimiter: str = ",",
        skip_blank_lines: bool = True,
        strict_mode: bool = False,
        required_columns: Optional[set] = None,
        custom_validators: Optional[Dict[str, Callable[[Any], bool]]] = None,
    ):
        """
        :param schema: Словарь {имя_колонки: тип}, определяющий ожидаемые типы данных.
        :param encoding: Кодировка файла (по умолчанию UTF-8).
        :param delimiter: Разделитель колонок (по умолчанию ',').
        :param skip_blank_lines: Пропускать ли пустые строки.
        :param strict_mode: Если True — выбрасывать исключение при наличии лишних колонок.
        :param required_columns: Множество обязательных колонок. По умолчанию все из схемы.
        :param custom_validators: Дополнительные валидаторы для конкретных полей (функции, возвращающие bool).
        """
        if not schema:
            raise ValueError("Схема (schema) не может быть пустой.")

        self.schema = schema
        self.encoding = encoding
        self.delimiter = delimiter
        self.skip_blank_lines = skip_blank_lines
        self.strict_mode = strict_mode
        self.required_columns = required_columns or set(schema.keys())
        self.custom_validators = custom_validators or {}

    async def parse(self, file_path: Union[str, Path]) -> List[Dict[str, Any]]:
        """
        Асинхронно читает CSV-файл и возвращает список словарей.

        :param file_path: Путь к CSV-файлу.
        :return: Список валидных записей (dict).
        :raises FileNotFoundError: Если файл не найден.
        :raises UnicodeDecodeError: Если ошибка декодирования.
        :raises ValidationError: При нарушении схемы или обязательных полей.
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Файл не найден: {file_path}")

        try:
            # Читаем файл в отдельном потоке для асинхронности
            loop = asyncio.get_event_loop()
            content = await loop.run_in_executor(None, self._read_file_sync, path)
        except UnicodeDecodeError as e:
            raise UnicodeDecodeError(
                e.encoding,
                e.object,
                e.start,
                e.end,
                f"Ошибка декодирования в кодировке '{self.encoding}'. "
                "Попробуйте изменить параметр encoding."
            ) from e

        return self._parse_csv(content, path)

    def _read_file_sync(self, path: Path) -> str:
        """Синхронное чтение файла с обработкой кодировки."""
        # Попытка открыть в указанной кодировке
        try:
            with open(path, "r", encoding=self.encoding, newline="") as f:
                return f.read()
        except UnicodeDecodeError:
            # Альтернативная попытка: utf-8-sig (с BOM) или latin-1 как fallback
            for enc in ["utf-8-sig", "cp1251", "latin-1"]:
                try:
                    with open(path, "r", encoding=enc, newline="") as f:
                        return f.read()
                except UnicodeDecodeError:
                    continue
            raise  # Если не удалось — пробрасываем последнюю ошибку

    def _parse_csv(self, content: str, file_path: Path) -> List[Dict[str, Any]]:
        """Синхронный парсинг CSV-строки с валидацией."""
        records: List[Dict[str, Any]] = []
        reader = csv.reader(io.StringIO(content), delimiter=self.delimiter)

        header: Optional[List[str]] = None
        row_num = 0

        for raw_row in reader:
            row_num += 1

            # Пропуск пустых строк (если разрешено)
            if self.skip_blank_lines and not any(cell.strip() for cell in raw_row):
                continue

            # Первый ряд — заголовки
            if header is None:
                header = [col.strip() for col in raw_row]
                missing_cols = self.required_columns - set(header)
                if missing_cols:
                    raise ValidationError(
                        f"Отсутствуют обязательные колонки: {missing_cols}",
                        row_num=row_num,
                        raw_row=str(raw_row),
                    )
                continue

            # Проверка на лишние колонки (в strict mode)
            if self.strict_mode and len(raw_row) != len(header):
                raise ValidationError(
                    f"Несоответствие числа колонок: ожидалось {len(header)}, получено {len(raw_row)}",
                    row_num=row_num,
                    raw_row=str(raw_row),
                )

            # Создание словаря
            try:
                record = self._validate_and_cast_row(raw_row, header, row_num)
            except ValidationError as e:
                raise  # Пробрасываем с информацией о номере строки

            records.append(record)

        if not header:
            raise ValidationError(
                "Файл не содержит заголовков (пустой или только пустые строки).",
                row_num=0,
                raw_row=None,
            )

        return records

    def _validate_and_cast_row(
        self, raw_row: List[str], header: List[str], row_num: int
    ) -> Dict[str, Any]:
        """Валидация и приведение типов для одной строки."""
        if len(raw_row) != len(header):
            raise ValidationError(
                f"Несоответствие числа колонок: ожидалось {len(header)}, получено {len(raw_row)}",
                row_num=row_num,
                raw_row=str(raw_row),
            )

        record: Dict[str, Any] = {}

        for col_name, value in zip(header, raw_row):
            # Пропускаем лишние колонки в не-strict режиме
            if self.strict_mode and col_name not in self.schema:
                raise ValidationError(
                    f"Неожиданная колонка: '{col_name}'",
                    row_num=row_num,
                    raw_row=str(raw_row),
                )

            value = value.strip()
            # Пропуск пустых значений для обязательных полей
            if col_name in self.required_columns and not value:
                raise ValidationError(
                    f"Поле '{col_name}' (строка {row_num}) не может быть пустым.",
                    row_num=row_num,
                    raw_row=str(raw_row),
                )

            # Пропуск колонок, не входящих в схему
            if col_name not in self.schema:
                continue

            expected_type = self.schema[col_name]

            try:
                # Специальная обработка для bool (иначе bool("False") → True)
                if expected_type is bool and value.lower() in ("true", "false"):
                    record[col_name] = value.lower() == "true"
                elif expected_type is str:
                    record[col_name] = value
                else:
                    # Приведение типов (int, float и т.д.)
                    casted_value = expected_type(value)
                    record[col_name] = casted_value

            except (ValueError, TypeError) as e:
                raise ValidationError(
                    f"Неверный тип для '{col_name}': ожидался {expected_type.__name__}, получено '{value}'",
                    row_num=row_num,
                    raw_row=str(raw_row),
                ) from e

            # Пользовательский валидатор (если задан)
            if col_name in self.custom_validators:
                validator = self.custom_validators[col_name]
                if not validator(record[col_name]):
                    raise ValidationError(
                        f"Поле '{col_name}' не прошло пользовательскую валидацию: {record[col_name]}",
                        row_num=row_num,
                        raw_row=str(raw_row),
                    )

        return record
```

---

### ✅ Особенности реализации:

- **Асинхронность**: Используется `asyncio.get_event_loop().run_in_executor()` для чтения файла в отдельном потоке — это предотвращает блокировку event loop.
- **Гибкая схема**: Поддержка типов `str`, `int`, `float`, `bool` и любых других, если их конструктор принимает строку (например, `Decimal`).
- **Валидация**:
  - Проверка обязательных полей.
  - Приведение типов с обработкой ошибок (`ValueError` → `ValidationError`).
  - Поддержка пользовательских валидаторов.
  - Строгий режим: проверка лишних колонок.
- **Кодировка**: Автоматическая попытка fallback (UTF-8 → UTF-8-sig → cp1251 → latin-1).
- **Ошибки**:
  - `FileNotFoundError`
  - `UnicodeDecodeError` с подсказкой
  - `ValidationError` — детализированная ошибка с номером строки и сырым значением.

---

### 📌 Пример использования:

```python
import asyncio

async def main():
    parser = AsyncCSVParser(
        schema={
            "name": str,
            "age": int,
            "salary": float,
            "is_active": bool,
        },
        required_columns={"name", "age"},
        custom_validators={
            "age": lambda v: 0 <= v <= 150
        }
    )
    
    try:
        records = await parser.parse("users.csv")
        for rec in records:
            print(rec)
    except ValidationError as e:
        print(f"[Ошибка в строке {e.row_num}]: {e}")
    except Exception as e:
        print(f"Критическая ошибка: {e}")

# Пример CSV-файла users.csv:
# name,age,salary,is_active
# Alice,30,50000.5,true
# Bob,,40000,false   ← ошибка: пустое age (обязательное)
# Charlie,160,70000,true  ← ошибка: возраст >150

asyncio.run(main())
```

Если нужно — могу добавить поддержку `Optional`, `Union`, или парсинга из URL/BytesIO.