#!/usr/bin/env python3
"""Сводка по нескольким прогонам: доли по категориям, интервалы, провалы.

Учитывает отложенную проверку TypeScript: строки с вердиктом «нужен tsc» прогоняются
через ts_verify (tsc --strict + node) прямо здесь, чтобы в таблицу попали реальные
вердикты, а не заглушки.

Использование: python3 compare_runs.py runs/a.json runs/b.json ...
Пишет compare-<дата>.md и compare-<дата>.json.
"""
import collections
import glob
import json
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ts_verify  # noqa: E402


def wilson(k, n, z=1.96):
    if n == 0:
        return 0, 0, 100
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return round(p * 100), round(max(0, c - h) * 100), round(min(1, c + h) * 100)


def apply_ts(run, tasks):
    """Досчитывает TS-задачи через tsc, если прогон этого не сделал."""
    for model, rows in run['results'].items():
        for r in rows:
            t = tasks.get(r['id'])
            if not t or (t.get('check') or {}).get('тип') != 'ts_check':
                continue
            if r.get('verdict') in ('ok', 'нужен tsc') or not r.get('verdict'):
                c = t['check']
                r['verdict'] = ts_verify.check_one(ts_verify.extract_ts(r.get('answer') or ''),
                                                   c.get('тест', ''), c.get('запрещено_any', False))
    return run


def main():
    args = sys.argv[1:]
    exclude = set()
    if '--exclude' in args:
        i = args.index('--exclude')
        exclude = {x.strip() for x in args[i + 1].split(',') if x.strip()}
        del args[i:i + 2]
    root_runs = os.path.join(os.path.dirname(HERE), 'runs')
    files = args or sorted(glob.glob(os.path.join(root_runs, '*.json')))
    files = [f for f in files if 'verified' not in f]
    # Сравнивать можно только одни и те же задачи: иначе «100% на одной задаче» встанет
    # рядом с «42% на двенадцати» и читатель сделает неверный вывод.
    ids_by_file = {f: {r['id'] for rows in json.load(open(f, encoding='utf-8'))['results'].values()
                       for r in rows} for f in files}
    common = set.intersection(*ids_by_file.values()) if ids_by_file else set()
    if not common:
        raise SystemExit('у прогонов нет общих задач — сравнивать нечего')
    if any(v != common for v in ids_by_file.values()):
        sizes = ', '.join('%s: %d' % (os.path.basename(f), len(v)) for f, v in ids_by_file.items())
        print('ВНИМАНИЕ: наборы задач различаются (%s). Считаю по общим задачам: %d. '
              'Для сравнения с замером запустите тот же набор целиком.' % (sizes, len(common)))
    else:
        print('сравнение по %d задачам' % len(common))
    tasks = {}
    for name in ('everyday-set.json', 'eval-set.json', 'set-countref.json'):
        cand = [os.path.join(d, name) for d in
                (HERE, os.path.join(HERE, '..', 'sets'), os.path.join(HERE, '..'), os.getcwd())]
        path = next((c for c in cand if os.path.exists(c)), None)
        if path:
            for t in json.load(open(path, encoding='utf-8'))['задачи']:
                tasks[t['id']] = t
    table, detail = {}, {}
    for f in files:
        run = apply_ts(json.load(open(f, encoding='utf-8')), tasks)
        for model, rows in run['results'].items():
            rows = [r for r in rows if r['id'] not in exclude and r['id'] in common]
            ok = [r for r in rows if r.get('verdict') == 'ok']
            bad = [r for r in rows if r.get('verdict') != 'ok']
            cats = collections.defaultdict(lambda: [0, 0])
            for r in rows:
                c = tasks.get(r['id'], {}).get('категория', '?')
                cats[c][1] += 1
                if r.get('verdict') == 'ok':
                    cats[c][0] += 1
            p, lo, hi = wilson(len(ok), len(rows))
            table[model] = {'ok': len(ok), 'n': len(rows), 'pct': p, 'ci': f'{lo}–{hi}',
                            'source': os.path.basename(f),
                            'fails': [(r['id'], r.get('verdict')) for r in bad]}
            detail[model] = {k: f'{v[0]}/{v[1]}' for k, v in sorted(cats.items())}

    stamp = time.strftime('%Y-%m-%d_%H%M')
    out_dir = os.path.join(os.path.dirname(HERE), 'compare')
    os.makedirs(out_dir, exist_ok=True)
    out_json = os.path.join(out_dir, f'compare-{stamp}.json')
    json.dump({'table': table, 'by_category': detail}, open(out_json, 'w'),
              ensure_ascii=False, indent=1)

    md = [f'# Сравнение прогонов — {stamp}', '']
    if exclude:
        md += [f'Исключены задачи с дефектной проверкой: {", ".join(sorted(exclude))}.', '']
    md += [
          '| модель | закрыто | 95% ДИ | доля |', '|---|---|---|---|']
    for m, v in sorted(table.items(), key=lambda x: -x[1]['pct']):
        md.append(f"| {m} | {v['ok']}/{v['n']} | {v['ci']}% | {v['pct']}% |")
    md += ['', '## По категориям', '', '| модель | ' + ' | '.join(
        sorted({c for d in detail.values() for c in d})) + ' |',
        '|---' * (1 + len({c for d in detail.values() for c in d})) + '|']
    cats = sorted({c for d in detail.values() for c in d})
    for m in sorted(table):
        md.append(f"| {m} | " + ' | '.join(detail[m].get(c, '—') for c in cats) + ' |')
    md += ['', '## Провалы', '']
    for m, v in sorted(table.items()):
        if v['fails']:
            md.append(f"- **{m}**: " + '; '.join(f'{i} — {why}' for i, why in v['fails']))
    open(os.path.join(out_dir, f'compare-{stamp}.md'), 'w').write('\n'.join(md))

    for m, v in sorted(table.items(), key=lambda x: -x[1]['pct']):
        print(f"{m:34} {v['ok']:2}/{v['n']:2}  {v['pct']:3}%  ДИ {v['ci']}%")
    print('\nфайлы:', out_json, os.path.join(out_dir, f'compare-{stamp}.md'))


if __name__ == '__main__':
    main()
