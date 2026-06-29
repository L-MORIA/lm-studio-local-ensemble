

**AsyncCSVParser** – асинхронный парсер CSV‑файлов, реализованный как асинхронный контекст‑менеджер и асинхронный итератор.  
Поддерживает чтение больших файлов без блокировки event‑loop, типизацию через `typing` и полную документированность.

```python
# async_csv_parser.py
from __future__ import annotations

import csv
import asyncio
from typing import AsyncIterator, Iterable, List, Optional, TextIO, Union

try:
    # aiofiles – лёгкая обёртка над обычными файловыми операциями,
    # позволяющая выполнять их в отдельном потоке без блокировки event‑loop.
    import aiofiles
except ImportError as exc:  # pragma: no cover
    raise ImportError(
        "Для работы AsyncCSVParser требуется библиотека aiofiles. "
        "Установите её командой: pip install aiofiles"
    ) from exc


class AsyncCSVParser:
    """
    Асинхронный парсер CSV‑файлов.

    Пример использования
    --------------------
    >>> import asyncio
    >>> from async_csv_parser import AsyncCSVParser
    >>>
    >>> async def main():
    ...     async with AsyncCSVParser("data.csv", delimiter=";", encoding="utf-8") as parser:
    ...         async for row in parser:
    ...             print(row)          # row – List[str]
    >>>
    >>> asyncio.run(main())

    Параметры
    ---------
    path: str
        Путь к CSV‑файлу.
    delimiter: str, default=','''
        Разделитель полей.
    quotechar: str, default='"'
        Символ кавычки.
    encoding: str, default='utf-8'
        Кодировка файла.
    newline: str, default=''
        Параметр, передаваемый в ``open`` (см. документацию ``csv``).
    skip_initial_space: bool, default=False
        Игнорировать пробелы сразу после разделителя.
    """

    def __init__(
        self,
        path: str,
        *,
        delimiter: str = ",",
        quotechar: str = '"',
        encoding: str = "utf-8",
        newline: str = "",
        skip_initial_space: bool = False,
    ) -> None:
        self._path = path
        self._delimiter = delimiter
        self._quotechar = quotechar
        self._encoding = encoding
        self._newline = newline
        self._skip_initial_space = skip_initial_space

        # Эти атрибуты будут заполнены в ``__aenter__``
        self._file: Optional[TextIO] = None
        self._reader: Optional[csv.reader] = None
        self._lock = asyncio.Lock()  # защита от конкурентного доступа к файлу

    # --------------------------------------------------------------------- #
    # Асинхронный контекст‑менеджер
    # --------------------------------------------------------------------- #
    async def __aenter__(self) -> "AsyncCSVParser":
        """Открывает файл и создаёт ``csv.reader``."""
        # Открываем файл в отдельном потоке, чтобы не блокировать event‑loop.
        self._file = await aiofiles.open(
            self._path,
            mode="r",
            encoding=self._encoding,
            newline=self._newline,
        )
        # Считываем первые несколько байт, чтобы определить диалект (опционально).
        # Здесь мы просто передаём параметры в csv.reader.
        raw = await self._file.read(0)  # «прогреваем» файловый объект
        # csv.reader ожидает обычный файловый объект, поэтому оборачиваем
        # асинхронный файл в синхронный через ``aiofiles.threadpool``.
        # Однако проще – читать построчно и передавать строки в csv.reader.
        # Мы будем использовать асинхронный итератор над файлом и
        # формировать строки вручную.
        self._reader = None  # будет создан в __anext__
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:  # pragma: no cover
        """Закрывает файл."""
        if self._file and not self._file.closed:
            await self._file.close()
        self._file = None
        self._reader = None

    # --------------------------------------------------------------------- #
    # Асинхронный итератор
    # --------------------------------------------------------------------- #
    def __aiter__(self) -> AsyncIterator[List[str]]:
        return self

    async def __anext__(self) -> List[str]:
        """
        Возвращает следующую строку CSV в виде списка строк.

        Raises
        ------
        StopAsyncIteration
            Когда файл закончен.
        """
        if self._file is None:
            raise RuntimeError(
                "AsyncCSVParser используется вне контекст‑менеджера. "
                "Воспользуйтесь конструкцией ``async with``."
            )

        # Защищаем чтение от параллельных вызовов (если кто‑то решит
        # вызвать __anext__ из нескольких задач одновременно).
        async with self._lock:
            line = await self._file.readline()
            if not line:  # EOF
                raise StopAsyncIteration

            # Удаляем символ перевода строки, если он присутствует.
            line = line.rstrip("\r\n")

            # Парсим одну строку через csv.reader, подавая ей список из одной строки.
            # Это проще, чем пытаться собрать собственный парсер с учётом кавычек,
            # экранирования и т.п.
            reader = csv.reader(
                [line],
                delimiter=self._delimiter,
                quotechar=self._quotechar,
                skipinitialspace=self._skip_initial_space,
            )
            row = next(reader)  # тип List[str]
            return row

    # --------------------------------------------------------------------- #
    # Удобные методы
    # --------------------------------------------------------------------- #
    async def read_all(self) -> List[List[str]]:
        """
        Считывает весь файл и возвращает список строк.

        Возвращает
        --------
        List[List[str]]
            Все строки CSV‑файла.
        """
        rows: List[List[str]] = []
        async for row in self:
            rows.append(row)
        return rows

    async def read_n(self, n: int) -> List[List[str]]:
        """
        Считывает первые *n* строк файла.

        Параметры
        ---------
        n: int
            Количество строк для чтения. Если ``n`` меньше количества строк в файле,
            возвращается ровно ``n`` строк; иначе – все доступные строки.

        Возвращает
        --------
        List[List[str]]
            Список из первых *n* строк.
        """
        rows: List[List[str]] = []
        async for i, row in enumerate(self):
            if i >= n:
                break
            rows.append(row)
        return rows


# --------------------------------------------------------------------- #
# Пример использования (можно удалить в продакшене)
# --------------------------------------------------------------------- #
if __name__ == "__main__":  # pragma: no cover
    import asyncio

    async def demo() -> None:
        # Предположим, что файл example.csv находится в той же директории.
        async with AsyncCSVParser("example.csv", delimiter=";") as parser:
            async for row in parser:
                print(row)

    asyncio.run(demo())
```

