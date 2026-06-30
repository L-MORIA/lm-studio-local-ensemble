#!/usr/bin/env python
"""LM STUDIO LOCAL ENSEMBLE — 5 workers + arbiter-synthesizer"""
import json, subprocess, sys, time, os, urllib.request

LMS = os.path.join(os.path.expanduser("~"), ".lmstudio", "bin", "lms.exe")
LM_API = "http://localhost:1234/v1/chat/completions"
OLLAMA_API = "http://localhost:11434/api/chat"
OC_PROVIDER = "opencode-zen"

WORKERS = [
    ("W4", "qwen3.6-35b-a3b-claude-4.7-opus-reasoning-distilled", "qwen3.6-claude4.7"),
    ("W5", "qwen_qwen3.6-35b-a3b", "A5 — qwen3.6-35b"),
    ("W2", "nemotron-3-nano-30b-a3b", "nemotron-3-nano-30b"),
    ("W1", "qwen3-coder-next", "qwen3-coder-next"),
    ("W9", "rnj-1-instruct", "rnj-1-instruct"),
]

ARBITERS = [
    ("minimax-m3:cloud", "ollama"),
    ("qwen3-coder:480b-cloud", "ollama"),
    ("nemotron-3-ultra-free", "opencode-zen"),
]

TASK = sys.argv[1] if len(sys.argv) > 1 else input("Введите задачу: ")

ARBITER_PROMPT = """Ты — арбитр-синтезатор кода. Твоя задача — проанализировать, оценить и улучшить код.

### ЗАДАЧА
{task}

### РЕШЕНИЯ
{solutions}

### ШАГ 1: АНАЛИЗ И ОЦЕНКА
Для каждого решения напиши:

**Модель: [название]**
- Корректность: X/10
- Читаемость: X/10
- Производительность: X/10
- Структура: X/10
- Достоинства: (что сделано хорошо)
- Недостатки: (что можно улучшить, какие ошибки)

### ШАГ 2: СИНТЕЗ
Создай ИТОГОВУЮ УЛУЧШЕННУЮ ВЕРСИЮ кода:
- Возьми лучшие решения из каждого варианта
- Исправь все найденные ошибки
- Напиши ПОЛНЫЙ РАБОЧИЙ КОД. Без обрывов. С type hints и docstrings.

### ШАГ 3: ПРОВЕРКА
После кода напиши:
**Проверка на ошибки:**
- Какие ошибки были найдены в исходных решениях
- Какие из них исправлены в итоговой версии
- Какие потенциальные проблемы проверены

### ФОРМАТ ОТВЕТА
=== ОЦЕНКИ ===
...
=== ИТОГОВЫЙ КОД ===
```python
...
```
=== ПРОВЕРКА ===
..."""

def lm_request(model, prompt, max_tok=20000, timeout=1500):
    p = json.dumps({"model":model,"messages":[{"role":"user","content":prompt}],"max_tokens":max_tok,"temperature":0.3,"stream":False}).encode()
    with urllib.request.urlopen(urllib.request.Request(LM_API, data=p, headers={"Content-Type":"application/json"}), timeout=timeout) as r:
        return json.loads(r.read())

def ollama_request(model, prompt, max_tok=20000, timeout=600):
    p = json.dumps({"model":model,"messages":[{"role":"user","content":prompt}],"stream":False,"options":{"num_ctx":65536,"temperature":0.2}}).encode()
    r = subprocess.run(["curl","-s","--max-time",str(timeout),"-X","POST","-H","Content-Type: application/json; charset=utf-8","--data-binary","-",OLLAMA_API], input=p, capture_output=True, text=False, timeout=timeout+10)
    return json.loads(r.stdout.decode("utf-8", errors="ignore"))

def check_arbiter(provider):
    if provider == "ollama":
        r = subprocess.run(["curl","-s","--max-time","5",OLLAMA_API.replace("/chat","/tags")], capture_output=True, text=True, timeout=10)
        return r.returncode == 0
    return True  # opencode-zen всегда проверяется через hermes

def call_arbiter(model, provider, prompt):
    if provider == "ollama":
        return ollama_request(model, prompt)
    else:
        r = subprocess.run(["hermes","chat","-q",prompt,"--provider","opencode-zen","-m",model], capture_output=True, text=True, timeout=600)
        return {"message": {"content": r.stdout}}

def check_lmstudio():
    try:
        r = subprocess.run(["curl","-s","--max-time","5",LM_API.replace("/chat/completions","/models")], capture_output=True, text=True, timeout=10)
        return r.returncode == 0
    except:
        return False

def load_model(model):
    name = model.split("/")[-1].replace(" (1 variant)", "")
    subprocess.run([LMS, "unload", "--all"], capture_output=True, timeout=30)
    time.sleep(2)
    subprocess.run([LMS, "load", name], capture_output=True, timeout=1500)
    time.sleep(3)

print("="*60)
print("  LM STUDIO LOCAL ENSEMBLE")
print("="*60)
print(f"Задача: {TASK[:60]}...\n")

# ===== РАБОЧИЕ =====
results = {}
for wid, mname, mlabel in WORKERS:
    print(f"[{wid}] {mlabel}... ", end="", flush=True)
    load_model(mname)
    t0 = time.time()
    try:
        data = lm_request(mname, TASK, max_tok=20000, timeout=1500)
        t = time.time() - t0
        code = data.get("choices",[{}])[0].get("message",{}).get("content","")
        print(f"{t:.0f}s ({len(code)} chars)")
    except Exception as e:
        t = time.time() - t0
        print(f"{t:.0f}s ❌ {e}")
        code = ""
    results[wid] = (mlabel, len(code), code)

# ===== АРБИТР =====
import os as _os
_run_dir = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "run_results")
_os.makedirs(_run_dir, exist_ok=True)

solutions_text = ""
for wid in results:
    if results[wid][1] > 100:
        solutions_text += f"\n--- {results[wid][0]} ---\n{results[wid][2][:5000]}\n"

prompt = ARBITER_PROMPT.format(task=TASK, solutions=solutions_text)

print(f"\nПоиск доступного арбитра...")
arbiter_used = None
for arb_model, arb_provider in ARBITERS:
    if check_arbiter(arb_provider):
        try:
            print(f"[{arb_model}] (provider: {arb_provider})... ", end="", flush=True)
            t0 = time.time()
            data = call_arbiter(arb_model, arb_provider, prompt)
            t = time.time() - t0
            if isinstance(data, dict) and data.get("message",{}).get("content"):
                verdict = data["message"]["content"]
                print(f"{t:.0f}s ({len(verdict)} chars)")
                arbiter_used = arb_model
                break
            else:
                print(f"пустой ответ")
        except Exception as e:
            print(f"❌ {e}")
    else:
        print(f"[{arb_model}] недоступен")

if not arbiter_used:
    print("❌ Нет доступных арбитров!")
    sys.exit(1)

print(f"\nАрбитр: {arbiter_used}")
with open(_os.path.join(_run_dir, "verdict.txt"), "w", encoding="utf-8") as f:
    f.write(verdict)
print(verdict)

subprocess.run([LMS, "unload", "--all"], capture_output=True, timeout=30)
print(f"\nГотово. Арбитр: {arbiter_used}")
