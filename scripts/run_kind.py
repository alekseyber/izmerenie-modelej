#!/usr/bin/env python3
"""Назначение файла прогона: единый контракт для анализаторов.

Правило: анализатор читает только файлы своего назначения. Файл без поля `kind`
определяется по имени; неопознанный — считается чужим и не читается.
"""
import json
import os

KINDS = {
    'main': 'основной прогон по набору',
    'repro': 'ось воспроизводимости',
    'temp': 'контрольный опыт по температуре',
    'superseded': 'отменён: технический дефект во время прогона',
}


def kind_of(path, run=None):
    if run is not None and run.get('kind'):
        return run['kind']
    name = os.path.basename(path)
    if 'BLOCKED' in name:
        return 'superseded'
    if name.startswith('repro-'):
        return 'repro'
    if name.startswith('temp0.7-'):
        return 'temp'
    return 'main'


def load(path, want=None):
    """Читает прогон; если want задан и назначение не совпало — отказ."""
    with open(path, encoding='utf-8') as fh:
        run = json.load(fh)
    k = kind_of(path, run)
    if want and k != want:
        raise SystemExit(f'{os.path.basename(path)}: назначение {k}, анализатор ждёт {want}')
    return run, k
