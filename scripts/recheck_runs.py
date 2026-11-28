#!/usr/bin/env python3
"""Пересчёт вердиктов по сохранённым ответам: без новых вызовов моделей.

Нужен, когда чинится проверка (нормализация ё/е, эквивалентные формулировки):
цифры в отчёте должны отражать модели, а не строгость регулярки.

Использование: python3 recheck_runs.py runs/a.json runs/b.json ...
Пишет рядом <имя>.rechecked.json, задачи с отложенным tsc не трогает.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from scoring import check  # noqa: E402


def main():
    files = sys.argv[1:]
    if not files:
        sys.exit('перечисли файлы прогонов')
    sets = {}
    import glob as _glob
    dirs = [HERE, os.path.join(HERE, '..', 'sets'), os.path.join(HERE, '..'), os.getcwd()]
    paths = []
    for d in dirs:
        paths += _glob.glob(os.path.join(d, '*.json'))
    for path in paths:
        base = os.path.basename(path)
        if base.endswith('.approved.json') or base.startswith('compare-') or base.startswith('judge-'):
            continue
        try:
            data = json.load(open(path, encoding='utf-8'))
        except Exception:
            continue
        for t in (data.get('задачи') or []):
            sets[t['id']] = t
    if not sets:
        sys.exit('наборы задач не найдены — пересчёт невозможен (ищи рядом, в ../sets или в текущем каталоге)')
    for f in files:
        run = json.load(open(f, encoding='utf-8'))
        changed = 0
        for model, rows in run['results'].items():
            for r in rows:
                t = sets.get(r['id'])
                if not t:
                    continue
                kind = (t.get('check') or {}).get('тип')
                if kind in ('ts_check', 'judge'):
                    continue
                old = r.get('verdict')
                new = check(t, r.get('answer') or '')
                if old != new:
                    changed += 1
                    print(f"{model:34} {r['id']:18} {old} -> {new}")
                r['verdict'] = new
        # Пересчёты живут в отдельном каталоге rechecked/, а не рядом с исходными прогонами:
        # иначе в runs/ появляются дубли и анализаторы читают их как прогоны.
        out_dir = os.path.join(os.path.dirname(HERE), 'rechecked')
        os.makedirs(out_dir, exist_ok=True)
        out = os.path.join(out_dir, os.path.basename(f).replace('.json', '.rechecked.json'))
        json.dump(run, open(out, 'w'), ensure_ascii=False, indent=1)
        print(f"{os.path.basename(f)}: изменено вердиктов {changed} -> {os.path.basename(out)}\n")


if __name__ == '__main__':
    main()
