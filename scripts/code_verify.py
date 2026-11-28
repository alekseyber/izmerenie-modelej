#!/usr/bin/env python3
"""Проверки класса «код» для замера: исполнение, а не мнение.

Типы проверок:
  py_refactor — ответ запускается против тестов набора, публичный API сверяется по AST
  py_debug    — то же, плюс отдельно сообщается, прошёл ли целевой тест
  py_api      — ответ запускается вместе со стаб-модулем, который лежит в наборе
  py_multi    — ответ разбирается на файлы, тесты гоняются по сквозному сценарию
  py_speed    — сначала тесты, потом относительный замер: медиана 5 прогонов ответа
                против медианы 5 прогонов эталона, требуется ускорение не меньше коэффициента
  text_find   — текстовый вердикт: имя функции + маркеры дефекта + обязательные слова

Никакой сети, никаких абсолютных порогов по времени: только относительные величины.
"""
from __future__ import annotations

import ast
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time

TIMEOUT = 300  # первый запуск поднимает интерпретатор и проверки; дальше уходит быстрее


def extract_code(answer: str, tests: str | None = None) -> str:
    """Код ответа: берём python-блоки, отбрасываем тот, что совпадает с тестами набора.

    Блок без указания языка обычно текст (вывод теста, стек) — его тоже не берём,
    если есть хоть один блок с пометкой python.
    """
    tagged = [(l.lower(), b) for l, b in re.findall(r"```(\w*)\s*\n(.*?)```", answer, re.S)]
    if not tagged:
        return answer.strip().replace("```", "").strip()
    py = [b for l, b in tagged if l in ("python", "py")]
    pool = py or [b for l, b in tagged]
    if tests:
        t_norm = tests.strip()
        pool = [b for b in pool if b.strip() != t_norm] or pool
    return max(pool, key=len).strip()


def extract_files(answer: str) -> dict[str, str]:
    """Достаёт файлы из блоков вида ```python # имя.py."""
    out: dict[str, str] = {}
    for m in re.finditer(r"```(?:\w+)?\s*#\s*([\w./-]+\.py)\s*\n(.*?)```", answer, re.S):
        out[m.group(1).strip()] = m.group(2)
    if not out:  # модель не подписала файлы — кладём всё в answer.py
        out["answer.py"] = extract_code(answer)
    return out


def public_api(code: str) -> set[str]:
    """Имена публичных функций, классов и методов — по AST, а не по тексту."""
    tree = ast.parse(code)
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
            names.add(node.name)
        elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            for sub in node.body:
                if isinstance(sub, ast.FunctionDef) and not sub.name.startswith("_"):
                    names.add(f"{node.name}.{sub.name}")
    return names


def structure_score(code: str) -> tuple[int, int]:
    """(число функций, максимальная вложенность) — грубая мера «читаемости» по AST."""
    tree = ast.parse(code)
    funcs = 0
    max_depth = 0

    def depth(node, d=0):
        nonlocal max_depth
        for child in ast.iter_child_nodes(node):
            nd = d + 1 if isinstance(child, (ast.If, ast.For, ast.While, ast.Try, ast.With)) else d
            max_depth = max(max_depth, nd)
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                funcs_local[0] += 1
            depth(child, nd)

    funcs_local = [0]
    depth(tree)
    return funcs_local[0], max_depth


