# Итоговый сводный рейтинг LLM — 2026-11-21

Снапшоты: Arena — публикация 2026-11-11, BenchLM — 2026-11-13,
AA — каталог на 2026-11-21. Покрытие: 28 / 355 /
49 моделей. Метод — `REPORT.md`, код — `prototype/composite.py`.

## Коротко (для пересылки)

Общий лидер списка — Gemini 4 Neon (Xhigh): C 91.9, источников 3. Ниже — ядро: модели, оценённые всеми тремя источниками.

| модель | вендор | C | разброс | $/1M выход | $/задача |
|---|---|---|---|---|---|
| Gemini 4 Neon (Xhigh) | google | 91.9 | 8 | 15 | 6.44 |
| Gemini 4 Carbon (High) | google | 91.1 | 15 | 20 | 7.76 |
| Claude Opus 5.5 (Max, Default Fallback) | anthropic | 85.2 | 13 | 20 | 10.04 |
| Claude Fable 5.2 (Max, Default Fallback) | anthropic | 82.8 | 37 | 40 | 26.54 |
| Gemini 4 Hydrogen (Xhigh) | google | 72.9 | 17 | 7.5 | 3.16 |
| Claude Sonnet 5.5 (Max, Default Fallback) | anthropic | 63.6 | 13 | 10 | 10.02 |
| Muse Wonder (Max) | meta | 62.0 | 39 | 20 | 6.95 |
| GPT-6.2 Astra (Max) | openai | 60.3 | 80 | 40 | 4 |
| GPT-6.2 Sol (Max) | openai | 51.8 | 67 | 10 | 1.01 |
| GPT-6.1 Terra (Max) | openai | 46.2 | 59 | 5 | 0.96 |

## Как читать

- **C** — взвешенный перцентиль по источникам (0..100) внутри множества сравнения
  43 моделей. С цифрами других выпусков не сопоставлять.
- **разброс** — max−min перцентиль между источниками; 1 пункт ≈ 0.44 места в этом списке.
  `<15` — источники согласны; `15–30` — расходятся на несколько мест (норма: медиана набора 21);
  `30–45` — конфликт критериев, место зависит от выбора источника; `>45` — расхождение на
  20+ мест, C тогда лишь середина между двумя вердиктами, а не место.
- Таблица A — модели, оценённые всеми тремя источниками (ядро рейтинга); таблица B —
  двумя, сравнимы только между собой.

## A. Полное покрытие — все три источника (14)

| # | модель | вендор | C | разброс | AA | Arena | BenchLM | $/1M вход | $/1M выход | $/задача |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Gemini 4 Neon (Xhigh) | google | 91.9 | 8 | 88 | 94 | 96 | 3 | 15 | 6.44 |
| 2 | Gemini 4 Carbon (High) | google | 91.1 | 15 | 83 | 99 | 91 | 4 | 20 | 7.76 |
| 3 | Claude Opus 5.5 (Max, Default Fallback) | anthropic | 85.2 | 13 | 79 | 91 | 86 | 4 | 20 | 10.04 |
| 4 | Claude Fable 5.2 (Max, Default Fallback) | anthropic | 82.8 | 37 | 98 | 61 | 99 | 8 | 40 | 26.54 |
| 5 | Gemini 4 Hydrogen (Xhigh) | google | 72.9 | 17 | 64 | 81 | 73 | 1.5 | 7.5 | 3.16 |
| 6 | Claude Sonnet 5.5 (Max, Default Fallback) | anthropic | 63.6 | 13 | 69 | 56 | 68 | 2 | 10 | 10.02 |
| 7 | Muse Wonder (Max) | meta | 62.0 | 39 | 45 | 84 | 50 | 4 | 20 | 6.95 |
| 8 | GPT-6.2 Astra (Max) | openai | 60.3 | 80 | 93 | 14 | 94 | 8 | 40 | 4 |
| 9 | GPT-6.2 Sol (Max) | openai | 51.8 | 67 | 74 | 16 | 83 | 2 | 10 | 1.01 |
| 10 | GPT-6.1 Terra (Max) | openai | 46.2 | 59 | 60 | 19 | 78 | 1 | 5 | 0.96 |
| 11 | MiMo-V2.6-Pro | xiaomi | 44.1 | 55 | 21 | 76 | 22 | 0.435 | 0.87 | 0.26 |
| 12 | DeepSeek V4.1 Flash 1017 (Max) | deepseek | 40.5 | 25 | 26 | 51 | 47 | 0.3 | 1.2 | 0.6 |
| 13 | Claude Haiku 5.5 (Max) | anthropic | 20.4 | 32 | 36 | 4 | 24 | 0.1 | 0.5 | 0.41 |
| 14 | GPT-6 Luna (Max) | openai | 6.0 | 11 | 12 | 1 | 4 | 0.1 | 0.5 | 0.15 |

## B. Два источника (29)

