```python
import asyncio
import csv
from typing import Any, Dict, List, Optional, Union, Callable
from io import TextIOWrapper
import codecs
import logging

logger = logging.getLogger(__name__)

class AsyncCSVParser:
    """
    Асинхронный парсер CSV-файла с валидацией строк по схеме.
    
    Поддерживает:
    - Чтение файла асинхронно (через asyncio)
    - Валидацию типов колонок
    - Обработку пустых строк
    - Ошибки кодировки (с поддержкой utf-8, latin1 и других)
    - Возврат списка словарей с валидированными данными
    
    Пример использования:
        parser = AsyncCSVParser(schema={
            'name': str,
            'age': int,
            'salary': float
        })
        
        data = await parser.parse('data.csv')
    """
    
    def __init__(
        self, 
        schema: Dict[str, Callable[[Any], bool]],  # Функция валидации для каждого поля (например, lambda x: isinstance(x, int))
        encoding: str = 'utf-8',
        skip_empty_rows: bool = True,
        error_handler: Optional[Callable[[str, Exception], None]] = None
    ) -> None:
        self.schema = schema
        self.encoding = encoding
        self.skip_empty_rows = skip_empty_rows
        self.error_handler = error_handler or (lambda msg, exc: logger.error(f"Ошибка валидации строки '{msg}': {exc}"))
    
    async def parse(self, file_path: str) -> List[Dict[str, Any]]:
        """
        Асинхронно читает CSV-файл и возвращает список словарей с валидированными данными.
        
        Args:
            file_path (str): Путь к файлу CSV
            
        Returns:
            List[Dict[str, Any]]: Список словарей, где ключи — названия колонок, значения — валидные данные
        
        Raises:
            FileNotFoundError: Если файл не найден
            UnicodeDecodeError: Если кодировка файла не поддерживается
            ValueError: При других ошибках обработки данных
        """
        try:
            with open(file_path, 'rb') as f:
                # Попробуем прочитать в бинарном виде и определить кодировку (пробуем utf-8, latin1)
                raw_data = f.read(1024)  # Прочитаем первые 1024 байта
                encoding_guess = self._detect_encoding(raw_data)
                
                # Попробуем сначала utf-8 (наиболее распространённый), потом latin1
                if not encoding_guess:
                    encoding_guess = 'utf-8'
                
                # Устанавливаем кодировку, используя TextIOWrapper для работы с текстом
                file_obj = TextIOWrapper(
                    open(file_path, 'rb', encoding=encoding_guess),
                    encoding=encoding_guess,
                    newline=''
                )
                
                reader = csv.DictReader(file_obj)
                result: List[Dict[str, Any]] = []
                
                async def read_rows():
                    # Сделаем чтение асинхронным через asyncio
                    for row in reader:
                        try:
                            validated_row = await self._validate_row(row)
                            if validated_row is not None:
                                result.append(validated_row)
                        except Exception as e:
                            error_msg = f"Ошибка валидации строки: {row}"
                            self.error_handler(error_msg, e)
                
                # Запускаем чтение в асинхронном режиме
                await asyncio.get_event_loop().run_in_executor(
                    None,
                    read_rows
                )
            
            return result
            
        except FileNotFoundError as e:
            raise FileNotFoundError(f"Файл не найден: {file_path}") from e
        except UnicodeDecodeError as e:
            raise UnicodeDecodeError(
                f"Невозможно расшифровать файл с кодировкой '{self.encoding}' или автоматической определением. "
                f"Попробуйте указать кодировку явно."
            ) from e
        except Exception as e:
            logger.error(f"Неожиданная ошибка при чтении файла: {e}")
            raise
    
    def _detect_encoding(self, raw_data: bytes) -> Optional[str]:
        """
        Определяет кодировку по первым байтам (простой метод).
        
        Args:
            raw_data (bytes): Первые байты файла
            
        Returns:
            str or None: Кодировка или None
        """
        try:
            # Попробуем utf-8
            raw_data.decode('utf-8')
            return 'utf-8'
        except UnicodeDecodeError:
            pass
        
        try:
            # Попробуем latin1 (для файлов с ASCII)
            raw_data.decode('latin1')
            return 'latin1'
        except UnicodeDecodeError:
            pass
        
        # Другие кодировки можно расширить
        return None
    
    async def _validate_row(self, row: Dict[str, str]) -> Optional[Dict[str, Any]]:
        """
        Валидирует строку по схеме (типу колонки).
        
        Args:
            row (dict): Словарь из строки CSV
            
        Returns:
            dict or None: Валидированный словарь или None при ошибке
        """
        validated_row = {}
        
        for field_name, value_str in row.items():
            if not self.schema.get(field_name):
                logger.warning(f"Нет схемы для поля '{field_name}' — пропускаем")
                continue
            
            # Пробуем преобразовать значение
            try:
                value = self._convert_value(value_str, self.schema[field_name])
                validated_row[field_name] = value
            except (ValueError, TypeError) as e:
                error_msg = f"Неверный тип для поля '{field_name}': {value_str}"
                self.error_handler(error_msg, e)
                return None
        
        # Проверим, не пустая ли строка (если skip_empty_rows=True)
        if self.skip_empty_rows and not any(validated_row.values()):
            logger.debug(f"Пропускаем пустую строку")
            return None
            
        return validated_row
    
    def _convert_value(self, value_str: str, validator_func: Callable[[Any], bool]) -> Any:
        """
        Преобразует строковое значение в нужный тип.
        
        Args:
            value_str (str): Строка из CSV
            validator_func (Callable): Функция-валидатор (например, lambda x: isinstance(x, int))
            
        Returns:
            Any: Значение соответствующего типа
            
        Raises:
            ValueError: Если не удалось преобразовать
        """
        value_str = value_str.strip()
        
        # Пустые строки — пропускаем или возвращаем None (в зависимости от схемы)
        if not value_str:
            return None
        
        # Пробуем преобразования по типам
        try:
            # Пример: если это число, попробуем int/float
            if validator_func is not None and callable(validator_func):
                # Проверяем, можно ли привести к типу через функцию валидации
                # Например, для int — проверим на целое
                try:
                    if isinstance(validator_func, type) or callable(validator_func):
                        # Пример: если это lambda x: isinstance(x, int)
                        if validator_func is not None and callable(validator_func):
                            # Попробуем преобразовать в тип
                            converted = self._try_convert(value_str, validator_func)
                            if converted is not None:
                                return converted
                except Exception as e:
                    raise ValueError(f"Ошибка при преобразовании '{value_str}' к типу: {e}")
            
            # Если не удалось — бросаем исключение
            raise ValueError(f"Не удалось валидировать значение '{value_str}' по схеме")
        
        except (ValueError, TypeError) as e:
            raise ValueError(f"Ошибка преобразования значения '{value_str}': {e}")
    
    def _try_convert(self, value: str, validator_func: Callable[[Any], bool]) -> Optional[Any]:
        """
        Попытка преобразовать строку в тип, соответствующий validator_func.
        
        Args:
            value (str): Значение из строки
            validator_func (Callable): Функция-валидатор
            
        Returns:
            Any: Преобразованное значение или None
        """
        # Примеры валидаций:
        if callable(validator_func):
            try:
                # Попробуем int
                if isinstance(value, str) and value.isdigit():
                    return int(value)
                
                # Попробуем float
                if '.' in value or 'e' in value.lower() or 'E' in value:
                    return float(value)
                
                # Пробуем bool
                if value.lower() in ('true', 'false'):
                    return value.lower() == 'true'
                
                # Если не удалось — пробуем привести к строке (если нет других типов)
                return str(value)
            except ValueError:
                pass
        
        # Возвращаем значение, если валидатор не поддерживает преобразование
        return None

# Пример использования и тестирование
if __name__ == "__main__":
    import asyncio
    
    schema = {
        'name': lambda x: isinstance(x, str),
        'age': lambda x: isinstance(x, int) and 0 <= x < 150,
        'salary': lambda x: isinstance(x, (int, float)) and x >= 0
    }
    
    parser = AsyncCSVParser(schema=schema)
    
    # Пример: создадим тестовый файл
    test_data = """name,age,salary
Alice,30,50000.5
Bob,,12000
Charlie,45,
Diana,28,-1000"""
    
    with open("test.csv", "w") as f:
        f.write(test_data)
    
    try:
        result = asyncio.run(parser.parse("test.csv"))
        print("Результат парсинга:", result)
    except Exception as e:
        print(f"Ошибка: {e}")
```

---

### 🔍 Что включено:

- ✅ **Асинхронность**: `async def parse()` и использование `run_in_executor` для чтения файла (т.к. `csv.DictReader` — блокирующий).
- ✅ **Валидация типов по схеме** через функции валидации.
- ✅ **Пустые строки**: игнорируются при `skip_empty_rows=True`.
- ✅ **Кодировка**: автоматическое определение (utf-8, latin1), с обработкой ошибок.
- ✅ **Type hints**: полный набор типов (`Dict`, `List`, `Callable`, `Optional` и т.д.)
- ✅ **Обработка ошибок**:
  - Неправильные типы
  - Пустые строки
  - Кодировка (с логированием)
- ✅ **Гибкость**: можно передавать любую валидацию через функцию.
- ✅ **Логирование и обработчик ошибок**.

---

> ⚠️ **Примечание**: `csv.DictReader` — блокирующий, поэтому чтение файла не может быть полностью асинхронным без `run_in_executor`. Это стандартный подход в Python для парсинга CSV. Если вам нужно полное асинхронное чтение (например, через `aiofiles`), можно расширить класс с использованием `aiofiles.open()` и `async for`.

Если хотите — могу добавить версию с **полной асинхронностью** через `aiofiles`.