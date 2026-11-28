#!/usr/bin/env python3
"""Пересборка MANIFEST.md: состав файлов и первые 16 символов sha256.

Манифест нужен читателю, чтобы сверить выгрузку с репозиторием. Ручная правка
здесь опасна: любое изменение файла делает таблицу ложной, поэтому таблица
пересобирается целиком этим скриптом, а не правится построчно.

  python3 scripts/make_manifest.py          # переписать MANIFEST.md
  python3 scripts/make_manifest.py --check  # только сверить, код 1 при расхождении
"""
import argparse
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(ROOT, 'MANIFEST.md')


def tracked():
    """Отслеживаемые файлы: манифест описывает то, что лежит в выгрузке, а не рабочий мусор.

    `core.quotepath=false` — иначе git отдаёт не-ASCII имена (ИЗМЕРЕНИЕ.md) в кавычках
    с восьмеричными escape-последовательностями, и путь не открывается.
    """
    try:
        out = subprocess.run(['git', '-C', ROOT, '-c', 'core.quotepath=false', 'ls-files'],
                             capture_output=True, text=True, check=True)
        files = [p for p in out.stdout.splitlines() if p]
    except (FileNotFoundError, subprocess.CalledProcessError):
        # Раскладка без git (архив, скачивание zip): перечисляем файлы сами, иначе скрипт
        # падал бы на ровном месте. Скрытые каталоги и кэш питона не считаем.
        files = []
        for dirpath, dirnames, filenames in os.walk(ROOT):
            # Исключаем только .git и кэш питона: .github и .gitignore — часть выгрузки,
            # и без них манифест в раскладке без git оказывался неполным.
            dirnames[:] = [d for d in dirnames if d not in ('.git', '__pycache__', '.pytest_cache')]
            for f in filenames:
                rel = os.path.relpath(os.path.join(dirpath, f), ROOT).replace(os.sep, '/')
                files.append(rel)
        print('git недоступен: состав взят обходом каталога', file=sys.stderr)
    return [p for p in files if p and p != 'MANIFEST.md']


def sha16(path):
    return hashlib.sha256(open(path, 'rb').read()).hexdigest()[:16]


def build():
    files = tracked()
    files.sort(key=lambda p: (p.count('/'), p))
    lines = ['# Материалы замера: состав и хеши', '',
             'файлов: %d' % len(files), '',
             'Всего файлов в папке — на один больше числа строк ниже: сам манифест себя не хеширует.',
             '', 'Хеши посчитаны по файлам этой выгрузки.', '', '## Файлы', '',
             '| файл | sha256 |', '|---|---|']
    for p in files:
        lines.append('| `%s` | `%s` |' % (p, sha16(os.path.join(ROOT, p))))
    return '\n'.join(lines) + '\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true', help='не писать, только сверить')
    a = ap.parse_args()
    new = build()
    old = open(MANIFEST, encoding='utf-8').read() if os.path.exists(MANIFEST) else ''
    if a.check:
        if new == old:
            print('манифест совпадает с файлами')
            return 0
        cur = {l.split('`')[1]: l for l in old.splitlines() if l.startswith('| `')}
        exp = {l.split('`')[1]: l for l in new.splitlines() if l.startswith('| `')}
        for k in sorted(set(exp) - set(cur)):
            print('нет в манифесте:', k)
        for k in sorted(set(cur) - set(exp)):
            print('лишний в манифесте:', k)
        for k in sorted(set(cur) & set(exp)):
            if cur[k] != exp[k]:
                print('изменился:', k)
        return 1
    open(MANIFEST, 'w', encoding='utf-8').write(new)
    print('манифест пересобран: файлов %d' % (new.count('| `')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
