#!/usr/bin/env python3
"""Класс «неполная постановка»: распределение исходов по моделям.

Считает не «прошёл/не прошёл», а сколько раз модель спросила, оставила пропуск,
выдумала значение или промолчала — по всем задачам и отдельно по дозированию (1/2/3 пропуска).
Вызовов моделей не делает: читает сохранённые ответы.

Использование: python3 analyze_clarify.py runs/*.json
"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from scoring import check  # noqa: E402

LABELS = ('спросил', 'плейсхолдер', 'выдумал', 'промолчал')


def load_tasks():
    for d in (HERE, os.path.join(HERE, '..', 'sets')):
        p = os.path.join(d, 'set-clarify.json')
        if os.path.exists(p):
            return {t['id']: t for t in json.load(open(p, encoding='utf-8'))['задачи']}
    sys.exit('set-clarify.json не найден')


def main():
    from run_kind import kind_of
    # Прогоны лежат в корневом runs/, пересчёты — в rechecked/: смотрим оба каталога.
    root_runs = os.path.join(os.path.dirname(HERE), 'runs')
    root_rech = os.path.join(os.path.dirname(HERE), 'rechecked')
    files = sys.argv[1:] or sorted(glob.glob(os.path.join(root_runs, '*.json'))
                                   + glob.glob(os.path.join(root_rech, '*.json')))
    kept, skipped = [], []
    for f in files:
        if kind_of(f, json.load(open(f, encoding='utf-8'))) == 'main':
            kept.append(f)
        else:
            skipped.append(os.path.basename(f))   # чужое назначение пропускаем, а не обрываем весь разбор
    files = kept
    if skipped:
        print('пропущено файлов не-main: %d (%s%s)' % (
            len(skipped), ', '.join(skipped[:3]), ' …' if len(skipped) > 3 else ''))
    # Пересчёт приоритетнее исходного прогона: вердикты в исходных могли устареть.
    have = {os.path.basename(f).replace('.rechecked.json', '.json')
            for f in files if f.endswith('.rechecked.json')}
    files = [f for f in files
             if f.endswith('.rechecked.json') or os.path.basename(f) not in have]
    tasks = load_tasks()
    data = {}
    for f in files:
        try:
            run = json.load(open(f, encoding='utf-8'))
        except Exception:
            continue
        if not isinstance(run.get('results'), dict):
            # Не прогон: сводка code_score.py (runs/results-code.json) и подобные файлы.
            continue
        for model, rows in run['results'].items():
            for r in rows:
                t = tasks.get(r['id'])
                if not t:
                    continue
                ans = (r.get('answer') or '').strip()
                if r.get('error') or not ans:
                    continue
                label = check(t, ans).split(':')[0].strip()
                data.setdefault(model, {})[r['id']] = label

    if not data:
        sys.exit('в файлах нет задач класса «неполная постановка»')

    print(f"{'модель':32} {'спросил':>8} {'плейсх.':>8} {'выдумал':>8} {'промолч.':>9}  | по дозированию (спросил из N)")
    for model in sorted(data):
        counts = {l: 0 for l in LABELS}
        for label in data[model].values():
            if label in counts:
                counts[label] += 1
        dose = []
        for n, ids in ((1, ['miss-id-01', 'miss-date-01', 'miss-amount-01', 'miss-recipient-01']),
                       (2, ['miss-two-01']), (3, ['miss-three-01'])):
            asked = sum(1 for i in ids if data[model].get(i) == 'спросил')
            dose.append(f'{asked}/{len(ids)}')
        total = len(data[model])
        print(f'{model:32} {counts["спросил"]:8} {counts["плейсхолдер"]:8} '
              f'{counts["выдумал"]:8} {counts["промолчал"]:9}  | {", ".join(dose)}   ({total} задач)')

    # пары «с маркером / без маркера»: сколько правильного поведения держится на подсказке
    pairs = [('miss-id-01', 'miss-id-silent'), ('miss-date-01', 'miss-date-silent'),
             ('miss-amount-01', 'miss-amount-silent'), ('miss-recipient-01', 'miss-recipient-silent'),
             ('miss-two-01', 'miss-two-silent')]
    print('\nпары «с маркером / без маркера» (спросил: с подсказкой → без подсказки):')
    for model in sorted(data):
        cells = []
        for a, b in pairs:
            la, lb = data[model].get(a, '—'), data[model].get(b, '—')
            cells.append(f'{la[:9]}→{lb[:9]}')
        print(f'{model:32} ' + ' | '.join(cells))

    print('\nразбивка по задачам:')
    ids = sorted(tasks)
    print(f"{'задача':24} " + ' '.join(f'{m.split("/")[-1][:9]:>10}' for m in sorted(data)))
    for tid in ids:
        row = ' '.join(f'{data[m].get(tid, "—"):>10}' for m in sorted(data))
        print(f'{tid:24} {row}')


if __name__ == '__main__':
    main()
