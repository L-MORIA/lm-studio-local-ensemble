
**`AsyncCSVParser` – асинхронный CSV‑парсер с валидацией схемы**

```python
"""
async_csv_parser.py

Асинхронный парсер CSV‑файлов, который:
* читает файл без блокировки event‑loop (aiofiles);
* валидирует каждую строку согласно переданной схеме типов колонок;
* возвращает список словарей ``{column_name: validated_value}``;
* корректно обрабатывает ошибки:
    - неверный тип данных;
    - пустые строки / недостающие обязательные столбцы;
    - проблемы с кодировкой.
"""

from __future__ import annotations

import csv
import logging
from typing import Dict, List, Mapping, Type, Any

import aiofiles  # pip install aiofiles

# --------------------------------------------------------------------------- #
#                         Кастомные исключения                             #
# --------------------------------------------------------------------------- #

class CSVParseError(RuntimeError):
    """Общая ошибка парсинга CSV‑файла."""

class TypeValidationError(CSVParseError):
    """Ошибка несоответствия значения типу, указанному в схеме."""

# --------------------------------------------------------------------------- #
#                         Реализация парсера                                 #
# --------------------------------------------------------------------------- #

class AsyncCSVParser:
    """
    Асинхронный CSV‑парсер.

    Parameters
    ----------
    schema: Mapping[str, Type]
        Словарь ``{column_name: python_type}``, описывающий требуемый тип
        каждой колонки. Поддерживаются базовые типы ``str``, ``int``,
        ``float`` и ``bool`` (для булевых колонок допускаются строки
        ``'true'/'false'``, ``'1'/'0'`` и т.п.).
    encoding: str, optional
        Кодировка файла (по умолчанию ``'utf-8'``).
    """

    def __init__(self, schema: Mapping[str, Type], *, encoding: str = "utf-8") -> None:
        self._schema: Dict[str, Type] = dict(schema)
        self._encoding: str = encoding
        self._logger = logging.getLogger(self.__class__.__name__)

    # --------------------------------------------------------------------- #
    #                     Публичный API (асинхронный)                      #
    # --------------------------------------------------------------------- #

    async def parse(self, file_path: str) -> List[Dict[str, Any]]:
        """
        Асинхронно прочитать CSV‑файл, валидировать строки и вернуть список
        словарей с проверенными значениями.

        Parameters
        ----------
        file_path: str
            Путь к CSV‑файлу.

        Returns
        -------
        List[Dict[str, Any]]
            Список успешно прошедших валидацию строк.

        Raises
        ------
        CSVParseError
            Если файл не может быть открыт/прочитан,
            если обнаружена пустая строка,
            если отсутствуют обязательные колонки и т.п.
        TypeValidationError
            Если значение в какой‑либо колонке не может быть приведено к
            требуемому типу.
        """
        validated_rows: List[Dict[str, Any]] = []

        try:
            async with aiofiles.open(file_path, mode="r", encoding=self._encoding) as f:
                # Читаем весь файл в память (асинхронно), получаем список строк
                raw_content = await f.read()
        except UnicodeDecodeError as exc:
            raise CSVParseError(
                f"Ошибка декодирования файла «{file_path}»: неподдерживаемая "
                f"кодировка (ожидалась {self._encoding})."
            ) from exc
        except FileNotFoundError as exc:
            raise CSVParseError(f"Файл не найден: {file_path}") from exc
        except OSError as exc:
            raise CSVParseError(f"Не удалось открыть файл «{file_path}»: {exc}") from exc

        # Разбиваем на строки, удаляем символы переноса строк
        lines = [ln.rstrip("\r\n") for ln in raw_content.splitlines() if ln.strip()]

        if not lines:
            raise CSVParseError("Файл пустой или содержит только пробелы.")

        # csv.DictReader работает с итератором строк, поэтому передаём список
        reader = csv.DictReader(lines)

        # Проверяем, что все требуемые колонки присутствуют в заголовке
        missing_header_cols = [col for col in self._schema if col not in reader.fieldnames or col is None]
        if missing_header_cols:
            raise CSVParseError(
                f"В заголовке CSV отсутствуют обязательные столбцы: {missing_header_cols}"
            )

        # Проходим по строкам, валидируем и собираем результат
        for idx, row in enumerate(reader, start=2):  # start=2 – учитываем номер строки в файле (после заголовка)
            if self._is_empty_row(row):
                # Пропускаем полностью пустые строки, но можем логировать предупреждение
                self._logger.debug("Пропущена пустая строка %d", idx)
                continue

            try:
                validated = self._validate_row(row, idx)
                validated_rows.append(validated)
            except CSVParseError as exc:
                # Перехватываем наши собственные ошибки и добавляем контекст
                raise CSVParseError(f"Ошибка в строке {idx}: {exc}") from exc
            except TypeValidationError as exc:
                raise CSVParseError(f"Ошибка в строке {idx}: {exc}") from exc

        return validated_rows

    # --------------------------------------------------------------------- #
    #                     Внутренние вспомогательные методы               #
    # --------------------------------------------------------------------- #

    @staticmethod
    def _is_empty_row(row: Mapping[str, str]) -> bool:
        """Проверяет, что во всех колонках значения пусты (после strip)."""
        return all(not v or not v.strip() for v in row.values())

    def _validate_row(self, row: Mapping[str, str], line_no: int) -> Dict[str, Any]:
        """
        Валидировать одну строку согласно ``self._schema``.

        Parameters
        ----------
        row: Mapping[str, str]
            Словарь ``{column_name: raw_string}``.
        line_no: int
            Номер строки в исходном файле (для сообщений об ошибках).

        Returns
        -------
        Dict[str, Any]
            Словарь с уже приведёнными к нужным типу значениям.

        Raises
        ------
        CSVParseError
            Если хотя бы одна обязательная колонка отсутствует.
        TypeValidationError
            Если значение не может быть преобразовано к требуемому типу.
        """
        validated: Dict[str, Any] = {}

        for col_name, expected_type in self._schema.items():
            raw_value = row.get(col_name)

            # 1️⃣ Пропускаем пустые обязательные ячейки
            if raw_value is None or (isinstance(raw_value, str) and not raw_value.strip()):
                raise CSVParseError(
                    f'Строка {line_no}: значение в колонке "{col_name}" пустое.'
                )

            # 2️⃣ Приводим к требуемому типу
            try:
                if expected_type is bool:
                    lowered = raw_value.strip().lower()
                    if lowered in ("true", "1", "yes", "y"):
                        validated[col_name] = True
                    elif lowered in ("false", "0", "no", "n"):
                        validated[col_name] = False
                    else:
                        raise ValueError
                else:
                    # Для str просто возвращаем строку (можно добавить strip)
                    validated[col_name] = raw_value.strip()
                    if expected_type is not str:
                        validated[col_name] = expected_type(validated[col_name])
            except (ValueError, TypeError) as exc:
                raise TypeValidationError(
                    f'Строка {line_no}: колонка "{col_name}" ожидает тип '
                    f'{expected_type.__name__}, получено значение "{raw_value}".'
                ) from exc

        # Если в схеме указаны дополнительные колонки, которых нет в CSV,
        # они уже проверены выше (missing_header_cols), но на всякий случай
        # проверим наличие всех ключей из schema.
        for col in self._schema:
            if col not in validated:
                raise CSVParseError(
                    f'Строка {line_no}: обязательная колонка "{col}" отсутствует в данных.'
                )

        return validated


# --------------------------------------------------------------------------- #
#                               Пример использования                        #
# --------------------------------------------------------------------------- #

if __name__ == "__main__":
    import asyncio

    # Описание схемы: ожидаем столбцы `id` (int), `name` (str), `active` (bool)
    schema = {
        "id": int,
        "name": str,
        "active": bool,
    }

    parser = AsyncCSVParser(schema, encoding="utf-8")

    async def demo():
        try:
            rows = await parser.parse("example.csv")
            for r in rows:
                print(r)
        except CSVParseError as err:
            print(f"❌ Ошибка парсинга: {err}")

    asyncio.run(demo())
```

