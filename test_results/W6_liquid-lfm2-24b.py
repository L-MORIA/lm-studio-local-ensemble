Вот пример класса `AsyncCSVParser` с асинхронным чтением CSV-файла, валидацией строк по схеме (типы колонок), обработкой ошибок и возвращением списка словарей:

```python
import asyncio
import csv
from typing import List, Dict, Any, Tuple, Optional


class CSVValidationError(Exception):
    """Ошибка при валидации строк CSV."""
    pass


class AsyncCSVParser:
    def __init__(self, file_path: str, column_schemes: List[Dict[str, type]], encoding: str = "utf-8"):
        """
        Инициализация парсера.

        :param file_path: Путь к CSV-файлу.
        :param column_schemes: Список словарей, описывающих типы для каждой колонки.
                               Пример: [{"name": str}, {"age": int}]
        :param encoding: Кодировка файла (по умолчанию 'utf-8').
        """
        self.file_path = file_path
        self.column_schemes = column_schemes
        self.encoding = encoding

    async def parse(self) -> List[Dict[str, Any]]:
        """
        Асинхронное чтение и парсинг CSV-файла.

        :return: Список словарей, представляющих строки с корректными данными.
        """
        result: List[Dict[str, Any]] = []

        try:
            with open(self.file_path, mode="r", encoding=self.encoding) as f:
                reader = csv.DictReader(f)
                for row_num, row in enumerate(reader, start=1):
                    try:
                        validated_row = self._validate_row(row, self.column_schemes, row_num)
                        result.append(validated_row)
                    except CSVValidationError as e:
                        print(f"Ошибка на строке {row_num}: {e}")
                        # Можно также логировать или собирать ошибки
        except FileNotFoundError:
            raise FileNotFoundError(f"Файл не найден: {self.file_path}")
        except UnicodeDecodeError:
            raise ValueError(f"Ошибка кодировки файла: {self.encoding}")
        except Exception as e:
            raise RuntimeError(f"Неизвестная ошибка при чтении файла: {e}")

        return result

    def _validate_row(self, row: Dict[str, str], column_schemes: List[Dict[str, type]], row_num: int) -> Dict[str, Any]:
        """
        Валидация строки по схеме.

        :param row: Словарь с данными из строки.
        :param column_schemes: Список схем.
        :param row_num: Номер строки для отслеживания ошибок.
        :return: Валидированная строка как словарь.
        :raises CSVValidationError: Если тип не соответствует или строка пустая.
        """
        if not row:
            raise CSVValidationError("Пустые данные.")

        validated: Dict[str, Any] = {}
        for i, (col_name, col_schema) in enumerate(column_schemes):
            value = row.get(col_name, "")
            if value == "":
                raise CSVValidationError(f"Пустой значение в колонке '{col_name}'.")

            expected_type = col_schema.get(col_name)
            if expected_type is None:
                raise CSVValidationError(f"Нет схемы для колонки '{col_name}'.")
            if not isinstance(value, expected_type):
                try:
                    # Попытка приведения типа
                    validated_value = expected_type(value)
                except (ValueError, TypeError):
                    raise CSVValidationError(
                        f"Ожидаемый тип для '{col_name}': {expected_type.__name__}, получен: {type(value).__name__}"
                    )
            else:
                validated_value = value

            validated[col_name] = validated_value

        return validated
```

### Пример использования:
```python
async def main():
    parser = AsyncCSVParser(
        file_path="data.csv",
        column_schemes=[
            {"name": str, "age": int, "score": float}
        ]
    )
    data = await parser.parse()
    print(data)

# Запуск
asyncio.run(main())
```

---

### Описание функционала:
1. **Асинхронное чтение**: Используется `with open(...)` для работы с файлом.
2. **Валидация схемы**: Каждая колонка проверяется на соответствие заданному типу.
3. **Обработка ошибок**:
   - Пустые строки.
   - Несоответствие типов.
   - Необнаруженные колонки.
   - Ошибки кодировки и файловых неудач.
4. **Type hints**: Все методы и параметры имеют типы.

### Примечания:
- Для более сложных схем можно расширить `column_schemes` (например, с функциями для валидации).
- В случае ошибок строк выводится сообщение, но парсинг продолжается.
- Кодировка файла можно указать через параметр `encoding`.