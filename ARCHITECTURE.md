# LM STUDIO LOCAL ENSEMBLE — Architecture

## Flow

```
User Task
    ↓
┌─────────────────────────────┐
│    5 Workers (LM Studio)    │
│  W4  W5  W2  W1  W9         │  ← последовательная загрузка + генерация
│  lms load → API → lms unload│
└──────────┬──────────────────┘
           ↓
┌─────────────────────────────┐
│   Arbiter (fallback chain)  │
│                             │
│  1. minimax-m3:cloud        │  ← Ollama API (основной)
│  2. qwen3-coder:480b-cloud  │  ← Ollama API (запасной)
│  3. nemotron-3-ultra-free   │  ← OpenCode Zen (резерв)
│                             │
│  ШАГ 1: Оценка (4 критерия) │
│  ШАГ 2: Синтез кода         │
│  ШАГ 3: Проверка ошибок     │
└──────────┬──────────────────┘
           ↓
    Финальный код
```

## Workers

| ID | Model | Size | Architecture | tok/s | Loading |
|----|-------|------|-------------|-------|---------|
| W4 | qwen3.6-claude4.7-distill | 25 GB | MoE 256x2.6B | 35.4 | 42s |
| W5 | A5 — qwen3.6-35b-a3b | 38 GB | MoE 35B-A3B | 18.9 | 68s |
| W1 | qwen3-coder-next | 43 GB | MoE 512x2.5B | 56.1 | 75s |
| W2 | nemotron-3-nano-30b | 34 GB | MoE 30B-A3B | 18.6 | 53s |
| W9 | rnj-1-instruct | 5 GB | Dense | 278 | 9s |

## Arbiter Chain

```
if minimax-m3:cloud available → use it
elif qwen3-coder:480b-cloud available → use it
else → nemotron-3-ultra-free (OpenCode Zen)
```

## Test Results Summary

| Model | Avg Score | Best Role |
|-------|-----------|-----------|
| W4 — qwen3.6-claude4.7 | 35/40 | Best worker |
| minimax-m3:cloud synth | 36/40 | Best synthesis |
| Nemotron-3-Ultra-Free | 34/40 | Good synthesis |
