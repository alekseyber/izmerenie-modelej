#!/usr/bin/env python3
"""Базовая линия на любом OpenAI-совместимом провайдере: DeepSeek или SiliconFlow.

Нужен, чтобы сравнивать GigaChat не только с DeepSeek, но и с другими дешёвыми
моделями (Qwen на SiliconFlow). Формат результата совпадает с run_tasks.py —
judge_runs.py и summarize() читают его без правок.

Примеры:
  python3 baseline_run.py --provider deepseek --models deepseek-flash
  python3 baseline_run.py --provider silicon --models Qwen/Qwen3.8-27B
  python3 baseline_run.py --provider silicon --models Qwen/Qwen3.8-2.4T-A95B --set everyday-set.json
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from scoring import SYSTEMS, check  # noqa: E402

PROVIDERS = {
    'deepseek': {'url': 'https://api.deepseek.com/v1/chat/completions', 'env': 'DEEPSEEK_API_KEY'},
    'silicon': {'url': 'https://api.siliconflow.com/v1/chat/completions',
                'env': 'SILICON_FLOW_AI_API_KEY'},
}
MAX_TOKENS = 4096   # одинаковый бюджет всем: reasoning-модели иначе тратят его целиком


def ask(url, key, model, task, system_key, max_tokens=MAX_TOKENS):
    msgs = []
    if system_key:
        msgs.append({'role': 'system', 'content': SYSTEMS[system_key]})
    msgs.append({'role': 'user', 'content': task})
    body = json.dumps({'model': model, 'messages': msgs, 'max_tokens': max_tokens,
                       'temperature': 0, 'stream': False}).encode()
    req = urllib.request.Request(url, data=body, headers={
        'Content-Type': 'application/json', 'Authorization': 'Bearer ' + key}, method='POST')
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            d = json.loads(r.read().decode())
        ch = (d.get('choices') or [{}])[0]
        msg = ch.get('message') or {}
        usage = d.get('usage') or {}
        reasoning = (usage.get('completion_tokens_details') or {}).get('reasoning_tokens')
        if not reasoning and msg.get('reasoning_content'):
            reasoning = len(msg['reasoning_content']) // 4        # оценка, если провайдер не отдал счётчик
        return {'answer': msg.get('content') or '', 'finish': ch.get('finish_reason'),
                'usage': usage, 'reasoning_tokens': reasoning,
                'latency': round(time.time() - t0, 2), 'error': None}
    except urllib.error.HTTPError as e:
        return {'answer': '', 'usage': None, 'latency': round(time.time() - t0, 2),
                'error': f'HTTP {e.code}: {e.read().decode()[:200]}'}
    except Exception as e:
        return {'answer': '', 'usage': None, 'latency': round(time.time() - t0, 2),
                'error': f'{type(e).__name__}: {str(e)[:160]}'}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--provider', required=True, choices=sorted(PROVIDERS))
    ap.add_argument('--models', required=True)
    ap.add_argument('--set', default='everyday-set.json')
    a = ap.parse_args()
    cfg = PROVIDERS[a.provider]
    key = os.environ.get(cfg['env'], '')
    if not key:
        sys.exit(f'нет ключа {cfg["env"]} в окружении')
    models = [m.strip() for m in a.models.split(',') if m.strip()]
    set_path = os.path.join(HERE, a.set)
    # Прямые линии (deepseek/silicon) раньше шли мимо утверждения: набор мог быть
    # изменён после «набор ок», и никто бы этого не заметил.
    from run_tasks import gate, set_fingerprint
    if not gate(set_path):
        sys.exit(3)
    fp = set_fingerprint(set_path)
    tasks = json.load(open(set_path, encoding='utf-8'))['задачи']

    run = {'kind': 'main', 'started': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'set': a.set,
           'set_sha256': fp['sha256'], 'set_approved_sha256': fp['approved_sha256'],
           'set_tasks_sha256': fp['tasks_sha256'],
           'provider': a.provider, 'results': {}}
    for m in models:
        rows = []
        for t in tasks:
            r = ask(cfg['url'], key, m, t['task'], t.get('system'))
            r['id'], r['категория'] = t['id'], t['категория']
            r['verdict'] = check(t, r['answer'])
            rows.append(r)
            print(f"{m:28} {t['id']:17} {r['verdict'][:22]:24} {r['latency']:6.1f}s "
                  f"reasoning={r.get('reasoning_tokens')}" + (f" ОШИБКА {r['error']}" if r['error'] else ''),
                  flush=True)
        run['results'][f'{a.provider}:{m}'] = rows

    os.makedirs(os.path.join(HERE, 'runs'), exist_ok=True)
    stamp = time.strftime('%Y-%m-%d_%H%M%S') + f'_{a.provider}'
    out = os.path.join(HERE, 'runs', f'{stamp}.json')
    json.dump(run, open(out, 'w'), ensure_ascii=False, indent=1)

    from run_tasks import summarize
    summarize(run, {t['id']: t for t in tasks})
    print('файл:', out)


if __name__ == '__main__':
    main()
