#!/usr/bin/env python
"""Тест LM Studio модели — полный цикл: unload -> load -> cold -> hot"""
import json, subprocess, sys, time, os, urllib.request

LMS = os.path.join(os.path.expanduser("~"), ".lmstudio", "bin", "lms.exe")
LM_API = "http://localhost:1234/v1/chat/completions"
TASK = "Напиши класс AsyncCSVParser, который асинхронно читает CSV-файл, валидирует строки по схеме (типы колонок), возвращает список словарей. Обработай ошибки: неправильный тип, пустые строки, кодировка. Добавь type hints."
MAX_TOKENS = 10000
TIMEOUT = 1800

MODEL = sys.argv[1] if len(sys.argv) > 1 else ""
LABEL = sys.argv[2] if len(sys.argv) > 2 else MODEL
if not MODEL:
    print("Usage: python test_lm.py <model> <label>")
    sys.exit(1)

def get_load_name(name):
    n = name.replace(" (1 variant)", "")
    return n.split("/")[-1]

def lm_request(model_name, prompt):
    payload = {
        "model": model_name,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": MAX_TOKENS,
        "temperature": 0.3,
        "stream": False
    }
    pdata = json.dumps(payload).encode()
    req = urllib.request.Request(LM_API, data=pdata,
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read())

print("=== ШАГ 1: выгружаю все модели ===")
try:
    subprocess.run([LMS, "unload", "--all"], capture_output=True, timeout=30)
except: pass
time.sleep(2)

print("=== ШАГ 2: загружаю модель ===")
t0 = time.time()
load_name = get_load_name(MODEL)
r = subprocess.run([LMS, "load", load_name], capture_output=True, text=True, timeout=TIMEOUT)
load_time = time.time() - t0
out = (r.stdout + r.stderr).lower()
print(f"  lms load: {load_time:.1f}s")
time.sleep(3)

print("=== ШАГ 3: холодный старт ===")
content = ""
completion_tokens = 0
total_cold = 0
tok_s = 0
try:
    t0 = time.time()
    data = lm_request(MODEL, TASK)
    total_cold = time.time() - t0
    content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
    completion_tokens = data.get("usage", {}).get("completion_tokens", 0)
    gen_time = max(total_cold - load_time, 0.1)
    tok_s = completion_tokens / gen_time if gen_time > 0 and completion_tokens > 0 else 0
    print(f"  {total_cold:.1f}s | {completion_tokens} tok | {tok_s:.1f} tok/s | {len(content)} chars")
except Exception as e:
    print(f"  ERROR: {e}")

print("=== ШАГ 4: горячий старт ===")
total_hot = 0
tok_s_hot = 0
if content:
    try:
        t0 = time.time()
        data2 = lm_request(MODEL, TASK)
        total_hot = time.time() - t0
        c2 = data2.get("choices", [{}])[0].get("message", {}).get("content", "")
        ct2 = data2.get("usage", {}).get("completion_tokens", 0)
        tok_s_hot = ct2 / total_hot if total_hot > 0 and ct2 > 0 else 0
        print(f"  {total_hot:.1f}s | {tok_s_hot:.1f} tok/s | {len(c2)} chars")
    except Exception as e:
        print(f"  ERROR: {e}")

print("=== ШАГ 5: выгружаю модель ===")
try:
    subprocess.run([LMS, "unload", "--all"], capture_output=True, timeout=30)
except: pass

print("=== ШАГ 6: сохраняю ===")
base = "F:/LM-STUDIO-LOCAL-ENSEMBLE/test_results"
os.makedirs(base, exist_ok=True)
if content:
    with open(f"{base}/{LABEL}.py", "w", encoding="utf-8") as f:
        f.write(content)
metrics = {
    "model": MODEL, "label": LABEL,
    "load_time_s": round(load_time, 1),
    "cold_total_s": round(total_cold, 1),
    "hot_total_s": round(total_hot, 1),
    "gen_tok_s_cold": round(tok_s, 1),
    "gen_tok_s_hot": round(tok_s_hot, 1),
    "completion_tokens_cold": completion_tokens,
    "chars_cold": len(content),
}
with open(f"{base}/{LABEL}_metrics.json", "w") as f:
    json.dump(metrics, f, indent=2)

print(f"\nИТОГ {LABEL}: load={load_time:.1f}s cold={total_cold:.1f}s ({tok_s:.1f} tok/s) hot={total_hot:.1f}s ({tok_s_hot:.1f} tok/s) code={len(content)} chars")
