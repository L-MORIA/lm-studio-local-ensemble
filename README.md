# LM STUDIO LOCAL ENSEMBLE 🤖

Локальный ансамбль AI-моделей на базе **LM Studio** для генерации и синтеза кода.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey)

---

## Состав

| Роль | Модель | Размер | tok/s | Оценка |
|------|--------|--------|-------|--------|
| 🏆 **Арбитр** (основной) | **minimax-m3:cloud** (облачный) | — | — | **36/40** |
| 🥈 Арбитр (запасной) | qwen3-coder:480b-cloud (облачный) | — | — | — |
| 🥉 Арбитр (резерв) | nemotron-3-ultra-free (OpenCode Zen) | — | — | — |
| ✅ **W4** 🏆 | **qwen3.6-claude4.7-distill** | 25 GB | 35.4 | **35/40** |
| ✅ **W5** | A5 — qwen3.6-35b-a3b | 38 GB | 18.9 | 34/40 |
| ✅ **W1** | qwen3-coder-next | 43 GB | **56.1** | 32/40 |
| ✅ **W2** | nemotron-3-nano-30b | 34 GB | 18.6 | 27/40 |
| ✅ **W9** | rnj-1-instruct | 5 GB | 278 | 24/40 |

---

## Архитектура

```
Пользователь → Задача
      ↓
LM Studio (5 рабочих последовательно)
  W4 → qwen3.6-claude4.7-distill (25 GB)
  W5 → A5-qwen3.6-35b (38 GB)
  W2 → nemotron-3-nano-30b (34 GB)
  W1 → qwen3-coder-next (43 GB)
  W9 → rnj-1-instruct (5 GB)
      ↓
Арбитр (minimax-m3:cloud → qwen3-coder:480b-cloud → nemotron-3-ultra-free)
  ШАГ 1: Оценка каждой модели
  ШАГ 2: Синтез улучшенного кода
  ШАГ 3: Проверка на ошибки
      ↓
Финальный код
```

---

## Быстрый старт

```bash
# 1. Клонировать
git clone https://github.com/L-MORIA/lm-studio-local-ensemble.git
cd lm-studio-local-ensemble

# 2. Запустить LM Studio (сервер на порту 1234)
# Убедиться что API Server включён в настройках LM Studio

# 3. Загрузить модели
"C:/Users/User/.lmstudio/bin/lms" load qwen3.6-35b-a3b-claude-4.7-opus-reasoning-distilled
"C:/Users/User/.lmstudio/bin/lms" load qwen_qwen3.6-35b-a3b
"C:/Users/User/.lmstudio/bin/lms" load nemotron-3-nano-30b-a3b
"C:/Users/User/.lmstudio/bin/lms" load qwen3-coder-next
"C:/Users/User/.lmstudio/bin/lms" load rnj-1-instruct

# 4. Запустить ансамбль
python scripts/run_ensemble.py "Твоя задача по кодингу"
```

---

## Системные требования

- **GPU:** 16GB+ VRAM (RTX 5060 Ti / RTX 4090)
- **RAM:** 32+ GB (рекомендуется 64+)
- **Диск:** 200+ GB свободного места для моделей
- **Ollama:** 0.30.11+ (для облачных арбитров)
- **OpenCode Zen:** аккаунт (для резервного арбитра)

---

## Результаты тестов

| Тест | Задача | Победитель | Оценка |
|------|--------|-----------|--------|
| 1 (средняя) | AsyncCSVParser | W4 qwen3.6-claude4.7 | 29/40 |
| 2 (сложная) | FastAPI Todo | W4 + W5 | 35/40 |
| 3 (средняя, новая) | AsyncTTLCache | W4 + minimax синтез | **36/40** |

Подробно: [TEST_REPORT.md](TEST_REPORT.md)

---

## Лицензия

MIT — Copyright (c) 2026 L-MORIA
