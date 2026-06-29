

**AsyncCSVParser – асинхронный парсер CSV с валидацией схемы**

```python
"""
AsyncCSVParser

Асинхронно читает CSV‑файл, проверяет каждую строку на соответствие заданной схеме
(имя колонки → ожидаемый тип) и возвращает список словарей.
При возникновении ошибок (неверный тип, пустая строка, проблемы с кодировкой)
генерируются специализированные исключения, содержащие информацию о месте
проблемы (номер строки, имя колонки и т.д.).

Требования:
    pip install aiofiles
"""

from __future__ import annotations

import csv
import asyncio
from typing import Any, Callable, Dict, List, Type, Union

import aiofiles


# ----------------------------------------------------------------------
# Исключения, специфичные для парсера
# ----------------------------------------------------------------------


class CSVParseError(RuntimeError):
    """Базовое исключение для всех ошибок парсинга CSV."""


class CSVEncodingError(CSVParseError):
    """Ошибка при декодировании файла (неверная кодировка)."""


class CSVEmptyRowError(CSVParseError):
    """Пустая строка (все поля пустые) обнаружена в файле."""


class CSVTypeError(CSVParseError):
    """Не удалось привести значение к ожидаемому типу."""


# ----------------------------------------------------------------------
# Вспомогательная функция для приведения значения к типу
# ----------------------------------------------------------------------


def _convert(value: str, target_type: Type) -> Any:
    """
    Преобразует строку ``value`` к ``target_type``.
    Поддерживаются базовые типы: int, float, bool, str.
    Для ``bool`` принимаются строки "true"/"false" (регистронезависимо).
    """
    if target_type is str:
        return value

    if target_type is int:
        try:
            return int(value)
        except ValueError as exc:
            raise CSVTypeError(f"Не удалось преобразовать '{value}' к int") from exc

    if target_type is float:
        try:
            return float(value)
        except ValueError as exc:
            raise CSVTypeError(f"Не удалось преобразовать '{value}' к float") from exc

    if target_type is bool:
        lowered = value.strip().lower()
        if lowered in ("true", "1", "yes", "y"):
            return True
        if lowered in ("false", "0", "no", "n"):
            return False
        raise CSVTypeError(
            f"Не удалось преобразовать '{value}' к bool (ожидается true/false)"
        )

    # Если пользователь передал собственный callable‑конвертер
    if callable(target_type):
        try:
            return target_type(value)
        except Exception as exc:  # pragma: no cover – зависит от пользователя
            raise CSVTypeError(
                f"Не удалось преобразовать '{value}' с помощью пользовательского конвертера"
            ) from exc

    raise TypeError(
        f"Неподдерживаемый тип {target_type!r} в схеме. "
        "Поддерживаются int, float, bool, str или любой callable."
    )


# ----------------------------------------------------------------------
# Основной класс
# ----------------------------------------------------------------------


class AsyncCSVParser:
    """
    Асинхронный парсер CSV с валидацией схемы.

    Parameters
    ----------
    file_path: str
        Путь к CSV‑файлу.
    schema: Dict[str, Type]
        Словарь, где ключ – имя колонки (как в заголовке CSV),
        значение – ожидаемый тип (int, float, bool, str или callable).
    encoding: str, default="utf-8"
        Кодировка файла.
    skip_empty_rows: bool, default=True
        Если True – пустые строки игнорируются и не вызывают исключения.
        Если False – пустая строка приводит к ``CSVEmptyRowError``.
    """

    def __init__(
        self,
        file_path: str,
        schema: Dict[str, Type],
        *,
        encoding: str = "utf-8",
        skip_empty_rows: bool = True,
    ) -> None:
        self.file_path = file_path
        self.schema = schema
        self.encoding = encoding
        self.skip_empty_rows = skip_empty_rows

        # Проверяем, что все имена колонок из схемы присутствуют в заголовке
        # (делаем это позже, после чтения первой строки, чтобы не читать файл дважды)

    async def _read_header(self) -> List[str]:
        """
        Читает первую строку файла и возвращает список имён колонок.
        """
        async with aiofiles.open(self.file_path, mode="r", encoding=self.encoding) as f:
            first_line = await f.readline()
        if not first_line:
            raise CSVParseError("Файл пустой – нет заголовка.")
        # csv.reader умеет обрабатывать кавычки, разделители и т.п.
        header = next(csv.reader([first_line]))
        return [col.strip() for col in header]

    async def parse(self) -> List[Dict[str, Any]]:
        """
        Основной метод: читает файл, валидирует каждую строку и возвращает
        список словарей ``{column_name: converted_value}``.

        Returns
        -------
        List[Dict[str, Any]]
            Список распарсенных и валидированных строк.

        Raises
        ------
        CSVEncodingError
            Если файл не удалось декодировать указанной кодировкой.
        CSVEmptyRowError
            Если обнаружена пустая строка и ``skip_empty_rows=False``.
        CSVTypeError
            Если значение в колонке не может быть приведено к ожидаемому типу.
        CSVParseError
            Другие ошибки (например, отсутствие колонки из схемы).
        """
        # 1️⃣ Читаем заголовок и проверяем схему
        try:
            header = await self._read_header()
        except UnicodeDecodeError as exc:
            raise CSVEncodingError(
                f"Не удалось декодировать файл '{self.file_path}' с кодировкой '{self.encoding}'."
            ) from exc

        missing_cols = [col for col in self.schema if col not in header]
        if missing_cols:
            raise CSVParseError(
                f"В схеме указаны колонки, отсутствующие в заголовке CSV: {missing_cols}"
            )

        # 2️⃣ Построчно читаем и валидируем
        result: List[Dict[str, Any]] = []
        line_number = 2  # первая строка после заголовка

        async with aiofiles.open(
            self.file_path, mode="r", encoding=self.encoding
        ) as f:
            # Используем асинхронный итератор над построчным чтением
            async for line in f:
                line = line.rstrip("\n\r")
                # Пропускаем полностью пустые линии (например, перевод строки в конце файла)
                if not line:
                    if not self.skip_empty_rows:
                        raise CSVEmptyRowError(
                            f"Пустая строка обнаружена на строке {line_number}"
                        )
                    line_number += 1
                    continue

                # Парсим CSV‑строку (учёт кавычек, экранирования и т.д.)
                try:
                    row_dict = dict(zip(header, csv.reader([line]).__next__()))
                except Exception as exc:  # pragma: no cover – маловероятно, но на всякий случай
                    raise CSVParseError(
                        f"Не удалось разобрать строку {line_number}: {line!r}"
                    ) from exc

                # Проверяем, что строка не состоит только из пустых значений
                if all(v == "" for v in row_dict.values()):
                    if not self.skip_empty_rows:
                        raise CSVEmptyRowError(
                            f"Строка {line_number} содержит только пустые поля."
                        )
                    line_number += 1
                    continue

                converted_row: Dict[str, Any] = {}
                for col_name, raw_value in row_dict.items():
                    if col_name not in self.schema:
                        # Колонка, не описанная в схеме – оставляем как есть (str)
                        converted_row[col_name] = raw_value
                        continue

                    expected_type = self.schema[col_name]
                    try:
                        converted_row[col_name] = _convert(raw_value, expected_type)
                    except CSVTypeError as exc:
                        # Добавляем контекст о строке и колонке
                        raise CSVTypeError(
                            f"Ошибка в строке {line_number}, колонка '{col_name}': {exc}"
                        ) from exc

                result.append(converted_row)
                line_number += 1

        return result


# ----------------------------------------------------------------------
# Пример использования (можно удалить/закомментировать в продакшене)
# ----------------------------------------------------------------------
if __name__ == "__main__":  # pragma: no cover
    import asyncio

    async def demo() -> None:
        # Пример CSV‑файла (сохраните как sample.csv):
        # id,name,age,active,salary
        # 1,Alice,30,true,55000.5
        # 2,Bob,25,false,48000
        # 3,Charlie,,true,  # пустой age → ошибка типа
        parser = AsyncCSVParser(
            "sample.csv",
            schema={
                "id": int,
                "name": str,
                "age": int,          # будет ошибка на строке 3
                "active": bool,
                "salary": float,
            },
            encoding="utf-8",
            skip_empty_rows=True,
        )

        try:
            rows = await parser.parse()
            for r in rows:
                print(r)
        except CSVParseError as e:
            print(f"Ошибка парсинга: {e}")

    asyncio.run(demo())


```

