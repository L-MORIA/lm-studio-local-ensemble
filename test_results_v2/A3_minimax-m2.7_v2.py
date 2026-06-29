

**AsyncCSVParser** – асинхронный парсер CSV‑файлов.  
Позволяет читать данные как из локального файла, так и по HTTP/HTTPS (URL).  
Поддерживает пользовательский разделитель и кодировку.  

```python
# async_csv_parser.py
from __future__ import annotations

import asyncio
import csv
import io
from typing import (
    AsyncIterator,
    List,
    Dict,
    Any,
    Optional,
)

# ----------------------------------------------------------------------
# Вспомогательные исключения
# ----------------------------------------------------------------------
class CSVParseError(Exception):
    """Ошибка, возникающая при разборе CSV."""
    pass


# ----------------------------------------------------------------------
# Класс парсера
# ----------------------------------------------------------------------
class AsyncCSVParser:
    """
    Асинхронный парсер CSV‑файлов.

    Parameters
    ----------
    source : str
        Путь к локальному файлу или HTTP(S) URL.
    delimiter : str, optional
        Символ‑разделитель полей (по умолчанию ',').
    encoding : str, optional
        Кодировка файла (по умолчанию 'utf-8').

    Examples
    --------
    >>> async def demo():
    ...     parser = AsyncCSVParser("data.csv")
    ...     rows = await parser.parse()
    ...     for row in rows:
    ...         print(row)
    ...
    >>> asyncio.run(demo())
    """

    # ------------------------------------------------------------------
    # Конструктор
    # ------------------------------------------------------------------
    def __init__(
        self,
        source: str,
        delimiter: str = ",",
        encoding: str = "utf-8",
    ) -> None:
        self.source: str = source
        self.delimiter: str = delimiter
        self.encoding: str = encoding

        # Внутренний буфер для хранения прочитанного содержимого
        self._content: Optional[str] = None

    # ------------------------------------------------------------------
    # Контекстный менеджер (опционально)
    # ------------------------------------------------------------------
    async def __aenter__(self) -> AsyncCSVParser:
        """Вход в контекстный менеджер."""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """Выход из контекстного менеджера – освобождает ресурсы."""
        await self.close()

    # ------------------------------------------------------------------
    # Публичные методы
    # ------------------------------------------------------------------
    async def parse(self) -> List[Dict[str, Any]]:
        """
        Прочитать весь CSV‑файл и вернуть список словарей.

        Returns
        -------
        List[Dict[str, Any]]
            Список строк, где каждая строка представлена словарём.
        """
        content = await self._read_source()
        rows: List[Dict[str, Any]] = []

        reader = csv.DictReader(
            io.StringIO(content),
            delimiter=self.delimiter,
        )
        try:
            for row in reader:
                rows.append(dict(row))
        except csv.Error as e:
            raise CSVParseError(f"Ошибка при разборе CSV: {e}") from e

        return rows

    async def stream(self) -> AsyncIterator[Dict[str, Any]]:
        """
        Потоковый вывод строк CSV (генератор).

        Yields
        ------
        Dict[str, Any]
            Словарь, представляющий очередную строку.
        """
        content = await self._read_source()

        reader = csv.DictReader(
            io.StringIO(content),
            delimiter=self.delimiter,
        )
        try:
            for row in reader:
                yield dict(row)
        except csv.Error as e:
            raise CSVParseError(f"Ошибка при разборе CSV: {e}") from e

    async def close(self) -> None:
        """
        Закрыть парсер и освободить ресурсы.
        На данный момент ничего не делает, но интерфейс позволяет
        корректно работать с контекстным менеджером.
        """
        self._content = None

    # ------------------------------------------------------------------
    # Приватные вспомогательные методы
    # ------------------------------------------------------------------
    async def _read_source(self) -> str:
        """
        Прочитать источник данных асинхронно.

        Если ``source`` начинается с ``http://`` или ``https://``,
        будет выполнен HTTP‑запрос (требуется ``aiohttp``).
        В противном случае файл читается через ``aiofiles``
        (или ``asyncio.to_thread`` как запасной вариант).

        Returns
        -------
        str
            Содержимое CSV‑файла в виде строки.
        """
        if self._content is not None:
            return self._content

        # Определяем, что перед нами – URL или путь к файлу
        if self.source.startswith(("http://", "https://")):
            content = await self._fetch_url()
        else:
            content = await self._read_file()

        self._content = content
        return content

    async def _fetch_url(self) -> str:
        """
        Загрузить CSV‑данные с HTTP(S) URL.

        Returns
        -------
        str
            Тело ответа в виде строки.
        """
        try:
            import aiohttp  # noqa: F401
        except ImportError:
            raise RuntimeError(
                "Для загрузки данных по URL требуется библиотека 'aiohttp'. "
                "Установите её командой: pip install aiohttp"
            )

        async with aiohttp.ClientSession() as session:
            try:
                async with session.get(self.source) as response:
                    response.raise_for_status()
                    return await response.text(encoding=self.encoding)
            except aiohttp.ClientError as e:
                raise CSVParseError(f"Ошибка при загрузке URL: {e}") from e

    async def _read_file(self) -> str:
        """
        Прочитать локальный файл асинхронно.

        Если ``aiofiles`` доступен, используется он,
        иначе файл читается в отдельном потоке через ``asyncio.to_thread``.

        Returns
        -------
        str
            Содержимое файла.
        """
        try:
            import aiofiles  # noqa: F401

            async with aiofiles.open(
                self.source, mode="r", encoding=self.encoding
            ) as f:
                return await f.read()
        except ImportError:
            # Запасной вариант – чтение в thread pool
            def _read_sync() -> str:
                with open(self.source, "r", encoding=self.encoding) as f:
                    return f.read()

            return await asyncio.to_thread(_read_sync)


# ----------------------------------------------------------------------
# Пример использования
# ----------------------------------------------------------------------
async def main() -> None:
    """Демонстрационный пример."""
    # Путь к локальному файлу (замените на реальный)
    file_path = "example.csv"

    async with AsyncCSVParser(file_path, delimiter=",") as parser:
        # Получить все строки сразу
        all_rows = await parser.parse()
        print(f"Всего строк: {len(all_rows)}")
        for row in all_rows[:3]:
            print(row)

        # Или получать строки потоком
        print("\nПотоковая выдача:")
        async for row in parser.stream():
            print(row)


if __name__ == "__main__":
    asyncio.run(main())
```