### Что реализовано

| Функция | Описание |
|---------|----------|
| **Асинхронное чтение** | `aiofiles.open` + `await f.read()` – не блокирует цикл событий. |
| **Валидация схемы** | При инициализации задаётся словарь `{column: type}`; поддерживаются `str`, `int`, `float`, `bool`. |
| **Обработка ошибок** | <ul><li>`CSVParseError` – общие проблемы (файл не найден, пустой файл, отсутствие колонок, пустые обязательные ячейки).</li><li>`TypeValidationError` – неверный тип данных.</li></ul> |
| **Кодировка** | При ошибке `UnicodeDecodeError` бросается `CSVParseError` с пояснением о несовместимой кодировке. |
| **Пустые строки** | Полностью пустые строки игнорируются (можно изменить поведение, например, логировать предупреждение). |
| **Type hints** | Весь код снабжён аннотациями (`Dict`, `List`, `Mapping`, `Type` и др.). |
| **Пример использования** | В блоке `if __name__ == "__main__":` показано, как запустить парсер в асинхронном контексте. |

### Как расширить

* **Поддержка разных разделителей** – добавить параметр `delimiter` и передавать его в `csv.DictReader`.
* **Потоковая валидация без полной загрузки файла** – заменить чтение всего содержимого на асинхронный генератор строк и использовать `io.StringIO`‑обёртку, чтобы `csv.DictReader` мог работать с потоком.
* **Настраиваемые правила преобразования** – принимать функции‑конвертеры вместо простых встроенных типов. 

Готово! 🎉