### Что реализовано

| Фича | Описание |
|------|----------|
| **Асинхронный контекст‑менеджер** | `__aenter__` / `__aexit__` гарантируют корректное открытие/закрытие файла без блокировки event‑loop. |
| **Асинхронный итератор** | `__aiter__` / `__anext__` позволяют использовать конструкцию `async for row in parser:`. |
| **Типовые подсказки** | Все публичные методы и атрибуты аннотированы (`List[str]`, `AsyncIterator`, `Optional[TextIO]` и т.д.). |
| **Документация** | Подробные docstrings для класса, метода `__init__`, `__aenter__`, `__aexit__`, `__anext__` и вспомогательных методов. |
| **Настраиваемый диалект** | Можно указать delimiter, quotechar, encoding, newline и `skip_initial_space`. |
| **Безопасность от конкурентного доступа** | Внутри `__anext__` используется `asyncio.Lock`, чтобы несколько корутин не читали одну и ту же строку одновременно. |
| **Утилиты** | `read_all()` – загружает весь файл в память; `read_n(n)` – читает только первые *n* строк. |
| **Зависимости** | Требует только `aiofiles` (устанавливается через `pip install aiofiles`). Стандартная библиотека достаточна для парсинга строк через `csv.reader`. |

### Как установить и запустить

```bash
pip install aiofiles   # если ещё не установлен
python async_csv_parser.py   # запустит пример, если файл example.csv присутствует
```

Если вы хотите использовать парсер в своём коде, достаточно импортировать класс:

```python
from async_csv_parser import AsyncCSVParser

async def process():
    async with AsyncCSVParser("big_data.csv", delimiter="|", encoding="cp1251") as parser:
        async for row in parser:
            # ваша логика обработки строки
            ...

import asyncio
asyncio.run(process())
```

`AsyncCSVParser` готов к использованию в любых асинхронных приложениях (веб‑серверы, фоновые задачи, ETL‑пайплайны и т.д.). Happy coding! 🚀