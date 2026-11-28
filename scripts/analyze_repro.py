#!/usr/bin/env python3
"""Воспроизводимость: три оси, раздельные метрики, никакой общей «доли хрупких».

det  — повтор при T=0: доля задач с идентичным текстом ответа и с идентичным вердиктом;
disp — сэмплы при T=0.7: доля задач с плавающим вердиктом, pass@1 против pass@k, средняя доля;
cache— обратный порядок: совпадение вердиктов с прямым порядком (проба кэша платформы).

Доверительные интервалы — bootstrap по задачам (единица выборки — задача, не вызов).
"""
import glob
import json
import os
import random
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
# Пересчёты лежат отдельным каталогом рядом с runs/: без него анализатор сравнивал бы
# сохранённые вердикты с устаревшими исходниками и показывал ложные расхождения.
# Пересчёты всегда лежат в корне репозитория рядом с runs/, а не внутри scripts/.
ROOT = os.path.dirname(HERE) if os.path.basename(HERE) == 'scripts' else HERE
RECHECKED = os.path.join(ROOT, 'rechecked')
SETS = _find('core-set.json', HERE, os.path.join(HERE, '..', 'sets'), os.path.join(HERE, '..'))
sys.path.insert(0, HERE)
from scoring import check, norm  # noqa: E402

random.seed(7)


TECH = {}


def load(axis):
    out = {}
    files = [f for f in sorted(glob.glob(os.path.join(RUNS, f'repro-{axis}-*.json'))
                               + glob.glob(os.path.join(RECHECKED, f'repro-{axis}-*.rechecked.json')))
             if 'BLOCKED' not in f]
    # Пересчёт приоритетнее исходника: сравниваем с тем, что считается сейчас.
    have = {os.path.basename(f).replace('.rechecked.json', '.json')
            for f in files if f.endswith('.rechecked.json')}
    for f in files:
        if not f.endswith('.rechecked.json') and os.path.basename(f) in have:
            continue
        d = json.load(open(f, encoding='utf-8'))
        for model, rows in d['results'].items():
            out.setdefault(model, {})
            for r in rows:
                if r.get('error'):
                    TECH.setdefault((axis, model), 0)
                    TECH[(axis, model)] += 1
                    continue
                out[model].setdefault(r['id'], []).append(r)
    return out


def boot(vals, n=2000):
    if not vals:
        return (0, 0)
    means = []
    for _ in range(n):
        s = [random.choice(vals) for _ in vals]
        means.append(sum(s) / len(s))
    means.sort()
    return means[int(0.025 * n)], means[int(0.975 * n)]


def fleiss(binary_rows):
    """Каппа Флейсса для бинарных оценок: строки — задачи, столбцы — повторы."""
    rows = [r for r in binary_rows if len(r) > 1]
    if not rows:
        return float('nan')
    n = len(rows[0])
    P, big_p = [], []
    for r in rows:
        c1 = sum(r)
        c0 = n - c1
        p = c1 / n
        P.append((c1 * c1 + c0 * c0 - n) / (n * (n - 1)) if n > 1 else 1.0)
        big_p.append(p)
    P_bar = sum(P) / len(P)
    p_bar = sum(big_p) / len(big_p)
    Pe = p_bar ** 2 + (1 - p_bar) ** 2
    return (P_bar - Pe) / (1 - Pe) if Pe < 1 else float('nan')


