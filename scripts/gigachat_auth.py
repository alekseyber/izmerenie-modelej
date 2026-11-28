#!/usr/bin/env python3
"""Авторизация GigaChat: OAuth-токен по ключу авторизации.

GigaChat открывает OpenAI-совместимый интерфейс (`/v1/chat/completions`), но перед
ним нужен токен: POST на OAuth-эндпоинт с `Authorization: Basic <ключ>`, телом
`scope=GIGACHAT_API_PERS` и заголовком `RqUID`. Токен живёт около 30 минут, поэтому
он кэшируется на процесс и обновляется заранее.

Все точки прогона берут токен отсюда, чтобы условия вызова не расходились.

Ключ авторизации берётся из файла (`--key-file`, переменная `GIGACHAT_KEY_FILE`)
или из переменной окружения (`GIGACHAT_KEY`). В репозиторий его класть нельзя.
"""
import json
import os
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

OAUTH = os.environ.get('GIGACHAT_OAUTH', 'https://ngw.devices.sberbank.ru:9443/api/v2/oauth')
SCOPE = os.environ.get('GIGACHAT_SCOPE', 'GIGACHAT_API_PERS')
BASE = os.environ.get('GIGACHAT_BASE', 'https://api.giga.chat')

_tok = {'value': None, 'exp': 0.0}


def _context(ca_file=None):
    """Контекст TLS. Часть окружений требует корневой сертификат НУЦ Минцифры.

    Путь к несуществующему файлу — частая ошибка при настройке, поэтому говорим прямо,
    какой файл не найден, вместо голого FileNotFoundError из глубины ssl.
    """
    ca = ca_file or os.environ.get('GIGACHAT_CA')
    if ca and not os.path.exists(ca):
        raise SystemExit('файл сертификата не найден: %s (переменная GIGACHAT_CA)' % ca)
    return ssl.create_default_context(cafile=ca) if ca else ssl.create_default_context()


def read_key(key_file=None):
    """Ключ авторизации: сначала файл, потом переменная окружения."""
    path = key_file or os.environ.get('GIGACHAT_KEY_FILE')
    if path:
        if not os.path.exists(path):
            raise SystemExit('файл ключа не найден: %s (GIGACHAT_KEY_FILE)' % path)
        return open(path, encoding='utf-8').read().strip()
    key = os.environ.get('GIGACHAT_KEY', '').strip()
    if not key:
        raise SystemExit('нет ключа GigaChat: задайте GIGACHAT_KEY или GIGACHAT_KEY_FILE')
    return key


def token(key=None, ca_file=None, force=False):
    """Токен доступа. Кэшируется на процесс и обновляется за пять минут до истечения."""
    if not force and _tok['value'] and time.time() < _tok['exp'] - 300:
        return _tok['value']
    key = key or read_key()
    req = urllib.request.Request(
        OAUTH, data=urllib.parse.urlencode({'scope': SCOPE}).encode(),
        headers={'Content-Type': 'application/x-www-form-urlencoded',
                 'Accept': 'application/json',
                 'RqUID': str(uuid.uuid4()),
                 'Authorization': 'Basic ' + key}, method='POST')
    with urllib.request.urlopen(req, timeout=30, context=_context(ca_file)) as r:
        body = json.loads(r.read().decode())
    _tok['value'] = body['access_token']
    # В ответе есть expires_at (мс), но он бывает сдвинут: считаем от текущего времени,
    # как делает документация сервиса.
    _tok['exp'] = time.time() + 29 * 60
    return _tok['value']


def chat(model, messages, max_tokens=4096, temperature=0, key=None, ca_file=None, timeout=300):
    """Один вызов чат-комплишена. Возвращает распарсенный ответ сервиса."""
    body = json.dumps({'model': model, 'messages': messages, 'max_tokens': max_tokens,
                       'temperature': temperature, 'stream': False}).encode()
    for attempt in (1, 2):
        req = urllib.request.Request(BASE.rstrip('/') + '/v1/chat/completions', data=body,
                                     headers={'Content-Type': 'application/json',
                                              'Authorization': 'Bearer ' + token(key, ca_file)},
                                     method='POST')
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=_context(ca_file)) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            # 401 — истёк токен: обновляем один раз, второй раз не пробуем.
            if e.code == 401 and attempt == 1:
                token(key, ca_file, force=True)
                continue
            raise
