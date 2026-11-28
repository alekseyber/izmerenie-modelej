#!/usr/bin/env python3
"""Проверка ответов на TypeScript: tsc --strict плюс исполнение теста в node.

Нужны node и npx; typescript ставится через `npx --yes -p typescript@5`, то есть первому
запуску нужна сеть (дальше npx берёт пакет из кэша). Ответы приезжают из прогона как текст,
здесь получают вердикт и записываются в новый файл runs/<имя>.verified.json.

Использование: python3 ts_verify.py runs/2026-11-15_180223_264.json
"""
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TSC = ['npx', '--yes', '-p', 'typescript@5', 'tsc']


def extract_ts(answer):
    m = re.search(r'```(?:ts|typescript)?\s*\n(.*?)```', answer, re.S)
    return (m.group(1) if m else answer).strip()


def check_one(code, test, ban_any=False, timeout=120):
    if not code.strip():
        return 'пустой код'
    if ban_any and re.search(r'\bany\b', code):
        return 'использован any'
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, 'answer.ts')
        open(src, 'w', encoding='utf-8').write(code + '\n\n' + (test or '') + '\n')

        r = subprocess.run(TSC + ['--strict', '--noEmit', '--target', 'es2022',
                                  '--module', 'commonjs', src],
                           capture_output=True, text=True, timeout=timeout)
        if r.returncode != 0:
            lines = [l for l in (r.stdout + r.stderr).splitlines() if 'error TS' in l]
            return 'ошибка типов: ' + (lines[0][:110] if lines else 'tsc упал')

        out_dir = os.path.join(d, 'out')
        r = subprocess.run(TSC + ['--target', 'es2022', '--module', 'commonjs',
                                  '--outDir', out_dir, src],
                           capture_output=True, text=True, timeout=timeout)
        if r.returncode != 0:
            return 'не компилируется: ' + (r.stdout + r.stderr).strip().splitlines()[-1][:110]
        js = os.path.join(out_dir, 'answer.js')
        r = subprocess.run(['node', js], capture_output=True, text=True, timeout=30)
        if r.returncode != 0:
            tail = (r.stderr or '').strip().splitlines()
            return 'тест не прошёл: ' + (tail[-1][:110] if tail else 'ошибка')
        return 'ok'


def main():
    if len(sys.argv) < 2:
        sys.exit('укажи файл прогона: python3 ts_verify.py runs/<файл>.json')
    path = sys.argv[1]
    run = json.load(open(path, encoding='utf-8'))
    tasks = {t['id']: t for t in json.load(open(os.path.join(HERE, 'everyday-set.json')))['задачи']}
    changed = 0
    for model, rows in run['results'].items():
        for r in rows:
            t = tasks.get(r['id'])
            if not t or (t.get('check') or {}).get('тип') != 'ts_check':
                continue
            c = t['check']
            v = check_one(extract_ts(r['answer']), c.get('тест', ''),
                          c.get('запрещено_any', False))
            r['verdict'] = v
            changed += 1
            print(f"{model:22} {r['id']:12} {v}")
    out = path.replace('.json', '.verified.json')
    json.dump(run, open(out, 'w'), ensure_ascii=False, indent=1)
    print(f'\nобновлено записей: {changed}\nфайл: {out}')


if __name__ == '__main__':
    main()
