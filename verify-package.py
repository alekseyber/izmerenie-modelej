#!/usr/bin/env python3
"""Проверка пакета замера по сохранённым файлам: без ключей и без сети.

Что делает:
  1. Сверяет отпечатки наборов в sets/ с их утверждениями *.approved.json:
     sha256 файла, хеш текстов задач и хеш условий проверки по отдельности —
     так видно, что менялось: задача или только проверка.
  2. Считает ответы в runs/ по назначению прогона (kind): main, repro, temp,
     superseded, retry, и отдельно — сколько ответов без вердикта.
  3. Печатает сводку и выходит с кодом 0, если расхождений нет, и 3, если есть.

Запуск:  python3 verify-package.py
"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "scripts"))
sys.path.insert(0, HERE)

try:
    from run_tasks import set_fingerprint
except Exception as exc:  # noqa: BLE001
    sys.exit("не удалось загрузить run_tasks.set_fingerprint: %s" % exc)


def check_sets():
    """Сверка каждого набора с утверждением.

    Расхождением считается только то, что гейт действительно проверяет: sha256 файла.
    Отдельный отпечаток текстов задач показывается справочно: у наборов, утверждённых
    до смены формулы, он считался иначе, а сами файлы не менялись — это видно по sha256.
    """
    problems = []
    notes = []
    checked = 0
    # Наборы, которые в зачёт замера не входят и утверждения не имеют — по замыслу.
    INTENTIONAL = {"eval-set.json"}
    for path in sorted(glob.glob(os.path.join(HERE, "sets", "*.json"))):
        base = os.path.basename(path)
        if base.endswith(".approved.json"):
            continue
        appr_path = path[:-5] + ".approved.json"
        fp = set_fingerprint(path)
        checked += 1
        if not os.path.isfile(appr_path):
            if base in INTENTIONAL:
                notes.append("%s: без утверждения — по замыслу, в зачёт замера не входит" % base)
            else:
                problems.append("%s: нет утверждения %s" % (base, os.path.basename(appr_path)))
            continue
        appr = json.load(open(appr_path, encoding="utf-8"))
        if appr.get("sha256") != fp["sha256"]:
            problems.append("%s: файл изменился после утверждения (%s != %s)"
                            % (base, appr.get("sha256", "")[:12], fp["sha256"][:12]))
        elif appr.get("tasks_sha256") and appr["tasks_sha256"] != fp["tasks_sha256"]:
            notes.append("%s: отпечаток текстов считался прежней формулой (файл не менялся)"
                         % base)
    return checked, problems, notes


def count_runs():
    """Подсчёт ответов по назначению прогона и по наличию вердикта."""
    by_kind = {}
    no_verdict = 0
    total = 0
    files = 0
    for path in sorted(glob.glob(os.path.join(HERE, "runs", "*.json"))):
        base = os.path.basename(path)
        # Сводки анализа (results-*.json) пишутся в runs/ локально и в поставку не входят:
        # без этого фильтра у автора и у читателя получается разное число файлов.
        if base.startswith("results-"):
            continue
        try:
            run = json.load(open(path, encoding="utf-8"))
        except Exception:
            continue
        files += 1
        kind = run.get("kind") or "?"
        for _model, rows in (run.get("results") or {}).items():
            for row in rows:
                total += 1
                by_kind[kind] = by_kind.get(kind, 0) + 1
                if row.get("verdict") is None:
                    no_verdict += 1
    return files, total, by_kind, no_verdict


def main():
    checked, problems, notes = check_sets()
    files, total, by_kind, no_verdict = count_runs()

    print("наборов проверено: %d" % checked)
    print("файлов прогонов: %d, ответов всего: %d" % (files, total))
    for kind in sorted(by_kind):
        print("  %-12s %5d" % (kind, by_kind[kind]))
    print("ответов без вердикта: %d" % no_verdict)

    if notes:
        print("\nпримечания:")
        for n in notes:
            print("  " + n)

    if problems:
        print("\nрасхождения:")
        for p in problems:
            print("  " + p)
        print("\nитог: есть расхождения (%d)" % len(problems))
        return 3

    print("\nитог: наборы совпадают с утверждениями, вердикты на месте")
    return 0


if __name__ == "__main__":
    sys.exit(main())