| # | модель | вендор | C | разброс | AA | Arena | BenchLM | $/1M вход | $/1M выход | $/задача |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Gemini 4 Argon (High) | google | 89.8 | 21 | — | 96 | 76 | — | — | — |
| 2 | Claude Fable 5.1 (Max) | anthropic | 83.0 | 18 | — | 89 | 70 | — | — | — |
| 3 | Claude Opus 5 (Max) | anthropic | 78.5 | 25 | — | 86 | 62 | — | — | — |
| 4 | Claude Fable 5 (High) | anthropic | 68.7 | 16 | — | 74 | 58 | — | — | — |
| 5 | Gemini 3.8 Flash (High) | google | 67.3 | 36 | — | 79 | 42 | — | — | — |
| 6 | Muse Wonder Full (Max) | meta | 58.2 | 11 | 55 | — | 65 | — | — | — |
| 7 | Gemini 3.7 Flash (High) | google | 58.1 | 34 | — | 69 | 35 | — | — | — |
| 8 | Qwen3.8-Max | alibaba | 54.7 | 37 | — | 66 | 30 | — | — | — |
| 9 | Claude Opus 4.7 (High) | anthropic | 54.6 | 53 | — | 71 | 18 | — | — | — |
| 10 | GPT-5.5 (High) | openai | 54.4 | 14 | — | 59 | 45 | — | — | — |
| 11 | GPT-6.1 Sol (Max) | openai | 48.5 | 47 | — | 34 | 81 | — | — | — |
| 12 | Kimi K3.1 Pro | moonshot | 48.1 | 4 | 50 | 46 | — | 2 | 10 | 3.68 |
| 13 | Qwen4 Max | alibaba | 47.2 | 21 | 40 | — | 62 | 1.5 | 4.5 | 3.27 |
| 14 | GPT-5.6 Sol (xHigh) | openai | 46.5 | 9 | — | 44 | 53 | — | — | — |
| 15 | GPT-6 Astra (Max) | openai | 45.7 | 62 | — | 26 | 88 | — | — | — |
| 16 | Claude Opus 4.8 (High) | anthropic | 45.1 | 12 | — | 49 | 37 | — | — | — |
| 17 | Gemini 3.1 Pro Preview | google | 44.2 | 62 | — | 64 | 1 | — | — | — |
| 18 | GPT-5.4 (High) | openai | 40.9 | 41 | — | 54 | 13 | — | — | — |
| 19 | GPT-5.6 Terra (xHigh) | openai | 34.9 | 4 | — | 36 | 32 | — | — | — |
| 20 | MiMo-V2.6-Flash | xiaomi | 32.2 | 21 | — | 39 | 18 | — | — | — |
| 21 | DeepSeek-V4-Pro | deepseek | 30.3 | 35 | — | 41 | 6 | — | — | — |
| 22 | Step 5 Preview | stepfun | 25.5 | 18 | — | 31 | 13 | — | — | — |
| 23 | Ling 3.1 Flash 1019 | ant | 24.1 | 23 | 17 | — | 40 | 0.3 | 0.9 | 3.19 |
| 24 | Grok 4.6 (High) | xai | 23.0 | 6 | — | 21 | 27 | — | — | — |
| 25 | Claude Sonnet 5 (High) | anthropic | 22.6 | 20 | — | 29 | 9 | — | — | — |
| 26 | GPT-6 Sol (Max) | openai | 21.5 | 49 | — | 6 | 55 | — | — | — |
| 27 | Grok 4.7 (Xhigh) | xai | 19.7 | 22 | 31 | 9 | — | 2 | 6 | 7.77 |
| 28 | Qwen3.8 27B (Xhigh) | alibaba | 13.2 | 21 | 2 | 24 | — | 0.5 | 3 | 3.53 |
| 29 | Mistral Large 4 (High) | mistral | 9.2 | 4 | 7 | 11 | — | 0.7 | 2.1 | 2.06 |

## Изменения к прошлому прогону

- Топ-3 сейчас: Gemini 4 Neon (Xhigh), Gemini 4 Carbon (High), Gemini 4 Argon (High)
- Топ-3 прошлого: Claude Fable 5.2 (Max, Default Fallback), Gemini 4 Carbon (High), Claude Opus 5.5 (Max, Default Fallback)
- Заметные сдвиги: GPT-6.1 Terra (Max) 69.2→46.2 (-15 мест); Claude Fable 5.2 (Max, Default Fallback) 97.9→82.8 (-5 мест); GPT-6 Astra (Max) 58.8→45.7 (-9 мест); Claude Opus 4.7 (High) 64.6→54.6 (-7 мест); Claude Haiku 5.5 (Max) 30.4→20.4 (-5 мест); GPT-6.1 Sol (Max) 58.4→48.5 (-3 мест)
- Появились: Gemini 4 Neon (Xhigh), MiMo-V2.6-Flash, DeepSeek-V4-Pro, GPT-6.2 Sol (Max), Step 5 Preview, GPT-6.2 Astra (Max), Qwen4 Max
- Выпали из сравнения: Muse Spark 1.1, Gemini 3.5 Flash (High), Qwen3.7-Max-Preview, Claude Opus 4.6 (High), Gemini 3.6 Flash (High), Grok 4.5, GPT-5.6 Luna (xHigh), Muse Spark 1.2 (xHigh)

## Почему так

- Веса источников: AA 0.40, Arena 0.41,
  BenchLM 0.19; после дедупликации (BenchLM повторяет AA,
  ρ=0.97) — AA 0.49,
  Arena 0.51, BenchLM 0.006.
- Согласие источников: AA–BenchLM 0.973,
  AA–Arena 0.476,
  Arena–BenchLM 0.263.
- Устойчивость порядка: vs равные веса 0.986,
  vs дедуплицированные 0.931, vs «просто AA» 0.892.

## Чего рейтинг не говорит

Рейтинг измеряет общую интеллектуальную силу и людское предпочтение — не пригодность
под конкретную задачу. Перцентиль не показывает величину разрыва. Место не равно выгоде:
смотри $/1M и $/задача рядом с C.
