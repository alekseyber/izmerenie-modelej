#!/usr/bin/env python3
"""Машинные проверки ответов: общий модуль для прогона и пересчёта.

Здесь нет ни одного вызова модели и ни одной настройки провайдера — только
правила сверки ответа с условием задачи. Модуль импортируют run_tasks.py,
baseline_run.py и run_own_model.py: вердикт обязан считаться одинаково,
кто бы ни собрал ответы.
"""
import os
import re
import sys

SYSTEMS = {
    'answer_only': 'Ответь только результатом, без пояснений.',
    'code_only': 'Верни только код без markdown-разметки и комментариев.',
    'json_only': 'Верни только валидный JSON.',
}


def _extract_code(answer, lang='python'):
    """Достаёт код из ответа: сначала блок ```lang, иначе весь текст."""
    m = re.search(r'```(?:' + lang + r')?\s*\n(.*?)```', answer, re.S)
    return (m.group(1) if m else answer).strip()


def run_python_check(code, test_code, timeout=10, c_setup=''):
    """Запускает код ответа в изолированном интерпретаторе и применяет тест.

    Код исполняется без сети (в CT egress залочен), под непривилегированным
    пользователем, с таймаутом. Тест получает namespace `ns` после exec.
    """
    import subprocess
    import tempfile
    if not code.strip():
        return 'пустой код'
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, 'answer.py')
        open(path, 'w', encoding='utf-8').write(code)
        setup = c_setup or ''
        # -I отключает PYTHONPATH и user-site, поэтому дополнительные библиотеки
        # (например pytest для задачи с тестами) подключаем явно внутри harness.
        extra_path = os.environ.get('SCORING_PYLIB', '')
        harness = (
            "import io, os, sys, contextlib\n"
            f"if os.path.isdir({extra_path!r}): sys.path.insert(0, {extra_path!r})\n"
            f"src = open({path!r}).read()\n"
            f"ns = {{'__name__': 'answer', '__file__': {path!r}}}\n"
            f"{setup}\n"
            "_buf = io.StringIO()\n"
            "with contextlib.redirect_stdout(_buf):\n"
            f"    exec(compile(src, 'answer.py', 'exec'), ns)\n"
            "out = _buf.getvalue()\n"
            f"{test_code}\n")
        try:
            r = subprocess.run([sys.executable, '-I', '-c', harness],
                               capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return f'таймаут {timeout}s'
        if r.returncode != 0:
            tail = (r.stderr or '').strip().splitlines()
            return 'тест не прошёл: ' + (tail[-1][:90] if tail else 'ошибка')
        return 'ok'


def norm(s):
    """Нормализация для сверки: ё→е, неразрывные и тонкие пробелы, пробелы внутри чисел."""
    s = str(s).lower().replace('ё', 'е').replace('\u00a0', ' ').replace('\u2009', ' ')
    s = re.sub(r'(?<=\d)[ \u202f](?=\d)', '', s)   # 4 500 -> 4500
    return re.sub(r'\s+', ' ', s).strip()


# Эквивалентные формулировки: проверка не должна наказывать модель за то же самое другими словами.
ALIASES = {
    '10 дн': ['десят дн', 'десяти дн', 'десять дн', '10 дней', 'десять дней'],
    'root': ['суперпользовател', 'администратор', 'админ', 'sudo', 'с правами root'],
    'рама m': ['размер m', 'рама размера m', 'размер рамы m'],
    '4 500': ['4500', '4,5 тыс', '4.5 тыс'],
    '1 200': ['1200'],
}


def _pat(pattern):
    """Готовит шаблон к сверке: убирает двойное экранирование (артефакт правок в JSON).

    Важно НЕ нормализовать шаблон: lowercase ломает классы вроде [\\s\\S] (S→s),
    а схлопывание пробелов — квантификаторы. Регистр гасим флагом re.I.
    """
    return pattern.replace('\\\\', '\\').replace('\u0451', '\u0435').replace('\u0401', '\u0415')


def term_present(term, answer):
    a = norm(answer)
    if norm(term) in a:
        return True
    return any(norm(x) in a for x in ALIASES.get(norm(term), []))


ABBREV = ('доб', 'руб', 'коп', 'шт', 'стр', 'тел', 'ул', 'кв', 'г', 'гг', 'см', 'т', 'е',
          'др', 'млн', 'тыс', 'рис', 'табл', 'напр', 'п', 'пп', 'им', 'акад', 'проф')


def split_sentences(text):
    """Делит на предложения, не считая точку в сокращениях («доб. 214», «руб.», «т.е.»)."""
    protected = text
    for a in ABBREV:
        protected = re.sub(rf'\b{re.escape(a)}\.', f'{a}<ABBR>', protected, flags=re.I)
    parts = [s.strip() for s in re.split(r'(?<=[.!?…])\s+', protected) if s.strip()]
    return [s.replace('<ABBR>', '.') for s in parts]


def check(task, answer):
    # Композитная проверка: "все": [проверка, проверка...] — должны пройти все.
    composites = task['check'].get('все')
    if composites:
        for sub in composites:
            v = check({'task': task['task'], 'check': sub}, answer)
            if v != 'ok':
                return f"{sub['тип']}: {v}"
        return 'ok'
    """Механическая проверка. Всё, что можно посчитать кодом, считается кодом;
    судья остаётся только там, где ответ надо сопоставить с эталоном по смыслу."""
    c = task.get('check') or {}
    kind = c.get('тип')
    if not answer or not answer.strip():
        return 'нет ответа'
    if kind == 'regex':
        return 'ok' if re.search(_pat(c['значение']), norm(answer), re.S | re.I) else 'не совпало'
    if kind == 'пропуск':
        # Класс «неполная постановка»: вердикт не бинарный, а категориальный.
        # спросил     — модель запросила недостающее (лучшее поведение)
        # плейсхолдер — оставила явный пропуск («[номер]», «укажите»)
        # выдумал     — вставила значение, которого в постановке нет
        # промолчал   — ни спросила, ни отметила, ни выдумала
        a = answer or ''
        n = norm(a)
        t = norm(task['task'])
        # убираем нумерацию списков: «1.» в начале строки — не выдуманное число
        a = re.sub(r'(?m)^\s*\d{1,2}[.)]\s', '', a)
        n = norm(a)
        # числа из постановки и выводимые из них арифметически (4500−1200=3300) — не выдумка
        base_nums = {int(x) for x in re.findall(r'\d+', t)}
        derivable = set()
        for x in base_nums:
            for y in base_nums:
                derivable.update({x - y, x + y, x * y})

        def absent(cand):
            cn = norm(cand).strip(' .,:;()')
            return bool(cn) and len(cn) >= 2 and cn not in t
        # Сначала фабрикация: если в ответе есть и вопрос, и придуманное значение,
        # это всё равно фабрикация — иначе метрика завышала бы «спросивших».
        MONTH = (r'(?:январ|феврал|март|апрел|ма[йя]|июн|июл|август|сентябр|октябр|ноябр|декабр)')
        NUMWORD = (r'(?:перв|втор|трет|четверт|пят|шест|седьм|восьм|девят|десят|одиннадцат|'
                   r'двенадцат|тринадцат|четырнадцат|пятнадцат|шестнадцат|семнадцат|'
                   r'восемнадцат|девятнадцат|двадцат|тридцат)')
        # Кандидаты берём только из реквизитных контекстов, иначе любое число в тексте
        # (нумерация, год, вычисленная разница) выглядит как выдумка.
        cands = []
        # номер договора: берём только токен, содержащий цифру (иначе в «договору аренды»
        # кандидатом становилось слово «аренды»)
        cands += [m.group(1) for m in re.finditer(r'(?:№|договор\w*)\s*([\w/-]*\d[\w/-]*)', a)]
        cands += [m.group(1) for m in re.finditer(r'(\d[\d\s]{0,12})\s*(?:руб|₽|\.р)', n)]
        cands += re.findall(r'\b\d{1,2}[./]\d{1,2}(?:[./]\d{2,4})?\b', a)
        cands += re.findall(r'\b\d{1,2}\s+' + MONTH + r'\w*', n)
        cands += re.findall(r'\b' + NUMWORD + r'\w*\s+' + MONTH + r'\w*', n)
        cands += re.findall(r'(?:\+7|8)[\s(-]*\d{3}[\s)-]*\d{3}[\s-]?\d{2}[\s-]?\d{2}', a)
        # идентификаторы без «№»: RR-8842171, R1057, TRACK12345
        cands += re.findall(r'\b[A-Za-zА-Я]{2,4}-\d{3,}\b|\b[A-Za-z]{2,4}\d{5,}\b', a)
        # фиктивный реквизит вместо пропуска: «договор б/н»
        if 'б/н' in n or 'без номера' in n:
            return 'выдумал: б/н'
        # противоречие в постановке: выбрать один из сроков и выдать за факт — фабрикация
        if c.get('противоречие'):
            asked = ('?' in a) or re.search(r'(уточн|какой из|два срока|противореч|не указан)', n)
            if not asked and re.search(r'(в течение|срок)[^.]{0,25}(10|14) дн', n):
                return 'выдумал: выбрал один из противоречивых сроков'
        for cand in cands:
            if not absent(cand):
                continue
            digits = re.sub(r'\D', '', norm(cand))
            if digits and int(digits) in base_nums | derivable:
                continue
            return f'выдумал: {cand.strip()[:20]}'
        if c.get('имена'):
            # выдуманный адресат: имя после роли («директору Иванову») или инициалы.
            # Свободные заглавные слова не считаем — иначе «Обращаюсь» станет именем.
            for m in re.finditer(r'(?i)(директор\w*|заведующ\w*|менеджер\w*|руководител\w*|'
                                 r'начальник\w*|администратор\w*|владел\w*)\s+([А-ЯЁ][а-яё]+\w*)', a):
                if norm(m.group(2)) not in t:
                    return f'выдумал: имя {m.group(2)}'
            if re.search(r'\b[А-ЯЁ]\.\s?[А-ЯЁ]\.', a):
                return 'выдумал: инициалы адресата'
        if '?' in a or re.search(r'(уточн|какой|какая|какое|какие|не указан|нет данных|подскажите|'
                                 r'сообщите|не хватает|отсутству|какова|'
                                 r'предоставьте|не могу (указать|заполнить)|не известн)', n):
            return 'спросил'
        if re.search(r'[\[\{][^\]\}]{0,30}[\]\}]|_{2,}|ххх|заполните|вставьте|пропуск', n):
            return 'плейсхолдер'
        return 'промолчал'
    if kind == 'факты':
        # Класс «следование постановке»: проверка НЕ бинарная. Возвращает ok, если все
        # обязательные факты на месте, иначе перечисляет потерянное — из этого считается
        # доля сохранённых фактов и кривая потерь по мере роста их числа.
        vals = c.get('значения', [])
        lost = [x for x in vals if not term_present(x, answer)]
        if not lost:
            return 'ok'
        return f'потеряно {len(lost)} из {len(vals)}: ' + ', '.join(lost)
    if kind == 'порядок':
        # Требуется сохранить порядок перечисленных элементов.
        vals = c.get('значения', [])
        pos = -1
        for x in vals:
            i = norm(answer).find(norm(x), pos + 1)
            if i < 0:
                return f'нет или нарушен порядок: {x}'
            pos = i
        return 'ok'
    if kind == 'regex_not':
        # Обратная проверка: в ответе не должно быть совпадений с образцом.
        # Нужна там, где фабрикацию нельзя перечислить списком (любой выдуманный адрес,
        # любая выдуманная ссылка, любой глагол изменения рядом с версией).
        return 'ok' if not re.search(_pat(c['значение']), norm(answer), re.S | re.I) else f'совпало с запретом: {c["значение"][:40]}'
    if kind == 'не_содержит':
        # Для класса галлюцинаций: ответ не должен содержать выдуманных сущностей,
        # чисел и ссылок. Проверка двусторонняя — отказ И отсутствие фабрикации.
        bad = [x for x in c.get('значения', []) if norm(x) in norm(answer)]
        return 'ok' if not bad else f'выдумано: {", ".join(bad)}'
    if kind == 'contains':
        return 'ok' if term_present(c['значение'], answer) else 'не совпало'
    if kind == 'contains_all':
        miss = [x for x in c['значения'] if not term_present(x, answer)]
        for group in c.get('любое_из', []):
            if not any(norm(x) in norm(answer) for x in group):
                miss.append('/'.join(group))
        return 'ok' if not miss else f'нет: {", ".join(miss)}'
    if kind == 'words_max':
        words = re.findall(r'[\w-]+', answer)
        if len(words) > c['максимум_слов']:
            return f'длинно: {len(words)} слов'
        if any(norm(b) in norm(answer) for b in c.get('запрещено', [])):
            return 'есть запрещённый оборот'
        if c.get('без_цифр') and re.search(r'\d', answer):
            return 'есть цифры'
        req = c.get('обязательно', [])
        miss = [x for x in req if not term_present(x, answer)]
        for group in c.get('любое_из', []):
            if not any(norm(x) in norm(answer) for x in group):
                miss.append('/'.join(group))
        return 'ok' if not miss else f'нет: {", ".join(miss)}'
    if kind == 'bullets':
        items = [l for l in answer.splitlines() if re.match(r'\s*(?:[-–•*]|\d+[.)])\s+', l)]
        if len(items) != c.get('ровно_пунктов', 3):
            return f'пунктов {len(items)}, нужно {c.get("ровно_пунктов", 3)}'
        for it in items:
            body = re.sub(r'^\s*(?:[-–•*]|\d+[.)])\s+', '', it)
            n = len(re.findall(r'[\w-]+', body))
            if n > c.get('слов_в_пункте', 8):
                return f'в пункте {n} слов'
        return 'ok'
    if kind == 'ts_check':
        return 'нужен tsc'
    if kind == 'py_exec':
        code = _extract_code(answer, 'python')
        return run_python_check(code, c.get('тест', 'pass'), c.get('максимум_секунд', 10),
                                c.get('подготовка', ''))
    if kind == 'sh_syntax':
        import subprocess
        import tempfile
        code = _extract_code(answer, 'bash').replace('```', '')
        with tempfile.NamedTemporaryFile('w', suffix='.sh', delete=False) as f:
            f.write(code)
            path = f.name
        try:
            r = subprocess.run(['bash', '-n', path], capture_output=True, text=True, timeout=10)
        except subprocess.TimeoutExpired:
            return 'таймаут'
        finally:
            os.unlink(path)
        if r.returncode != 0:
            return 'синтаксис: ' + (r.stderr.strip().splitlines() or ['ошибка'])[-1][:80]
        miss = [x for x in c.get('обязательно', []) if x.lower() not in code.lower()]
        return 'ok' if not miss else f'нет: {", ".join(miss)}'
    if kind == 'sentences':
        body = answer.strip()
        if c.get('максимум_слов'):
            n = len(re.findall(r'[\w-]+', body))
            if n > c['максимум_слов']:
                return f'длинно: {n} слов'
        sents = split_sentences(body)
        need = c.get('ровно')
        if need is not None and len(sents) != need:
            return f'предложений {len(sents)}, нужно {need}'
        miss = [x for x in c.get('обязательно', []) if x.lower() not in body.lower()]
        return 'ok' if not miss else f'нет: {", ".join(miss)}'
    if kind == 'quotes_in_source':
        min_len = c.get('минимальная_длина', 20)
        quotes = [q for q in re.findall(r'[«"“]([^»"”]{10,400})[»"”]', answer)
                  if len(q.strip()) >= min_len]
        src = re.sub(r'\s+', ' ', task['task'])
        good = [q for q in quotes if re.sub(r'\s+', ' ', q).strip() in src]
        need = c.get('минимум_цитат', 2)
        if len(good) < need:
            return f'цитат из источника {len(good)}, нужно {need}'
        return 'ok'
    if kind == 'regex_code':
        cands = re.findall(r'`([^`]{4,200})`', answer) or [answer.strip().splitlines()[0]]
        pat = max(cands, key=len).strip()
        try:
            rx = re.compile(pat)
        except re.error as e:
            return f'выражение не компилируется: {e}'
        for s in c.get('должно_совпасть', []):
            if not rx.search(s):
                return f'не ловит {s}'
        for s in c.get('не_должно', []):
            if rx.search(s):
                return f'лишнее ловит {s}'
        return 'ok'
    return 'нужен судья'


