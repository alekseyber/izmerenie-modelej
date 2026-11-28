#!/usr/bin/env python3
"""Пересчёт вердиктов в файлах воспроизводимости по сохранённым ответам (без новых вызовов).

Нужен потому, что копия чекера в изолированной среде может отставать от локальной.
Пишет `<файл>.rechecked.json` рядом и печатает, сколько вердиктов изменилось.
"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _find(marker, *cands):
    """Каталог с файлом-маркером: рядом со скриптом или на уровень выше (выгрузка)."""
    for c in cands:
        if os.path.exists(os.path.join(c, marker)):
            return c
    return cands[0]


RUNS = next((c for c in (os.path.join(HERE, 'runs'), os.path.join(HERE, '..', 'runs'))
             if os.path.isdir(c) and any(f.endswith('.json') for f in os.listdir(c))),
            os.path.join(HERE, 'runs'))
SETS = _find('core-set.json', HERE, os.path.join(HERE, '..', 'sets'), os.path.join(HERE, '..'))
sys.path.insert(0, HERE)
from scoring import check  # noqa: E402

core = {t['id']: t for t in json.load(open(os.path.join(SETS, 'core-set.json'), encoding='utf-8'))['задачи']}
files = [f for f in sorted(glob.glob(os.path.join(RUNS, 'repro-*.json'))) if 'BLOCKED' not in f]
for f in files:
    if f.endswith('.rechecked.json'):
        continue
    d = json.load(open(f, encoding='utf-8'))
    changed = 0
    for model, rows in d['results'].items():
        for r in rows:
            t = core.get(r['id'])
            if not t or not r.get('answer'):
                continue
            v = check(t, r['answer'])
            if v != r['verdict']:
                r['verdict_original'] = r['verdict']
                r['verdict'] = v
                changed += 1
    out = f.replace('.json', '.rechecked.json')
    json.dump(d, open(out, 'w'), ensure_ascii=False, indent=1)
    print(f'{os.path.basename(f)}: изменено вердиктов {changed}')
