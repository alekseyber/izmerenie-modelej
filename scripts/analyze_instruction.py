#!/usr/bin/env python3
"""Кривая потерь для класса «следование постановке».

Смысл класса — не «прошёл/не прошёл», а сколько обязательных фактов модель сохраняет
при их росте (3 → 5 → 8 → 12). Скрипт читает сохранённые прогоны, по каждой задаче
считает, какие факты потеряны, и печатает:

  * долю сохранённых фактов по каждой нагрузке;
  * точку, где начинаются потери (первый размер, на котором модель не удержала всё);
  * средний процент по всем задачам класса.

Вызовов моделей не делает. Использование: python3 analyze_instruction.py runs/*.json
"""
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from scoring import norm, term_present  # noqa: E402


def load_tasks():
    for d in (HERE, os.path.join(HERE, '..', 'sets')):
        p = os.path.join(d, 'set-instruction.json')
        if os.path.exists(p):
            return {t['id']: t for t in json.load(open(p, encoding='utf-8'))['задачи']}
    sys.exit('set-instruction.json не найден')


def facts_of(task):
    """Достаёт список обязательных фактов из композитной проверки."""
    for sub in task['check'].get('все', [task['check']]):
        if sub.get('тип') == 'факты':
            return sub.get('значения', [])
    return []


def main():
    from run_kind import load, kind_of
    # По умолчанию — корневой runs/, а не scripts/runs: в раскладке репозитория прогоны лежат
    # уровнем выше скриптов. Ошибку чтения не глотаем молча: иначе битый вызов выглядит
    # как «в файлах нет задач».
    root_runs = os.path.join(os.path.dirname(HERE), 'runs')
    files = sys.argv[1:] or sorted(glob.glob(os.path.join(root_runs, '*.json')))
    tasks = load_tasks()
    rows = {}
    skipped = 0
    for f in files:
        if 'rechecked' in f:
            continue
        if kind_of(f, json.load(open(f, encoding='utf-8'))) != 'main':
            skipped += 1
            continue
        run = load(f, want='main')[0]
        if not isinstance(run.get('results'), dict):
            # Не прогон: например, сводка code_score.py (runs/results-code.json).
            # Пакетный вызов runs/*.json подхватывает и её — раньше это роняло анализ.
            skipped += 1
            continue
        for model, items in run['results'].items():
            for r in items:
                t = tasks.get(r['id'])
                if not t or not r['id'].startswith('if-facts'):
                    continue
                need = facts_of(t)
                lost = [x for x in need if not term_present(x, r.get('answer') or '')]
                rows.setdefault(model, {})[r['id']] = (len(need) - len(lost), len(need), lost)

    if not rows:
        sys.exit('в файлах нет задач if-facts-*')

    sizes = [3, 5, 8, 12]
    print(f"{'модель':32} " + ' '.join(f'{n:>6}' for n in sizes) + '   средн.  первые потери')
    for model in sorted(rows):
        cells, tot_kept, tot_need, first_loss = [], 0, 0, '—'
        for n in sizes:
            key = f'if-facts-{n:02d}'
            if key not in rows[model]:
                cells.append('   —')
                continue
            kept, need, lost = rows[model][key]
            cells.append(f'{kept}/{need}')
            tot_kept += kept
            tot_need += need
            if lost and first_loss == '—':
                first_loss = f'{n} ({lost[0]})'
        pct = f'{100 * tot_kept / tot_need:.0f}%' if tot_need else '—'
        print(f'{model:32} ' + ' '.join(f'{c:>6}' for c in cells) + f'   {pct:>6}  {first_loss}')

    print('\nколонки — сохранено фактов из обязательных; «первые потери» — нагрузка, на которой факт пропал')


if __name__ == '__main__':
    main()