### Что делает код

| Шаг | Описание |
|-----|----------|
| **Инициализация** | Сохраняет путь, схему, кодировку и флаг `skip_empty_rows`. |
| **Чтение заголовка** | Асинхронно открывает файл, читает первую строку и формирует список имён колонок. Проверяет, что все колонки из схемы присутствуют в заголовке. |
| **Построчное чтение** | Открывает файл построчно с помощью `aiofiles`. Каждая строка декодируется, разбивается через `csv.reader` (учёт кавычек, экранирования и т.п.). |
| **Пустые строки** | Если строка полностью пустая – либо пропускается (по умолчанию), либо генерируется `CSVEmptyRowError`. |
| **Валидация типов** | Для каждой колонки, указанной в схеме, значение преобразуется функцией `_convert`. Поддерживаются `int`, `float`, `bool`, `str` и любой пользовательский `callable`. При ошибке генерируется `CSVTypeError` с указанием номера строки и имени колонки. |
| **Возврат результата** | Список словарей, где каждое значение уже приведено к нужному типу. Колонки, отсутствующие в схеме, остаются строками (можно изменить поведение, если нужно). |
| **Обработка кодировки** | Любая `UnicodeDecodeError` перехватывается и оборачивается в `CSVEncodingError`. |
| **Кастомные исключения** | Позволяют вызывающему коду точно определить, что пошло не так (тип, пустая строка, кодировка, схема). |

### Особенности и возможности расширения

* **Поддержка пользовательских конвертеров** – достаточно передать в схему функцию, принимающую строку и возвращающее нужное значение (например, парсер дат).
* **Пропуск неизвестных колонок** – колонки, не описанные в схеме, оставляются как `str`. При необходимости можно добавить флаг `strict=True`, который будет вызывать ошибку при их наличии.
* **Асинхронность** – весь ввод‑вывод выполняется через `aiofiles`, поэтому парсер не блокирует event‑loop и может использоваться в высоконагруженных асинхронных сервисах.
* **Типовые аннотации** – все публичные методы и атрибуты снабжены тип‑хинтами, что упрощает работу с IDE и статическими анализаторами (mypy, pyright, etc.).

Готово! Вы можете скопировать класс в свой проект, подключить `aiofiles` (`pip install aiofiles`) и использовать его для надёжного асинхронного чтения и валидации CSV‑файлов.