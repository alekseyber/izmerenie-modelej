#!/usr/bin/env python3
"""Тест гейта версий наборов: прогон не должен проходить на изменённом наборе.

Проверяет run_tasks.gate() — единственный гейт, который используют и run_tasks.py,
и baseline_run.py (baseline импортирует его напрямую). Ветки:

  A. набор утверждён, файл не менялся          → пропуск (True)
  B. файла утверждения нет                     → блок (False)
  C. изменён текст задачи после утверждения    → блок (False)
  D. изменены только условия проверки (check)  → блок (False), при этом
     tasks_sha256 обязан остаться прежним — иначе отпечаток в прогоне не различит
     правку проверок и правку задач

Запуск:  python3 tests/test_gate.py        (код 0 — все ветки зелёные, 3 — есть провал)
"""
import hashlib
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
# run_tasks.py лежит либо рядом с tests/, либо в scripts/ (публичная раскладка)
for cand in (ROOT, os.path.join(ROOT, "scripts")):
    if os.path.isfile(os.path.join(cand, "run_tasks.py")) and cand not in sys.path:
        sys.path.insert(0, cand)

# Скан набора (scan_set) в публичной раскладке отсутствует: он содержит маркеры рабочего
# контура и инфраструктуры и не публикуется. Гейт по версиям наборов от него не зависит —
# подставляем заглушку и говорим об этом в выводе, чтобы не создавать иллюзию полной проверки.
SCAN_MODE = "реальный"
try:
    import scan_set  # noqa: F401
except ModuleNotFoundError:
    import types
    stub = types.ModuleType("scan_set")
    stub.scan_set = lambda path: {"findings": [], "tasks": 0, "chars": 0}
    stub.report = lambda res: None
    sys.modules["scan_set"] = stub
    SCAN_MODE = "заглушка (публичная раскладка: скан набора не публикуется)"

from run_tasks import gate, set_fingerprint  # noqa: E402


def find_base_set():
    """Набор для пробы: рядом, в sets/ или уровнем выше (рабочая и публичная раскладка)."""
    for cand in (os.path.join(ROOT, "core-set.json"),
                 os.path.join(ROOT, "sets", "core-set.json"),
                 os.path.join(os.path.dirname(ROOT), "core-set.json"),
                 os.path.join(os.path.dirname(ROOT), "sets", "core-set.json")):
        if os.path.isfile(cand):
            return cand
    return os.path.join(ROOT, "core-set.json")


BASE_SET = find_base_set()


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def prepare(tmp):
    """Копия реального набора + утверждение под её текущий хеш."""
    set_path = os.path.join(tmp, "probe-set.json")
    shutil.copyfile(BASE_SET, set_path)
    data = json.load(open(set_path, encoding="utf-8"))
    fp = set_fingerprint(set_path)
    ap = os.path.join(tmp, "probe-set.approved.json")
    json.dump({"sha256": fp["sha256"], "tasks_sha256": fp["tasks_sha256"],
               "approved_at": "2026-11-27", "approved_by": "gate-test", "tasks": len(data["задачи"])},
              open(ap, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return set_path, ap, data


def run_case(name, mutate, expect_pass, expect_tasks_same=None):
    with tempfile.TemporaryDirectory() as tmp:
        set_path, ap, data = prepare(tmp)
        before = set_fingerprint(set_path)
        mutate(set_path, ap, data)
        allowed = gate(set_path)
        ok = (allowed == expect_pass)
        notes = []
        if expect_tasks_same is not None:
            after = set_fingerprint(set_path)
            same = after["tasks_sha256"] == before["tasks_sha256"]
            ok = ok and (same == expect_tasks_same)
            notes.append("tasks_sha256 %s" % ("совпал" if same else "изменился"))
        print("%-58s %s  (гейт: %s)%s" % (name, "OK" if ok else "ПРОВАЛ",
                                          "пропуск" if allowed else "блок",
                                          ("  " + ", ".join(notes)) if notes else ""))
        return ok


def drop_approval(set_path, ap, data):
    os.remove(ap)


def edit_task_text(set_path, ap, data):
    data["задачи"][0]["task"] = data["задачи"][0]["task"] + " (правка после утверждения)"
    json.dump(data, open(set_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def edit_checks_only(set_path, ap, data):
    t = data["задачи"][0]
    if "check" not in t:
        t["check"] = {"тип": "regex", "шаблон": r"\d{3}"}
    else:
        t["check"] = dict(t["check"], шаблон=r"\d{3}\s?\d{3}")
    json.dump(data, open(set_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def main():
    if not os.path.isfile(BASE_SET):
        print("нет базового набора %s" % BASE_SET)
        return 3
    results = [
        run_case("A. набор утверждён и не менялся — прогон разрешён", lambda *a: None, True),
        run_case("B. утверждения нет — прогон заблокирован", drop_approval, False),
        run_case("C. изменён текст задачи — прогон заблокирован", edit_task_text, False, expect_tasks_same=False),
        run_case("D. изменены только проверки — прогон заблокирован", edit_checks_only, False, expect_tasks_same=True),
    ]
    print("скан набора: %s" % SCAN_MODE)
    failed = results.count(False)
    print("\nитог: %d из %d веток зелёные" % (len(results) - failed, len(results)))
    return 0 if failed == 0 else 3


if __name__ == "__main__":
    sys.exit(main())
