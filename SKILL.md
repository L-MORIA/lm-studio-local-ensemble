---
name: lm-studio-local-ensemble
description: "Локальный ансамбль AI для генерации кода на базе LM Studio: 5 рабочих (qwen3.6-claude4.7, A5-qwen3.6-35b, nemotron-3-nano-30b, qwen3-coder-next, rnj-1-instruct) + арбитр minimax-m3:cloud / qwen3-coder:480b-cloud / nemotron-3-ultra-free"
version: 1.0.0
author: L-MORIA
platforms: [windows, linux, macos]
---

# LM STUDIO LOCAL ENSEMBLE

## Состав

**Рабочие (LM Studio):**
- W4 — qwen3.6-claude4.7-distill (25 GB, 35 tok/s, 35/40)
- W5 — A5 — qwen3.6-35b-a3b (38 GB, 19 tok/s, 34/40)
- W1 — qwen3-coder-next (43 GB, 56 tok/s, 32/40)
- W2 — nemotron-3-nano-30b (34 GB, 19 tok/s, 27/40)
- W9 — rnj-1-instruct (5 GB, 278 tok/s, 24/40)

**Арбитры (порядок):**
1. minimax-m3:cloud (Ollama) — основной
2. qwen3-coder:480b-cloud (Ollama) — запасной
3. nemotron-3-ultra-free (OpenCode Zen) — резерв

## Промпт арбитра

```python
ARBITER_PROMPT = """Ты — арбитр-синтезатор кода.

### ШАГ 1: АНАЛИЗ И ОЦЕНКА
Корректность X/10, Читаемость X/10,
Производительность X/10, Структура X/10.

### ШАГ 2: СИНТЕЗ
Создай ИТОГОВУЮ версию. Полный код. Без обрывов.

### ШАГ 3: ПРОВЕРКА
Какие ошибки найдены и исправлены.
"""
```

## Запуск

```bash
python scripts/run_ensemble.py "Твоя задача"
```

## Известные проблемы и решения

| Проблема | Решение |
|----------|---------|
| minimax-m3:cloud не отвечает | Передавать JSON через `--data-binary @file`, не через stdin. Убрать `max_tokens` и `options` |
| qwen3-coder:480b-cloud не отвечает | То же решение — `--data-binary @file` |
| LM Studio HTTP 400 | Модель не успела загрузиться. Исправлено: ждём статус Ready через `lms ps` |
| Модели загружаются 2 раза | После `lms unload --all` ждём "No models" через `lms ps` (до 20s) |

## Требования

- LM Studio с API Server на localhost:1234
- Ollama для облачных арбитров
- 200+ GB на диске для моделей
