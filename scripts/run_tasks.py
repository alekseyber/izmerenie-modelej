#!/usr/bin/env python3
"""Прогон набора задач по моделям GigaChat — так, как он шёл в замере.

Вызовы идут в OpenAI-совместимый интерфейс сервиса; ключ авторизации берётся из
`GIGACHAT_KEY_FILE` или `GIGACHAT_KEY`, OAuth-токен получает и обновляет `gigachat_auth`.

Использование:
  python3 run_tasks.py --models GigaChat-2-Max,GigaChat-3-Ultra,GigaChat-3-Pro
  python3 run_tasks.py --models GigaChat-3-Lightning --set eval-set.json

Пишет runs/<дата>-<время>.json (ответы, usage, латентность) и печатает сводку.
Проверки считаются на месте, тем же модулем `scoring.py`; judge-задачи помечаются
как «нужен судья» — их разбирают отдельно, чтобы не выдавать оценку за факт.

Свою модель проще добавить через `run_own_model.py` (любой OpenAI-совместимый API).
"""
import argparse
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
# Проверки лежат в отдельном модуле: те же правила считают вердикт и для прогона,
# собранного на любом OpenAI-совместимом провайдере.
from scoring import SYSTEMS, check  # noqa: E402

def ask(model, task, system_key, max_tokens=4096):
    """Один вызов GigaChat. Токен получает и обновляет `gigachat_auth`."""
    from gigachat_auth import chat
    msgs = []
    if system_key:
        msgs.append({'role': 'system', 'content': SYSTEMS[system_key]})
    msgs.append({'role': 'user', 'content': task})
    t0 = time.time()
    try:
        d = chat(model, msgs, max_tokens=max_tokens, temperature=0)
        ch = (d.get('choices') or [{}])[0]
        return {'answer': (ch.get('message') or {}).get('content', ''),
                'finish': ch.get('finish_reason'), 'usage': d.get('usage'),
                'latency': round(time.time() - t0, 2), 'error': None}
    except urllib.error.HTTPError as e:
        return {'answer': '', 'finish': None, 'usage': None, 'latency': round(time.time() - t0, 2),
                'error': f'HTTP {e.code}: {e.read().decode()[:200]}'}
    except Exception as e:
        return {'answer': '', 'finish': None, 'usage': None, 'latency': round(time.time() - t0, 2),
                'error': f'{type(e).__name__}: {str(e)[:160]}'}




def approved_path(set_path):
    """Файл утверждения лежит рядом с набором и называется так же с суффиксом .approved."""
    return set_path.replace('.json', '.approved.json')



