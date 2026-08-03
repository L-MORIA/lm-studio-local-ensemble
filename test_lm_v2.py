#!/usr/bin/env python
"""Тест LM Studio — 1 запрос, max_tokens=8000, timeout=1500s"""
import json, subprocess, sys, time, os, urllib.request

LMS = os.path.join(os.path.expanduser("~"), ".lmstudio", "bin", "lms.exe")
LM_API = "http://localhost:1234/v1/chat/completions"
TASK = "Напиши класс AsyncCSVParser, который асинхронно читает CSV-файл, валидирует строки по схеме (типы колонок), возвращает список словарей. Обработай ошибки: неправильный тип, пустые строки, кодировка. Добавь type hints. Напиши ПОЛНЫЙ законченный код."
MAX_TOKENS = 8000
TIMEOUT = 1500

MODEL = sys.argv[1] if len(sys.argv) > 1 else ""
if not MODEL:
    print("Usage: python test_lm_v2.py <model> <label>")
    sys.exit(1)
LABEL = sys.argv[2] if len(sys.argv) > 2 else MODEL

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
    with urllib.request.urlopen(urllib.request.Request(
        LM_API, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"}), timeout=TIMEOUT) as resp:
        return json.loads(resp.read())

try:
    subprocess.run([LMS, "unload", "--all"], capture_output=True, timeout=30)
except: pass
time.sleep(2)

print(f"Загружаю {MODEL}...")
t0 = time.time()
r = subprocess.run([LMS, "load", get_load_name(MODEL)], capture_output=True, text=True, timeout=TIMEOUT)
load_time = time.time() - t0
print(f"  load: {load_time:.1f}s")
time.sleep(3)

print("Генерация...")
try:
    t0 = time.time()
    data = lm_request(MODEL, TASK)
    total = time.time() - t0
    content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
    ct = data.get("usage", {}).get("completion_tokens", 0)
    tok_s = ct / max(total - load_time, 0.1) if ct > 0 else 0
    print(f"  {total:.1f}s | {ct} tok | {tok_s:.1f} tok/s | {len(content)} chars")
except Exception as e:
    print(f"  ERROR: {e}")
    content = ""

try:
    subprocess.run([LMS, "unload", "--all"], capture_output=True, timeout=30)
except: pass

base = "F:/LM-STUDIO-LOCAL-ENSEMBLE/test_results_v2"
os.makedirs(base, exist_ok=True)
if content:
    with open(f"{base}/{LABEL}.py", "w", encoding="utf-8") as f: f.write(content)
    with open(f"{base}/{LABEL}_metrics.json", "w") as f:
        json.dump({"model":MODEL,"label":LABEL,"load_s":round(load_time,1),"total_s":round(total,1),
                    "tok_s":round(tok_s,1),"chars":len(content)}, f, indent=2)
    print(f"ИТОГ {LABEL}: {total:.1f}s ({tok_s:.1f} tok/s) {len(content)} chars")
