#!/usr/bin/env python3
"""Подсчёт класса «код»: исполняем каждый ответ против проверки его задачи.

Правило зачёта:
  ok — проверка вернула ok;
  пустой ответ (answer пустой при finish=length) — провал, а не пропуск: модель
  не выдала исполняемого решения и уперлась в общий для всех лимит токенов;
  всё остальное — провал с причиной.
Отказ среды проверки (например, нет pytest) — другое: такие задачи выбывают
из знаменателя набора и в этом скрипте не участвуют.

Ничего не додумывает: вердикт даёт code_verify, скрипт только считает.
"""
from __future__ import annotations

import glob
import json
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import code_verify  # noqa: E402


def load_tasks() -> dict:
    data = json.load(open(os.path.join(ROOT, "sets", "set-code.json"), encoding="utf-8"))
    return {t["id"]: t for t in data["задачи"]}


def is_empty(row: dict) -> bool:
    return not (row.get("answer") or "").strip()


def collect_runs() -> dict:
    """Все файлы прогонов класса «код»: results[model][task_id] = row."""
    out: dict[str, dict] = {}
    for pattern in (os.path.join(ROOT, "runs", "code-*.json"),):
        for path in sorted(glob.glob(pattern)):
            data = json.load(open(path, encoding="utf-8"))
            for model, rows in (data.get("results") or {}).items():
                by_id = out.setdefault(model, {})
                for row in rows:
                    tid = row.get("id")
                    if tid:
                        # файлы идут по возрастанию даты: более поздний перезамер перекрывает
                        by_id[tid] = dict(row, _src=os.path.basename(path))
    return out


def main() -> None:
    tasks = load_tasks()
    runs = collect_runs()
    if not runs:
        print("нет прогонов")
        return
    verdicts: dict[str, dict] = {}
    summary: dict[str, dict] = {}
    for model, rows in runs.items():
        per_task = {}
        fails: list[tuple[str, str]] = []
        empty: list[str] = []
        for tid, task in tasks.items():
            row = rows.get(tid)
            if row is None:
                per_task[tid] = "нет прогона"
                continue
            if is_empty(row):
                per_task[tid] = "пустой ответ"
                empty.append(tid)
                continue
            v = code_verify.verdict(row["answer"], task["check"])
            per_task[tid] = v
            if v != "ok":
                fails.append((tid, v))
        # строгий зачёт: пустой ответ — провал, знаменатель полный (как в статье)
        denom = len(tasks)
        ok = sum(1 for v in per_task.values() if v == "ok")
        soft = len(tasks) - len(empty)
        summary[model] = {
            "ok": ok, "всего": denom, "доля": round(100.0 * ok / denom, 1) if denom else None,
            "доля_без_пустых": round(100.0 * ok / soft, 1) if soft else None,
            "пустых": len(empty), "провалов": len(fails),
            "по_категориям": {},
        }
        for cat in sorted({t["категория"] for t in tasks.values()}):
            ids = [tid for tid, t in tasks.items() if t["категория"] == cat]
            good = sum(1 for tid in ids if per_task.get(tid) == "ok")
            summary[model]["по_категориям"][cat] = f"{good}/{len(ids)}"
        verdicts[model] = {"по_задачам": per_task, "провалы": fails, "пустые": empty}

    out = {"набор": "set-code.json", "задач": len(tasks),
           "сводка": summary, "вердикты": verdicts}
    runs_dir = os.path.join(ROOT, "runs")
    os.makedirs(runs_dir, exist_ok=True)
    path = os.path.join(runs_dir, "results-code.json")
    json.dump(out, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print(f"{'модель':32s} {'ok':>3s}/{'всего':<3s} {'доля':>6s} {'без пустых':>11s}  пустых")
    for model, s in sorted(summary.items(), key=lambda kv: -(kv[1]["доля"] or 0)):
        print(f"{model:32s} {s['ok']:3d}/{s['всего']:<3d} {str(s['доля']):>6s} "
              f"{str(s['доля_без_пустых']):>10s}% {s['пустых']:6d}")
    print("\nпо категориям:")
    cats = sorted({c for s in summary.values() for c in s["по_категориям"]})
    print(f"{'модель':32s} " + " ".join(f"{c.split(': ')[-1][:9]:>9s}" for c in cats))
    for model, s in summary.items():
        print(f"{model:32s} " + " ".join(f"{s['по_категориям'][c]:>9s}" for c in cats))
    print("\nсохранено:", path)


if __name__ == "__main__":
    main()