def main():
    det, disp, cache = load('determinism'), load('dispersion'), load('cache')
    print('== Ось 1: повтор при T=0 (шум платформы)')
    print(f"{'модель':34} {'идентичный текст':>16} {'одинаковый вердикт':>19} {'одинаковый исход':>17} {'каппа':>7}")
    for model in sorted(det):
        same_text = same_verdict = same_outcome = 0
        rows_bin = []
        n = 0
        for tid, rows in det[model].items():
            if len(rows) < 2:
                continue
            n += 1
            texts = {norm(r['answer']) for r in rows}
            vers = {r['verdict'] for r in rows}
            same_text += len(texts) == 1
            same_verdict += len(vers) == 1
            binr = [1 if r['verdict'] == 'ok' else 0 for r in rows]
            same_outcome += len(set(binr)) == 1
            rows_bin.append(binr)
        if n:
            print(f'{model:34} {same_text}/{n:<14} {same_verdict}/{n:<17} '
                  f'{same_outcome}/{n:<15} {fleiss(rows_bin):>7.2f}')

    if disp:
        print('\n== Ось 2: сэмплы при T=0.7 (разброс поведения)')
        print(f"{'модель':34} {'плавный вердикт':>16} {'pass@1':>7} {'pass@k':>7} {'средняя доля':>13} {'95% ДИ по задачам':>19}")
        for model in sorted(disp):
            per_task, float_task, p1, pk = [], 0, 0, 0
            rows_bin = []
            for tid, rows in disp[model].items():
                oks = [1 if r['verdict'] == 'ok' else 0 for r in rows]
                if not oks:
                    continue
                per_task.append(sum(oks) / len(oks))
                float_task += len(set(oks)) > 1
                p1 += oks[0]
                pk += 1 if sum(oks) else 0
                rows_bin.append(oks)
            n = len(per_task)
            if not n:
                continue
            lo, hi = boot(per_task)
            print(f'{model:34} {float_task}/{n:<14} {p1}/{n:<5} {pk}/{n:<5} '
                  f'{sum(per_task)/n:>12.2f} {lo:.2f}…{hi:.2f}  (каппа {fleiss(rows_bin):.2f})')

    if cache:
        print('\n== Ось 4: обратный порядок (проба кэша платформы)')
        for model in sorted(cache):
            ref = det.get(model, {})
            same = total = 0
            for tid, rows in cache[model].items():
                if tid in ref:
                    total += 1
                    same += rows[0]['verdict'] == ref[tid][0]['verdict']
            if total:
                print(f'{model:34} совпало вердиктов {same}/{total}')


def check_checker():
    """Проверка самого чекера: один и тот же ответ обязан давать один и тот же вердикт.

    Пересчитываем вердикт по сохранённому ответу дважды и сверяем с записанным в прогоне.
    Расхождение — дефект инструмента, а не модели.
    """
    core = {t['id']: t for t in json.load(open(os.path.join(SETS, 'core-set.json'), encoding='utf-8'))['задачи']}
    total = bad = 0
    files = [f for f in sorted(glob.glob(os.path.join(RUNS, 'repro-*.json'))
                               + glob.glob(os.path.join(RECHECKED, 'repro-*.rechecked.json')))
             if 'BLOCKED' not in f]
    # Пересчёт приоритетнее исходника: иначе проверка чекера сравнивает свежий вердикт
    # со старым и выдаёт расхождения там, где их нет.
    have = {os.path.basename(f).replace('.rechecked.json', '.json')
            for f in files if f.endswith('.rechecked.json')}
    for f in files:
        if not f.endswith('.rechecked.json') and os.path.basename(f) in have:
            continue
        d = json.load(open(f, encoding='utf-8'))
        for model, rows in d['results'].items():
            for r in rows:
                t = core.get(r['id'])
                if not t or not r.get('answer'):
                    continue
                total += 1
                v1, v2 = check(t, r['answer']), check(t, r['answer'])
                if v1 != v2 or v1 != r['verdict']:
                    bad += 1
                    if bad <= 3:
                        print(f'  расхождение: {model} {r["id"]} сохранено={r["verdict"]!r} пересчёт={v1!r}/{v2!r}')
    print(f'проверка чекера: сверено ответов {total}, расхождений {bad}')


def report_tech():
    if not TECH:
        return
    print('\n== Технические отказы (исключены из долей, не являются провалами модели)')
    for (axis, model), n in sorted(TECH.items()):
        print(f'  {axis:12} {model:34} отказов {n}')


if __name__ == '__main__':
    main()
    report_tech()
    check_checker()