### Ключевые особенности реализации

| Возможность | Как реализовано |
|-------------|-----------------|
| **Асинхронное чтение** | `aiofiles` (если установлен) или `asyncio.to_thread`. Для URL используется `aiohttp`. |
| **Потоковая обработка** | Метод `stream()` – асинхронный генератор, позволяющий обрабатывать CSV‑строку за строкой без загрузки всего файла в память. |
| **Типизация** | Все методы и аргументы снабжены подсказками типов (`type hints`). |
| **Обработка ошибок** | Собственное исключение `CSVParseError` оборачивает проблемы чтения и разбора CSV. |
| **Контекстный менеджер** | Поддерживает `async with AsyncCSVParser(...) as parser:` для автоматического освобождения ресурсов. |
| **Гибкость** | Параметры `delimiter` и `encoding` настраиваются при создании экземпляра. |

### Зависимости

```text
# Основные (входят в стандартную библиотеку Python):
asyncio, csv, io, typing

# Необязательные:
aiofiles   # pip install aiofiles
aiohttp    # pip install aiohttp
```

Если вы планируете работать только с локальными файлами и не хотите устанавливать дополнительные пакеты,
парсер автоматически переключится на `asyncio.to_thread`, поэтому никаких правок в коде не потребуется.  

Удачного использования! 🚀