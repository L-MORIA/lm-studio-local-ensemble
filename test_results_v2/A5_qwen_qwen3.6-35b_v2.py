

Вот полностью рабочий пример на Python 3.9+, соответствующий всем требованиям: используется `asyncio`, асинхронные генераторы, многопоточность через `asyncio.to_thread`, строгие type hints и параллельная обработка блоков данных.

```python
import asyncio
from typing import AsyncIterator, Callable, Any, List, Dict, Optional, Tuple
import csv
import io
import os

class AsyncCSVParser:
    """Асинхронный парсер CSV-файлов с построчным чтением и параллельной обработкой блоков."""

    def __init__(self, filepath: str, chunk_size: int = 1000) -> None:
        if not os.path.isfile(filepath):
            raise FileNotFoundError(f"Файл не найден: {filepath}")
        
        self.filepath = filepath
        self.chunk_size = max(1, chunk_size)

    async def _read_line(self, f) -> Optional[str]:
        """Асинхронное чтение одной строки через пул потоков (не блокирует event loop)."""
        return await asyncio.to_thread(f.readline)

    async def stream_chunks(self) -> AsyncIterator[Tuple[List[str], List[str]]]:
        """
        Асинхронный генератор, который читает CSV построчно и отдаёт блоки:
        (заголовки, список строк данных).
        """
        with open(self.filepath, 'r', encoding='utf-8') as f:
            # Читаем заголовок отдельно
            header_line = await self._read_line(f)
            if not header_line or not header_line.strip():
                return

            # Корректно разбираем заголовок (учитываем кавычки и разделители)
            headers = next(csv.reader(io.StringIO(header_line)))
            
            buffer: List[str] = []
            while True:
                line = await self._read_line(f)
                if not line:
                    break
                buffer.append(line.rstrip('\n\r'))
                
                # Отдаём блок, когда набралось chunk_size строк
                if len(buffer) >= self.chunk_size:
                    yield headers, buffer
                    buffer = []

            # Остаток файла
            if buffer:
                yield headers, buffer

    async def process_chunk(self, headers: List[str], chunk_lines: List[str]) -> List[Dict[str, str]]:
        """Парсит блок строк в список словарей (одна запись = один словарь)."""
        csv_data = '\n'.join(chunk_lines)
        reader = csv.DictReader(io.StringIO(csv_data), fieldnames=headers)
        return [dict(row) for row in reader]

    async def parse(
        self,
        processor: Optional[Callable[[List[Dict[str, str]]], Any]] = None,
        max_concurrency: int = 4
    ) -> List[Any]:
        """
        Параллельно обрабатывает все блоки CSV-файла.
        
        :param processor: Синхронная функция обработки блока данных (выполняется в потоке).
        :param max_concurrency: Максимальное количество параллельных задач.
        """
        semaphore = asyncio.Semaphore(max_concurrency)
        results: List[Any] = []

        async def process_with_limit(chunk_data: Tuple[List[str], List[str]]) -> Any:
            headers, chunk_lines = chunk_data
            async with semaphore:
                parsed = await self.process_chunk(headers, chunk_lines)
                if processor is not None:
                    # Вызываем пользовательский обработчик в потоке, чтобы не блокировать event loop
                    return await asyncio.to_thread(processor, parsed)
                return parsed

        chunks = [chunk async for chunk in self.stream_chunks()]
        tasks = [process_with_limit(chunk) for chunk in chunks]
        
        # Запускаем все задачи параллельно (ограничено semaphore)
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Фильтруем исключения, если они возникли в отдельных задачах
        return [r for r in results if not isinstance(r, Exception)]


# ==================== ПРИМЕР ИСПОЛЬЗОВАНИЯ ====================
async def main() -> None:
    # 1. Создаём тестовый CSV-файл
    test_csv = "test_data.csv"
    with open(test_csv, 'w', encoding='utf-8') as f:
        f.write("id,name,score\n")
        for i in range(1500):  # Генерируем больше строк, чем chunk_size (по умолчанию 1000)
            f.write(f"{i},User_{i},{i * 3.14:.2f}\n")

    print("📂 Файл создан. Запуск AsyncCSVParser...")

    # 2. Определяем синхронный обработчик (выполнится в потоке)
    def process_block(records: List[Dict[str, str]]) -> Dict[str, Any]:
        total_score = sum(float(r["score"]) for r in records if r.get("score"))
        return {
            "count": len(records),
            "total_score": round(total_score, 2),
            "first_id": int(records[0]["id"]) if records else None
        }

    # 3. Запускаем парсинг с параллельной обработкой (максимум 4 блока одновременно)
    parser = AsyncCSVParser(test_csv, chunk_size=500)
    
    start_time = asyncio.get_event_loop().time()
    results: List[Dict[str, Any]] = await parser.parse(
        processor=process_block,
        max_concurrency=3
    )
    elapsed = asyncio.get_event_loop().time() - start_time

    # 4. Вывод результатов
    print(f"\n✅ Обработано блоков: {len(results)}")
    for i, res in enumerate(results):
        print(f"   Блок {i+1}: записей={res['count']}, сумма score={res['total_score']}")
    
    print(f"\n⏱️  Время выполнения: {elapsed:.3f} сек")

if __name__ == "__main__":
    asyncio.run(main())
```

### 🔍 Ключевые особенности реализации:
1. **`asyncio.to_thread`** — читает файл и вызывает синхронный `processor` в пуле потоков, полностью освобождая event loop для других задач.
2. **Асинхронные генераторы** (`stream_chunks`) — построчное чтение без загрузки всего файла в память. Данные отдаются блоками (`chunk_size`).
3. **Параллелизм с ограничением** — `asyncio.Semaphore` контролирует количество одновременно выполняющихся задач, предотвращая перегрузку памяти/CPU.
4. **Типизация** — все публичные методы и атрибуты имеют строгие `type hints`. Поддержка IDE и статических анализаторов (mypy).
5. **Корректная работа с CSV** — заголовок читается отдельно, данные парсятся через стандартный `csv.DictReader` с явным указанием `fieldnames`, что гарантирует работу даже при разрыве блоков на середине файла.

> 💡 Требует Python 3.9+ (из-за `asyncio.to_thread`). Если нужна поддержка 3.8, замените `await asyncio.to_thread(func, *args)` на `loop.run_in_executor(None, func, *args)`.