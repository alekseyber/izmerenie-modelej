#!/usr/bin/env python3
"""Своя модель в замере: прогон любого OpenAI-совместимого API по утверждённому набору.

Скрипт нужен читателю, который хочет добавить свою линейку и получить вердикты
по тем же правилам, что в замере. Проверки берутся из `scoring.py` — не копируются,
поэтому сравнение остаётся честным: одна и та же задача, одна и та же сверка ответа.

Примеры:
  export MY_API_KEY=...                       # ключ провайдера, в файл не пишется
  python3 run_own_model.py --set everyday-set.json \\
      --model my-model --base-url https://api.example.com/v1

  # только первые пять задач — быстрая проверка, что всё настроено
  python3 run_own_model.py --set everyday-set.json --model my-model \\
      --base-url https://api.example.com/v1 --limit 5

  # свой набор (не из замера) — прогон разрешён только с явным флагом
  python3 run_own_model.py --set my-set.json --model my-model \\
      --base-url https://api.example.com/v1 --allow-unapproved

  # GigaChat: интерфейс тот же, но нужен OAuth-токен по ключу авторизации
  export GIGACHAT_KEY_FILE=~/gigachat_key
  python3 run_own_model.py --set everyday-set.json --provider gigachat \\
      --model GigaChat-3-Ultra

Как читать итог: `подтверждено` — доля задач, где ответ прошёл проверку;
`пустых` — ответы с пустой строкой (лимит токенов, отказ модели); по правилу
замера пустой ответ считается нерешённой задачей, а не пропуском.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from run_tasks import gate, set_fingerprint, summarize  # noqa: E402
from scoring import SYSTEMS, check  # noqa: E402

DEFAULT_MAX_TOKENS = 4096   # одинаковый бюджет всем: reasoning-модели иначе съедают его целиком


def endpoint(base_url):
    """Полный адрес комплишена. Терпим оба вида: с `/v1` и с уже дописанным `/chat/completions`."""
    url = base_url.rstrip('/')
    return url if url.endswith('/chat/completions') else url + '/chat/completions'


def ask(base_url, key, model, task, system_key, max_tokens, timeout=300):
    """Один вызов чат-комплишена. Ошибка возвращается как данные, а не как исключение:

    прогон не должен обрываться на первой же неудаче — иначе не видно, где именно
    модель не справилась.
    """
    msgs = []
    if system_key:
        msgs.append({'role': 'system', 'content': SYSTEMS[system_key]})
    msgs.append({'role': 'user', 'content': task})
    body = json.dumps({'model': model, 'messages': msgs, 'max_tokens': max_tokens,
                       'temperature': 0, 'stream': False}).encode()
    req = urllib.request.Request(endpoint(base_url), data=body,
                                 headers={'Content-Type': 'application/json',
                                          'Authorization': 'Bearer ' + key}, method='POST')
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.loads(r.read().decode())
        ch = (d.get('choices') or [{}])[0]
        return {'answer': (ch.get('message') or {}).get('content') or '',
                'finish': ch.get('finish_reason'), 'usage': d.get('usage'),
                'latency': round(time.time() - t0, 2), 'error': None}
    except urllib.error.HTTPError as e:
        return {'answer': '', 'finish': None, 'usage': None,
                'latency': round(time.time() - t0, 2),
                'error': 'HTTP %s: %s' % (e.code, e.read().decode()[:200])}
    except Exception as e:  # noqa: BLE001 — сеть, таймаут, кривой JSON
        return {'answer': '', 'finish': None, 'usage': None,
                'latency': round(time.time() - t0, 2),
                'error': '%s: %s' % (type(e).__name__, str(e)[:160])}


def ask_gigachat(key, model, task, system_key, max_tokens, key_file=None):
    """Тот же вызов, но через OAuth: токен получает и обновляет gigachat_auth."""
    from gigachat_auth import chat
    msgs = []
    if system_key:
        msgs.append({'role': 'system', 'content': SYSTEMS[system_key]})
    msgs.append({'role': 'user', 'content': task})
    t0 = time.time()
    try:
        d = chat(model, msgs, max_tokens=max_tokens, temperature=0, key=key)
        ch = (d.get('choices') or [{}])[0]
        return {'answer': (ch.get('message') or {}).get('content') or '',
                'finish': ch.get('finish_reason'), 'usage': d.get('usage'),
                'latency': round(time.time() - t0, 2), 'error': None}
    except urllib.error.HTTPError as e:
        return {'answer': '', 'finish': None, 'usage': None,
                'latency': round(time.time() - t0, 2),
                'error': 'HTTP %s: %s' % (e.code, e.read().decode()[:200])}
    except Exception as e:  # noqa: BLE001
        return {'answer': '', 'finish': None, 'usage': None,
                'latency': round(time.time() - t0, 2),
                'error': '%s: %s' % (type(e).__name__, str(e)[:160])}


def main():
    ap = argparse.ArgumentParser(description='Прогон своего OpenAI-совместимого API по набору замера')
    ap.add_argument('--set', required=True, help='файл набора: everyday-set.json, set-code.json, ...')
    ap.add_argument('--model', required=True, help='имя модели у провайдера, как в запросе')
    ap.add_argument('--provider', choices=('openai', 'gigachat'), default='openai',
                    help='openai — любой совместимый API; gigachat — тот же интерфейс, но с OAuth-токеном')
    ap.add_argument('--base-url', default='', help='например https://api.deepseek.com/v1')
    ap.add_argument('--key-file', default='', help='файл с ключом авторизации (для GigaChat)')
    ap.add_argument('--key-env', default='MY_API_KEY', help='имя переменной окружения с ключом')
    ap.add_argument('--out-dir', default=os.path.join(os.path.dirname(HERE), 'runs'))
    ap.add_argument('--max-tokens', type=int, default=DEFAULT_MAX_TOKENS)
    ap.add_argument('--limit', type=int, default=0, help='взять только первые N задач')
    ap.add_argument('--only', default='', help='id задач через запятую')
    ap.add_argument('--allow-unapproved', action='store_true',
                    help='разрешить набор без утверждения (для своего набора)')
    a = ap.parse_args()

    set_path = a.set if os.path.isabs(a.set) else os.path.join(os.path.dirname(HERE), 'sets', a.set)
    if not os.path.exists(set_path):
        raise SystemExit('набор не найден: %s' % set_path)

    if not a.allow_unapproved and not gate(set_path):
        raise SystemExit('прогон остановлен: набор не утверждён или изменён после утверждения')

    data = json.load(open(set_path, encoding='utf-8'))
    tasks = data['задачи']
    if a.only:
        want = {x.strip() for x in a.only.split(',') if x.strip()}
        tasks = [t for t in tasks if t['id'] in want]
    if a.limit:
        tasks = tasks[:a.limit]

    # Пустой список — не «прогон на ноль задач», а ошибка вызова: иначе опечатка в --only
    # запишет пустой файл и код 0, и это прочитают как успех.
    if not tasks:
        ids = [t['id'] for t in data['задачи']][:5]
        raise SystemExit('после фильтра не осталось задач. В наборе id: %s%s' % (
            ', '.join(ids), ' …' if len(data['задачи']) > 5 else ''))

    # Ключ спрашиваем последним: если набор/фильтр заданы неверно, провайдер не нужен.
    key = ''
    if a.provider == 'gigachat':
        # GigaChat: OpenAI-совместимый путь, но с OAuth-токеном вместо статичного ключа.
        from gigachat_auth import read_key
        key = read_key(a.key_file or None)
        base_url = a.base_url or ''
    else:
        if not a.base_url:
            raise SystemExit('для --provider openai нужен --base-url')
        key = os.environ.get(a.key_env, '')
        if not key:
            raise SystemExit('нет ключа: задайте переменную окружения %s' % a.key_env)
        base_url = a.base_url

    print('набор: %s, задач: %d, модель: %s%s' % (
        os.path.basename(set_path), len(tasks), a.model,
        ' (GigaChat напрямую)' if a.provider == 'gigachat' else ''))
    rows = []
    for i, t in enumerate(tasks, 1):
        if a.provider == 'gigachat':
            r = ask_gigachat(key, a.model, t['task'], t.get('system'), a.max_tokens, a.key_file or None)
        else:
            r = ask(base_url, key, a.model, t['task'], t.get('system'), a.max_tokens)
        r['id'] = t['id']
        r['категория'] = t.get('категория')
        r['verdict'] = check(t, r['answer'])
        rows.append(r)
        mark = 'ok' if r['verdict'] == 'ok' else r['verdict']
        print('  [%d/%d] %-24s %-22s %5.1fs%s' % (
            i, len(tasks), t['id'], mark[:22], r['latency'] or 0,
            ' · ' + r['error'][:60] if r['error'] else ''))

    run = {'started': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'set': os.path.basename(set_path),
           'models': [a.model], 'results': {a.model: rows}, 'kind': 'main',
           'provider': 'gigachat' if a.provider == 'gigachat' else a.base_url,
           'fingerprint': set_fingerprint(set_path)}

    os.makedirs(a.out_dir, exist_ok=True)
    out = os.path.join(a.out_dir, 'own-%s-%s.json' % (
        a.model.replace('/', '_'), time.strftime('%Y-%m-%d_%H%M%S')))
    json.dump(run, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    by_id = {t['id']: t for t in tasks}
    stats = summarize(run, by_id)[a.model]
    empty = sum(1 for r in rows if not (r['answer'] or '').strip())
    errors = sum(1 for r in rows if r['error'])
    # Задачи, которым нужен внешний шаг (судья по смыслу, компилятор TypeScript),
    # в зачёт не входят: скрипт их не проверяет. Определяем по ТИПУ проверки из набора,
    # а не по тексту вердикта — иначе задача с другим вердиктом попадёт в механику.
    needs = [r['id'] for r in rows
             if (by_id.get(r['id'], {}).get('check') or {}).get('тип') in ('judge', 'ts_check')]
    mech_rows = [r for r in rows if r['id'] not in set(needs)]
    mech_ok = sum(1 for r in mech_rows if r['verdict'] == 'ok')
    print('\nитог: механика %d/%d · пустых %d · ошибок вызова %d%s' % (
        mech_ok, len(mech_rows), empty, errors,
        ' · требуют внешней проверки %d: %s' % (len(needs), ', '.join(needs[:6])) if needs else ''))
    if stats['fails']:
        print('провалы: ' + ', '.join(stats['fails'][:10]))
    print('файл прогона: %s' % out)


if __name__ == '__main__':
    main()
