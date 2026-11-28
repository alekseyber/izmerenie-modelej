#!/usr/bin/env python3
"""Попарные сравнения долей: точный тест Фишера, интервал Ньюкомба для разности,
поправка Холма на множественные сравнения.

Зачем: перекрытие интервалов Уилсона НЕ означает «модели одинаковы». Правильный вопрос —
значима ли разность долей, и с какой мощностью. Здесь считаем без внешних зависимостей.

Использование: python3 stats_pairs.py <файл сравнения .json>
"""
import json
import math
import os
import sys
from itertools import combinations
from statistics import NormalDist


def fisher_two_sided(a, b, c, d):
    """Точный тест Фишера для таблицы 2x2: [[a,b],[c,d]]."""
    n = a + b + c + d
    r1, r2, c1 = a + b, c + d, a + c
    def p_table(x):
        y, z, w = r1 - x, c1 - x, r2 - (c1 - x)
        if min(y, z, w) < 0:
            return 0.0
        return (math.comb(r1, x) * math.comb(r2, c1 - x)) / math.comb(n, c1)
    p_obs = p_table(a)
    total = 0.0
    lo, hi = max(0, c1 - r2), min(r1, c1)
    for x in range(lo, hi + 1):
        p = p_table(x)
        if p <= p_obs + 1e-12:
            total += p
    return min(1.0, total)


def wilson(x, n, z=1.959964):
    if n == 0:
        return 0.0, 0.0
    p = x / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, centre - half), min(1.0, centre + half)


def newcombe(x1, n1, x2, n2, z=1.959964):
    """Интервал для разности долей p1-p2 по методу Ньюкомба (гибрид Вильсона)."""
    p1, p2 = x1 / n1, x2 / n2
    l1, u1 = wilson(x1, n1, z)
    l2, u2 = wilson(x2, n2, z)
    diff = p1 - p2
    lo = diff - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2)
    hi = diff + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)
    return diff, max(-1.0, lo), min(1.0, hi)


def holm(pvals):
    """Поправка Холма: возвращает скорректированные p в исходном порядке."""
    idx = sorted(range(len(pvals)), key=lambda i: pvals[i])
    m = len(pvals)
    adj = [0.0] * m
    prev = 0.0
    for rank, i in enumerate(idx):
        val = min(1.0, (m - rank) * pvals[i])
        prev = max(prev, val)
        adj[i] = prev
    return adj


def main():
    path = sys.argv[1]
    d = json.load(open(path, encoding='utf-8'))
    table = d['table']
    models = sorted(table, key=lambda m: -table[m]['ok'])
    pairs = list(combinations(models, 2))
    raw = []
    for m1, m2 in pairs:
        x1, n1 = table[m1]['ok'], table[m1]['n']
        x2, n2 = table[m2]['ok'], table[m2]['n']
        a, b, c, dd = x1, n1 - x1, x2, n2 - x2
        p = fisher_two_sided(a, b, c, dd)
        diff, lo, hi = newcombe(x1, n1, x2, n2)
        raw.append((m1, m2, x1, n1, x2, n2, p, diff, lo, hi))
    adj = holm([r[6] for r in raw])
    print(f"{'сравнение':52} {'разность':>9} {'95% ДИ разности':>18} {'p':>7} {'p(Holm)':>8}")
    for r, p_adj in zip(raw, adj):
        m1, m2, x1, n1, x2, n2, p, diff, lo, hi = r
        mark = '  ←' if p_adj < 0.05 else ''
        print(f"{m1[:24]:24} vs {m2[:24]:24} {diff*100:+8.1f}пп {lo*100:+6.1f}…{hi*100:+6.1f} "
              f"{p:7.3f} {p_adj:8.3f}{mark}")
    print('\nпоправка Холма на', len(raw), 'сравнений; ← — различие значимо после поправки')


if __name__ == '__main__':
    main()
