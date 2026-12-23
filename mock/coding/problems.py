import random
import re

from mock.coding import languages
from mock.coding.catalog import PROBLEMS

LANGUAGES = {'python': 'Python', 'javascript': 'JavaScript', 'sql': 'SQL (SQLite)', **languages.LANGUAGES}

# Chance of an SQL problem per role track. Tracks that are not listed never get one.
SQL_SHARE = {'data_ml': 0.5, 'backend': 0.25}
JAVASCRIPT_TRACKS = {'frontend', 'mobile'}      # the language selected first; the user can change it
USED_PREFIX = 'coding:'     # marks coding problems among a user's UsedQuestion rows


def choose(track, difficulty, used_ids=()):
    """A random problem for this role track and difficulty, one the user has not had before if possible."""
    kind = 'sql' if random.random() < SQL_SHARE.get(track, 0) else 'code'
    pool = [p for p in PROBLEMS.values() if p.kind == kind and p.difficulty == difficulty]
    return random.choice([p for p in pool if p.id not in used_ids] or pool)


def _camel(name):
    return re.sub(r'_(\w)', lambda m: m.group(1).upper(), name)


def function_name(problem, language):
    if language in languages.LANGUAGES:
        return languages.function_name(problem, language)
    return _camel(problem.function) if language == 'javascript' else problem.function


def starter_code(problem, language):
    if language in languages.LANGUAGES:
        return languages.starter_code(problem, language)
    params = ', '.join(problem.params)
    if language == 'python':
        return f'def {problem.function}({params}):\n    # Write your solution here\n    pass\n'
    if language == 'javascript':
        return f'function {function_name(problem, language)}({params}) {{\n  // Write your solution here\n}}\n'
    return '-- Write your query here\nSELECT\n'


def is_unchanged(problem, language, code):
    """True when nothing was written: no code at all, or only the starter code."""
    return ''.join(code.split()) in ('', ''.join(starter_code(problem, language).split()))


def public_problem(problem, track=''):
    """Everything the browser needs. Never add `solutions` here."""
    first = 'javascript' if track in JAVASCRIPT_TRACKS else problem.languages[0]
    return {
        'id': problem.id,
        'title': problem.title,
        'difficulty': problem.difficulty,
        'description': problem.description.split('\n\n'),
        'limits': list(problem.limits),
        'params': list(problem.params),
        'tables': {name: list(columns) for name, columns in (problem.tables or {}).items()},
        'languages': [{'key': key, 'label': LANGUAGES[key], 'function': function_name(problem, key),
                       'starter': starter_code(problem, key),
                       'program': (languages.program(problem, key) if key in languages.LANGUAGES
                                   else None)}
                      for key in sorted(problem.languages, key=lambda key: key != first)],
        'tests': [{'input': args, 'expected': expected, 'visible': i < len(problem.visible)}
                  for i, (args, expected) in enumerate(problem.tests)],
    }