def set_fingerprint(set_path):
    """Отпечаток набора на момент прогона.

    Полный sha256 файла, sha256 утверждённой версии и отдельный хеш только текстов задач:
    правка блока check меняет полный хеш, но не тексты, и по отпечатку это видно без
    восстановления старых копий.
    """
    raw = open(set_path, 'rb').read()
    data = json.loads(raw.decode('utf-8'))
    texts = [[t['id'], t['task'], t.get('system'), t.get('категория')] for t in data.get('задачи', [])]
    ap = approved_path(set_path)
    return {'sha256': hashlib.sha256(raw).hexdigest(),
            'tasks_sha256': hashlib.sha256(
                json.dumps(texts, ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
            'approved_sha256': (json.load(open(ap, encoding='utf-8')).get('sha256') if os.path.exists(ap) else None)}

def gate(set_path):
    """Пропускает прогон только для утверждённого и чистого набора.

    1) sha256 файла обязан совпасть с тем, что записан в eval-set.approved.json
       (файл появляется только после явного «набор ок» от пользователя);
    2) скан набора обязан быть чистым (в публичной раскладке скана нет — это объявляется).
    Любое изменение набора меняет sha256 — прогон блокируется до нового утверждения.
    """
    try:
        import scan_set as scanner
    except ModuleNotFoundError:
        # Публичная раскладка: файл скана содержит маркеры рабочего контура и не публикуется.
        # Гейт по версиям набора от него не зависит; отсутствие скана честно объявляется.
        scanner = None
    ap_path = approved_path(set_path)
    sha = hashlib.sha256(open(set_path, 'rb').read()).hexdigest()
    if not os.path.exists(ap_path):
        print(f'БЛОК: набор не утверждён (нет {os.path.basename(ap_path)}).\n'
              f'     сначала покажи список пользователю и получи «набор ок».', file=sys.stderr)
        return False
    ap = json.load(open(ap_path, encoding='utf-8'))
    if ap.get('sha256') != sha:
        print(f'БЛОК: набор изменился после утверждения.\n'
              f'     утверждён {ap.get("sha256","")[:12]}, сейчас {sha[:12]} — нужно новое «ок».',
              file=sys.stderr)
        return False
    if scanner is None:
        print('гейт: набор утверждён (%s); скан набора недоступен в этой раскладке — пропущен' % sha[:12])
        return True
    res = scanner.scan_set(set_path)
    if res['findings']:
        scanner.report(res)
        print('БЛОК: в наборе есть находки — не отправляю.', file=sys.stderr)
        return False
    print(f'гейт: набор утверждён {ap.get("approved_at","?")} ({sha[:12]}), скан чистый: '
          f'{res["tasks"]} задач, {res["chars"]} символов')
    return True


def summarize(run, tasks, verbose=True):
    """Считает итоги по типу проверки задачи, а не по строке вердикта.

    Механическая задача засчитывается только при вердикте 'ok'; любая другая строка
    ('не совпало', 'не ловит А123ВС77', 'пунктов 0' и т.п.) — провал. Задача с судьёй
    засчитывается при 'подтверждается'; 'не проверяемо' идёт отдельной колонкой и
    в «подтверждено» не входит.
    """
    out = {}
    for model, rows in run['results'].items():
        mech = [r for r in rows if (tasks.get(r['id'], {}).get('check') or {}).get('тип') != 'judge']
        jud = [r for r in rows if (tasks.get(r['id'], {}).get('check') or {}).get('тип') == 'judge']
        ok_m = sum(1 for r in mech if r['verdict'] == 'ok')
        ok_j = sum(1 for r in jud if (r.get('judge') or {}).get('verdict') == 'подтверждается')
        unv = [r['id'] for r in jud if (r.get('judge') or {}).get('verdict') == 'не проверяемо'
               or not r.get('judge')]
        fails = [f"{r['id']}: {r['verdict']}" for r in mech if r['verdict'] != 'ok']
        fails += [f"{r['id']}: {r['judge']['verdict']}" for r in jud
                  if r.get('judge') and r['judge'].get('verdict') == 'противоречит']
        out[model] = dict(confirmed=ok_m + ok_j, total=len(rows), mech=f'{ok_m}/{len(mech)}',
                          judge=f'{ok_j}/{len(jud)}', unverified=unv, fails=fails)
    if verbose:
        for m, s in out.items():
            print(f"{m:22} подтверждено {s['confirmed']}/{s['total']} · механика {s['mech']} · "
                  f"судья {s['judge']}" + (f" · непроверяемо {s['unverified']}" if s['unverified'] else '')
                  + (f" · провалы {s['fails']}" if s['fails'] else ''))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--models', required=True)
    ap.add_argument('--set', default=os.path.join(HERE, 'eval-set.json'))
    ap.add_argument('--out', default='')
    ap.add_argument('--only', default='', help='перезамерить только эти id через запятую')
    a = ap.parse_args()
    if not gate(a.set):
        sys.exit(3)
    models = [m.strip() for m in a.models.split(',') if m.strip()]
    tasks = json.load(open(a.set, encoding='utf-8'))['задачи']
    if a.only:
        wanted = {x.strip() for x in a.only.split(',') if x.strip()}
        tasks = [t for t in tasks if t['id'] in wanted]
        if not tasks:
            sys.exit(f'в наборе нет задач: {sorted(wanted)}')

    fp = set_fingerprint(a.set)
    run = {'kind': 'main', 'started': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'set': a.set,
           'set_sha256': fp['sha256'], 'set_approved_sha256': fp['approved_sha256'],
           'set_tasks_sha256': fp['tasks_sha256'],
           'models': models, 'results': {}}
    for m in models:
        rows = []
        for t in tasks:
            r = ask(m, t['task'], t.get('system'))
            r['verdict'] = check(t, r['answer'])
            r['id'], r['категория'] = t['id'], t['категория']
            rows.append(r)
            u = r.get('usage') or {}
            print(f"{m:22} {t['id']:10} {r['verdict']:12} {r['latency']:6.1f}s "
                  f"токены {u.get('prompt_tokens','?')}/{u.get('completion_tokens','?')}"
                  + (f" ОШИБКА {r['error']}" if r['error'] else ''), flush=True)
        run['results'][m] = rows

    runs_dir = os.path.join(os.path.dirname(HERE), 'runs')
    os.makedirs(runs_dir, exist_ok=True)
    # Имя файла: время в секундах плюс отпечаток списка моделей. hash() не годится —
    # он рандомизирован между процессами (PYTHONHASHSEED) и даёт разные имена на тех же данных.
    tag = hashlib.sha256(','.join(models).encode()).hexdigest()[:6]
    stamp = time.strftime('%Y-%m-%d_%H%M%S') + '_' + tag
    out = a.out or os.path.join(runs_dir, f'{stamp}.json')
    json.dump(run, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    print('\n=== СВОДКА')
    for m, rows in run['results'].items():
        # механической считается любая строка без судьи и без блокировки гейтом:
        # вердикт может быть свободным текстом («нет: 4», «regex: не совпало»), и тогда
        # фильтр по строке терял бы провалы — считаем по факту наличия судьи.
        auto = [r for r in rows if r['verdict'] != 'нужен судья']
        ok = sum(1 for r in auto if r['verdict'] == 'ok')
        err = sum(1 for r in rows if r['error'])
        lat = sum(r['latency'] for r in rows) / len(rows)
        tin = sum((r['usage'] or {}).get('prompt_tokens', 0) for r in rows)
        tout = sum((r['usage'] or {}).get('completion_tokens', 0) for r in rows)
        print(f"{m:22} механика {ok}/{len(auto)} · судья {sum(1 for r in rows if r['verdict']=='нужен судья')} "
              f"· ошибок {err} · ср.латентность {lat:.1f}s · токены вход {tin} / выход {tout}")
    print('файл:', out)
    # Ненулевой код при ошибках вызова: иначе сбой сети или ключа выглядит как успешный прогон.
    if any(r.get('error') for rows in run['results'].values() for r in rows):
        sys.exit(1)


if __name__ == '__main__':
    main()
