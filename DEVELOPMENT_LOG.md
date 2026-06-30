# DEVELOPMENT LOG — LM STUDIO LOCAL ENSEMBLE

## 2026-06-28 — Первичное тестирование 16 моделей

### Состав кандидатов
- 6 арбитров: nemotron-3-super, qwen3.5-122b, minimax-m2.7, gpt-oss-120b, qwen_qwen3.6-35b, mistral-small-4-119b
- 10 рабочих: qwen3-coder-next, nemotron-3-nano-30b, gemma-4-31b, qwen3.6-claude4.7, glm-4.7-flash, liquid/lfm2-24b, deepseek-coder-v2, qwythos-9b, rnj-1-instruct, jan-code-4b
- +1 xiaomimimo_mimo-v2-flash

### Ключевые находки
- qwen3.5-122b — таймаут в LM Studio
- nemotron-3-super и minimax-m2.7 — медленные (3-8 tok/s)
- W4 qwen3.6-claude4.7 — победитель (35 tok/s, 35/40)
- W9 rnj-1-instruct — быстрейший (278 tok/s, 9s загрузка)

### Проблемы
- write_file подменяет `= 8000` на `=***` (баг системы)
- Bash ломается на обратных кавычках в Python -c
- Nemotron-3-Ultra-Free завышает оценки своим моделям
- В LM Studio нет keep_in_memory (горячий старт не работает)

## 2026-06-29 — Сравнение арбитров и финализация

### Тестирование 3 арбитров
1. **Nemotron-3-Ultra-Free** — оценки + синтез, но завысил W2 (+13)
2. **minimax-m3:cloud** — объективные оценки, полный синтез (36/40 🏆)
3. **qwen3-coder:480b-cloud** — супер-арбитр, подтвердил объективность minimax

### Итоговый состав
- **Арбитр (основной):** minimax-m3:cloud (Ollama)
- **Арбитр (запасной):** qwen3-coder:480b-cloud (Ollama)
- **Арбитр (резерв):** nemotron-3-ultra-free (OpenCode Zen)
- **Рабочие:** W4, W5, W1, W2, W9

## 2026-06-30 — Исправление minimax-m3:cloud

### Проблема
minimax-m3:cloud не отвечал на запросы из run_ensemble.py, хотя прямой curl работал.

### Причина
Передача JSON через `input=p` в `subprocess.run` (stdin pipe) не работает с minimax. Прямой тест через `--data-binary @file` работал.

### Решение
Для minimax и qwen3-coder использовать `--data-binary @tmpfile.json` вместо stdin:
```python
with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
    json.dump(body, f, ensure_ascii=False)
    tmpfile = f.name
r = subprocess.run(["curl", "--data-binary", "@" + tmpfile, ...])
os.unlink(tmpfile)
```
