#!/usr/bin/env python3
"""Прогон для измерения воспроизводимости: три оси, единый формат строк.

Оси:
  determinism — repeat при temperature=0 (шум платформы): 30 задач, 3 повтора;
  dispersion  — выборка при temperature=0.7 (разброс поведения): 8 задач, 10 сэмплов;
  cache       — обратный порядок задач при temperature=0 (проверка серверного кэша).

Каждая строка результата: модель, задача, номер сэмпла, ответ, вердикт, usage, латентность.
Дальше всё считается скриптом analyze_repro.py по сохранённым ответам.
"""
import argparse
import hashlib
import json
import os
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from scoring import SYSTEMS, check  # noqa: E402

def checker_sha():
    with open(os.path.join(HERE, 'run_tasks.py'), 'rb') as fh:
        return hashlib.sha256(fh.read()).hexdigest()[:16]


PROVIDERS = {
    'deepseek': ('https://api.deepseek.com/v1/chat/completions', 'DEEPSEEK_API_KEY'),
    'silicon': ('https://api.siliconflow.com/v1/chat/completions', 'SILICON_FLOW_AI_API_KEY'),
}
DISPERSION_TASKS = ['ad-bike', 'summary-sleep', 'count-nested-01', 'count-steps-01',
                    'hal-premise-01', 'hal-source-01', 'if-facts-05', 'miss-amount-01']
CACHE_TASKS = ['ad-bike', 'count-nested-01', 'hal-premise-01', 'if-facts-03', 'miss-date-01']


def load_core(ids=None):
    path = os.path.join(HERE, 'core-set.json')
    tasks = json.load(open(path, encoding='utf-8'))['задачи']
    by_id = {t['id']: t for t in tasks}
    if ids is None:
        return tasks
    missing = [i for i in ids if i not in by_id]
    if missing:
        sys.exit(f'нет задач в core-set: {missing}')
    return [by_id[i] for i in ids]


def ask(model, task, temperature, provider, key):
    if provider == 'gigachat':
        from gigachat_auth import chat
        msgs = []
        if task.get('system'):
            msgs.append({'role': 'system', 'content': SYSTEMS[task['system']]})
        msgs.append({'role': 'user', 'content': task['task']})
        t0 = time.time()
        d = chat(model, msgs, max_tokens=4096, temperature=temperature)
        msg = d['choices'][0]['message']
        return ((msg.get('content') or ''), time.time() - t0,
                d['choices'][0].get('finish_reason'), d.get('usage'))
    else:
        base, _ = PROVIDERS[provider]
        prompt = task['task']
        if task.get('system'):
            prompt = 'Отвечай коротко и по делу.\n\n' + prompt
        body = {'model': model, 'messages': [{'role': 'user', 'content': prompt}],
                'temperature': temperature, 'max_tokens': 4096, 'stream': False}
        req = urllib.request.Request(base, data=json.dumps(body).encode(), method='POST',
                                     headers={'Content-Type': 'application/json',
                                              'Authorization': 'Bearer ' + key})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=180) as r:
        d = json.loads(r.read())
    msg = d['choices'][0]['message']
    return (msg.get('content') or ''), time.time() - t0, d['choices'][0].get('finish_reason'), d.get('usage')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--axis', required=True, choices=['determinism', 'dispersion', 'cache'])
    ap.add_argument('--provider', required=True, choices=['gigachat', 'deepseek', 'silicon'])
    ap.add_argument('--models', required=True)
    ap.add_argument('--samples', type=int, default=0)
    ap.add_argument('--temperature', type=float, default=0.0)
    a = ap.parse_args()

    # Набор осей — тот же утверждённый core-set: если он изменился после утверждения,
    # измерение воспроизводимости ничего не значит.
    core_path = os.path.join(HERE, 'core-set.json')
    if os.path.exists(core_path):
        from run_tasks import gate
        if not gate(core_path):
            sys.exit(3)

    if a.axis == 'determinism':
        tasks, samples, temp = load_core(), a.samples or 3, 0.0
    elif a.axis == 'dispersion':
        tasks, samples, temp = load_core(DISPERSION_TASKS), a.samples or 10, 0.7
    else:
        tasks, samples, temp = load_core(CACHE_TASKS), a.samples or 1, 0.0
        tasks = list(reversed(tasks))

    key = ''
    if a.provider == 'gigachat':
        from gigachat_auth import read_key
        key = read_key()          # ключ авторизации из GIGACHAT_KEY_FILE / GIGACHAT_KEY
    else:
        key = os.environ.get(PROVIDERS[a.provider][1]) or ''
        if not key:
            sys.exit(f'нет ключа {PROVIDERS[a.provider][1]}')

    run = {'kind': 'repro', 'started': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'axis': a.axis,
           'provider': a.provider, 'temperature': temp, 'samples': samples,
           'set_sha': json.load(open(os.path.join(HERE, 'core-set.approved.json')))['sha256'],
           'checker_sha': checker_sha(),
           'tasks': [t['id'] for t in tasks], 'results': {}}
    for model in [m.strip() for m in a.models.split(',') if m.strip()]:
        rows = []
        for t in tasks:
            for s in range(samples):
                try:
                    ans, lat, fin, usage = ask(model, t, temp, a.provider, key)
                    err = None
                except Exception as e:
                    ans, lat, fin, usage, err = '', 0.0, None, None, f'{type(e).__name__}: {e}'
                rows.append({'id': t['id'], 'sample': s, 'answer': ans, 'verdict': check(t, ans),
                             'latency': round(lat, 2), 'finish': fin, 'usage': usage, 'error': err})
            got = [r['verdict'] for r in rows[-samples:]]
            print(f"{model:34} {t['id']:18} {got}", flush=True)
        run['results'][model] = rows
    runs_dir = os.path.join(os.path.dirname(HERE), 'runs')
    os.makedirs(runs_dir, exist_ok=True)
    out = os.path.join(runs_dir, f'repro-{a.axis}-{time.strftime("%Y-%m-%d_%H%M%S")}_{a.provider}.json')
    json.dump(run, open(out, 'w'), ensure_ascii=False, indent=1)
    print('файл:', out)


if __name__ == '__main__':
    main()