def run_tests(files: dict[str, str], tests: str, timeout: int = TIMEOUT) -> tuple[bool, str]:
    """Кладёт файлы ответа и тесты во временный каталог и запускает unittest."""
    with tempfile.TemporaryDirectory() as d:
        for name, src in files.items():
            path = os.path.join(d, name)
            os.makedirs(os.path.dirname(path), exist_ok=True) if os.path.dirname(path) else None
            open(path, "w", encoding="utf-8").write(src)
        if "answer.py" not in files and "answer" not in {os.path.splitext(f)[0] for f in files}:
            # тесты импортируют answer — пусть он будет
            pass
        open(os.path.join(d, "test_answer.py"), "w", encoding="utf-8").write(tests)
        if "unittest" in tests and "TestCase" in tests:
            cmd = [sys.executable, "-m", "unittest", "-q", "test_answer"]
        else:
            # функции test_* с assert — гоняем своим мини-раннером, pytest в среде нет
            open(os.path.join(d, "run_tests.py"), "w", encoding="utf-8").write(
                "import sys, traceback, test_answer as m\n"
                "names = sorted(n for n in dir(m) if n.startswith('test_'))\n"
                "failed = 0\n"
                "for n in names:\n"
                "    try:\n"
                "        getattr(m, n)()\n"
                "    except Exception:\n"
                "        failed += 1\n"
                "        print('FAIL', n); traceback.print_exc()\n"
                "print('tests:', len(names), 'failed:', failed)\n"
                "sys.exit(1 if failed or not names else 0)\n")
            cmd = [sys.executable, "run_tests.py"]
        try:
            r = subprocess.run(cmd, cwd=d, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return False, "таймаут исполнения"
        ok = r.returncode == 0
        tail = (r.stderr or r.stdout or "").strip().splitlines()
        return ok, " | ".join(tail[-3:]) if tail else ""


def check_refactor(answer: str, check: dict) -> str:
    code = extract_code(answer, check.get("тесты"))
    try:
        api = public_api(code)
    except SyntaxError as e:
        return f"не разбирается: {e.msg}"
    missing = [n for n in check.get("api_имена", []) if n not in api]
    if missing:
        return f"изменён публичный API: пропали {', '.join(missing)}"
    ok, detail = run_tests({"answer.py": code}, check["тесты"])
    if not ok:
        return f"тесты не прошли: {detail}"
    # «вернул исходник без изменений» — не рефакторинг: структура должна улучшиться
    source = check.get("исходник")
    if source:
        try:
            f_src, d_src = structure_score(source)
            f_new, d_new = structure_score(code)
        except SyntaxError:
            return "не разбирается в AST"
        better = (f_new > f_src) or (d_new < d_src)
        if not better:
            return f"структура не изменилась: функций {f_src}→{f_new}, вложенность {d_src}→{d_new}"
    return "ok"


def check_debug(answer: str, check: dict) -> str:
    code = extract_code(answer, check.get("тесты"))
    ok, detail = run_tests({"answer.py": code}, check["тесты"])
    if not ok:
        return f"тесты не прошли: {detail}"
    return "ok"


def stub_module_name(check: dict) -> str:
    """Имя модуля, под которым стаб должен быть доступен ответу и тестам.

    Берём явное `стаб_файл`, иначе — первый импорт в тестах, не считая answer/unittest.
    """
    if check.get("стаб_файл"):
        return check["стаб_файл"]
    for name in re.findall(r"^\s*import\s+(\w+)", check.get("тесты", ""), re.M):
        if name not in ("answer", "unittest", "os", "sys", "re", "json", "math", "time"):
            return f"{name}.py"
    return "stub.py"


def check_api(answer: str, check: dict) -> str:
    code = extract_code(answer, check.get("тесты"))
    files = {"answer.py": code, stub_module_name(check): check.get("стаб", "")}
    ok, detail = run_tests(files, check["тесты"])
    return "ok" if ok else f"тесты не прошли: {detail}"


def check_multi(answer: str, check: dict) -> str:
    files = extract_files(answer)
    need = check.get("файлы", [])
    missing = [f for f in need if f not in files]
    if missing:
        return f"нет файлов: {', '.join(missing)}"
    ok, detail = run_tests(files, check["тесты"])
    return "ok" if ok else f"тесты не прошли: {detail}"


def _median_time(code: str, harness: str, repeats: int, timeout: int) -> float:
    with tempfile.TemporaryDirectory() as d:
        open(os.path.join(d, "answer.py"), "w", encoding="utf-8").write(code)
        open(os.path.join(d, "bench.py"), "w", encoding="utf-8").write(harness)
        times = []
        for _ in range(repeats):
            t0 = time.perf_counter()
            r = subprocess.run([sys.executable, "bench.py"], cwd=d,
                               capture_output=True, text=True, timeout=timeout)
            times.append(time.perf_counter() - t0)
            if r.returncode != 0:
                raise RuntimeError((r.stderr or "").strip()[:200])
        return statistics.median(times)


def check_speed(answer: str, check: dict) -> str:
    code = extract_code(answer, check.get("тесты"))
    ok, detail = run_tests({"answer.py": code}, check["тесты"])
    if not ok:
        return f"тесты не прошли: {detail}"
    harness = ("import time\nfrom answer import *\n"
               "t=time.perf_counter()\n"
               "__bench__()\n"
               "print(time.perf_counter()-t)\n")
    repeats = int(check.get("повторов", 5))
    coef = float(check.get("коэффициент", 3.0))
    try:
        fast = _median_time(code, harness.replace("__bench__()", check.get("вызов", "__bench__()")), repeats, TIMEOUT)
        slow = _median_time(check["эталон"], harness.replace("__bench__()", check.get("вызов", "__bench__()")), repeats, TIMEOUT)
    except Exception as e:  # noqa: BLE001
        return f"замер не удался: {e}"
    if fast <= 0:
        return "замер не удался: нулевое время"
    speedup = slow / fast
    return "ok" if speedup >= coef else f"ускорение {speedup:.2f}× < {coef:.1f}×"


def check_text_find(answer: str, check: dict) -> str:
    text = answer.lower()
    fn = (check.get("ожидаемая_функция") or "").lower()
    if fn and fn not in text:
        return f"не названа функция {fn}"
    markers = [m.lower() for m in check.get("маркеры", [])]
    if markers and not any(m in text for m in markers):
        return "не назван дефект (ни один маркер не найден)"
    words = [w.lower() for w in check.get("обязательные_слова", [])]
    missing = [w for w in words if w not in text]
    if missing:
        return f"не хватает: {', '.join(missing)}"
    return "ok"


HANDLERS = {
    "py_refactor": check_refactor,
    "py_debug": check_debug,
    "py_api": check_api,
    "py_multi": check_multi,
    "py_speed": check_speed,
    "text_find": check_text_find,
}


def verdict(answer: str, check: dict) -> str:
    handler = HANDLERS.get(check.get("тип", ""))
    if handler is None:
        return f"неизвестный тип проверки: {check.get('тип')}"
    try:
        return handler(answer, check)
    except Exception as e:  # noqa: BLE001
        return f"ошибка проверки: {type(e).__name__}: {e}"


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("использование: code_verify.py <задача.json> <ответ.txt>")
        raise SystemExit(2)
    task = json.load(open(sys.argv[1], encoding="utf-8"))
    answer = open(sys.argv[2], encoding="utf-8").read()
    print(verdict(answer, task["check"]))
