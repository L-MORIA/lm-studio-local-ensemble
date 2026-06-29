To solve this problem, we will use Python's `aiofiles` for asynchronous file reading and `csv` library for parsing CSV content. Additionally, we will define our own schema validation function that takes a row of the CSV file and checks if it conforms to the provided schema.

Here’s the complete solution:

```python
import asyncio
import aiofiles
import csv
from typing import List, Dict, Any, Type


class AsyncCSVParser:
    def __init__(self, file_path: str, schema: Dict[str, Type]):
        """
        :param file_path: Path to the CSV file
        :param schema: Dictionary where keys are column names and values are expected types (e.g., { "name": str, "age": int })
        """
        self.file_path = file_path
        self.schema = schema

    async def parse(self) -> List[Dict[str, Any]]:
        data = []
        try:
            async with aiofiles.open(self.file_path, mode='r', encoding='utf-8') as file:
                reader = csv.DictReader(await file)
                for row in reader:
                    if not row:  # skip empty rows
                        continue

                    parsed_row = {}
                    for key, value in row.items():
                        try:
                            expected_type = self.schema[key]
                            if expected_type is int:
                                parsed_row[key] = int(value)
                            elif expected_type is float:
                                parsed_row[key] = float(value)
                            else:
                                parsed_row[key] = str(value)
                        except ValueError as e:
                            raise ValueError(f"Value error in row {row}: {e}")
                        except KeyError as e:
                            raise ValueError(f"Key error in row {row}: {e}")

                    data.append(parsed_row)
        except UnicodeDecodeError as e:
            raise ValueError(f"Decoding error: {e}")
        return data


# Example usage:
async def main():
    file_path = 'data.csv'
    schema = {'name': str, 'age': int}
    parser = AsyncCSVParser(file_path, schema)
    data = await parser.parse()
    print(data)


if __name__ == "__main__":
    asyncio.run(main())
```

### Explanation

1. **Initialization**: The `AsyncCSVParser` class is initialized with the file path and a schema that defines expected types for each column in the CSV file.
2. **Parsing**: 
    - We use `aiofiles.open` to open the file asynchronously.
    - `csv.DictReader` reads rows as dictionaries, where keys are column headers.
    - We validate each row against the provided schema and handle errors such as incorrect types or missing keys.
3. **Error Handling**:
    - `UnicodeDecodeError` is caught if the file cannot be decoded with UTF-8 encoding.
    - `ValueError` is raised for invalid values in rows.
    - `KeyError` is handled to catch cases where a column specified in the schema is missing from the CSV.

This solution should cover all requested aspects of reading an asynchronous CSV file and validating it according to a given schema while also handling exceptions appropriately.