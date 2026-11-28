#!/usr/bin/env python3
"""Проверка CLI прогона своей модели: адрес, отказы, коды возврата.

Тест не ходит в сеть и не требует ключа: проверяются ветки, где прогон должен
остановиться до вызова модели. Так закрыты два случая, которые легко принять
за успешный прогон: опечатка в --only и неверный адрес провайдера.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
from run_own_model import endpoint  # noqa: E402

ok = fail = 0


def case(name, cond, note=''):
    global ok, fail
    if cond:
        ok += 1
        print('  %-52s OK  %s' % (name, note))
    else:
        fail += 1
        print('  %-52s ПРОВАЛ  %s' % (name, note))


def run(args, env_extra=None):
    env = dict(os.environ)
    env.pop('MY_API_KEY', None)
    env.update(env_extra or {})
    return subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'run_own_model.py')] + args,
                          capture_output=True, text=True, env=env)


print('A. адрес комплишена')
case('база с /v1', endpoint('https://api.x/v1') == 'https://api.x/v1/chat/completions')
case('база с /v1/', endpoint('https://api.x/v1/') == 'https://api.x/v1/chat/completions')
case('полный адрес не дублируется',
     endpoint('https://api.x/v1/chat/completions') == 'https://api.x/v1/chat/completions')

print('B. отказы до вызова модели')
r = run(['--set', 'everyday-set.json', '--model', 'probe',
         '--base-url', 'https://api.x/v1', '--only', 'нет-такой-задачи'])
case('опечатка в --only: код 1', r.returncode == 1, 'код %d' % r.returncode)
case('опечатка в --only: сказано, что задач нет', 'не осталось задач' in (r.stdout + r.stderr))
case('опечатка в --only: подсказаны id набора', 'letter-refuse' in (r.stdout + r.stderr))
case('пустой фильтр: файл прогона не создан', 'файл прогона' not in r.stdout)

r = run(['--set', 'нет-такого.json', '--model', 'probe', '--base-url', 'https://api.x/v1'])
case('нет набора: отказ', r.returncode != 0, 'код %d' % r.returncode)

r = run(['--set', 'everyday-set.json', '--model', 'probe', '--base-url', 'https://api.x/v1', '--limit', '1'])
case('нет ключа: отказ с подсказкой', r.returncode != 0 and 'MY_API_KEY' in (r.stdout + r.stderr))

r = run(['--set', 'everyday-set.json', '--model', 'GigaChat-3-Ultra', '--provider', 'gigachat', '--limit', '1'])
case('GigaChat без ключа: отказ с подсказкой',
     r.returncode != 0 and 'GIGACHAT_KEY' in (r.stdout + r.stderr))

r = run(['--set', 'everyday-set.json', '--model', 'probe', '--limit', '1'])
case('без --base-url для openai: отказ', r.returncode != 0 and 'base-url' in (r.stdout + r.stderr))

print('\nитог: %d ok, %d провал' % (ok, fail))
sys.exit(1 if fail else 0)
