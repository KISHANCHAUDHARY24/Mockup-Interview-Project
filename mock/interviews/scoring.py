"""Committee-style scoring: question, round and skill scores, and the final verdict.

Everything here is plain Python on the answers graded by api.evaluate_response. Gemini never
decides the verdict, so the same scores always give the same result.

One "entry" is one graded answer (an item of session['feedback_data']). A main question and its
follow-ups form a "group".
"""
import re

CRITERIA = ('clarity', 'relevance', 'confidence', 'conciseness', 'problem_solving')

INTRO_WEIGHT = 5            # the introduction's share of the overall score; the rest share the other 95

HINT_PENALTY = 5            # points taken off a main answer when its hint was used

CODING_TESTS_WEIGHT = 60    # the tests' share of a coding answer's score; Gemini's review has the rest

# Rounds that don't count towards the verdict.
UNASSESSED_ROUNDS = {'intro', 'closing'}

# (minimum committee score, verdict), best first. The unrounded score is compared.
VERDICT_BANDS = ((85, 'strong_hire'), (70, 'hire'), (55, 'borderline'), (40, 'no_hire'), (0, 'strong_no_hire'))
WEAK_ROUND_BELOW = 40       # any assessed round below this: at most Borderline
STRONG_HIRE_ROUND_MIN = 70  # Strong Hire needs every assessed round at least here
MIN_ANSWERED_SHARE = 0.5    # fewer assessed questions answered than this: no verdict

VERDICTS = {
    'strong_hire': 'Strong Hire',
    'hire': 'Hire',
    'borderline': 'Borderline',
    'no_hire': 'No Hire',
    'strong_no_hire': 'Strong No Hire',
    'not_enough': 'Not enough answers',
}

STAR_PARTS = ('situation', 'task', 'action', 'result')
STAR_LEVELS = ('missing', 'partial', 'clear')   # worst to best


def _mean(values):
    # round() removes float noise, so an exact 85 is never seen as 84.99999999999999
    return round(sum(values) / len(values), 6) if values else None


def _display(score):
    return None if score is None else round(score, 1)


def entry_score(entry):
    """Score of one answer (0-100), or None when it could not be graded. The hint penalty is taken
    off here, on reading: the stored score stays as graded, so it can never be applied twice."""
    if entry.get('graded') is False:
        return None
    score = entry.get('score')
    if score is None:   # older data only has the text
        match = re.search(r'Score:\s*(\d+\.?\d*)\s*%?', entry.get('feedback', ''), re.IGNORECASE)
        score = float(match.group(1)) if match else None
    if score is not None and entry.get('hint_used'):
        score = max(0.0, score - HINT_PENALTY)
    return score


def coding_score(passed, total, review):
    """Score of a coding answer (0-100): tests and review mixed. One of them may be missing: `passed`
    is None when the tests did not run, `review` is None when Gemini could not review the code."""
    tests = None if passed is None or not total else 100 * passed / total
    if tests is None or review is None:
        return review if tests is None else tests
    return round((CODING_TESTS_WEIGHT * tests + (100 - CODING_TESTS_WEIGHT) * review) / 100, 6)


def group_by_main_question(entries):
    """Lists of entries: each main answer followed by its follow-up answers."""
    groups = []
    for entry in entries:
        if entry.get('is_follow_up') and groups:
            groups[-1].append(entry)
        else:
            groups.append([entry])
    return groups


def question_score(group):
    """A main question's score: the average of its answer and its follow-up answers."""
    return _mean([s for s in map(entry_score, group) if s is not None])


def calculate_scores(entries):
    """Return (overall, average).

    Overall: the introduction weighs 5% and the other main questions share 95%. Follow-ups are
    averaged into their main question, so they never change how much other questions count. A
    question that could not be graded is left out and the graded ones share its weight.
    Average: plain mean of the graded main questions."""
    scores = [question_score(group) for group in group_by_main_question(entries)]
    graded = [s for s in scores if s is not None]
    if not graded:
        return 0.0, 0.0
    intro, others = scores[0], [s for s in scores[1:] if s is not None]
    if intro is None:
        overall = _mean(others)
    elif others:
        overall = (INTRO_WEIGHT * intro + (100 - INTRO_WEIGHT) * _mean(others)) / 100
    elif len(scores) > 1:       # the other answers could not be graded
        overall = intro
    else:                       # only the introduction was reached
        overall = INTRO_WEIGHT * intro / 100
    return round(overall, 1), round(_mean(graded), 1)


def average_breakdown(entries):
    """Average of each of the five criteria (0-10) over the graded answers."""
    result = {}
    for c in CRITERIA:
        values = [float(e['breakdown'][c]) for e in entries
                  if e.get('graded') is not False and (e.get('breakdown') or {}).get(c) is not None]
        result[c] = round(sum(values) / len(values), 1) if values else 0.0
    return result


def skill_scores(entries):
    """Average rating (0-10) per skill across the interview, in the order the skills came up."""
    ratings = {}
    for entry in entries:
        if entry.get('graded') is False:
            continue
        for skill in entry.get('skills') or []:
            ratings.setdefault(skill['name'], []).append(float(skill['score']))
    return [{'name': name, 'score': round(sum(v) / len(v), 1), 'ratings': len(v)} for name, v in ratings.items()]


def combine_star(group):
    """Best rating per STAR part over a main answer and its follow-ups, or None if not a STAR question."""
    checks = [e['star'] for e in group if e.get('star')]
    if not checks:
        return None
    combined = {part: max((c.get(part, 'missing') for c in checks), key=STAR_LEVELS.index) for part in STAR_PARTS}
    tips = [c['tip'] for c in checks if c.get('tip')]
    complete = all(combined[part] == 'clear' for part in STAR_PARTS)
    combined['tip'] = '' if complete or not tips else tips[-1]
    return combined


def _is_answered(group):
    return any(e.get('answered', True) and entry_score(e) is not None for e in group)


def round_results(entries, plan=None):
    """One dict per round in interview order. `score` is None when no answer in it was graded.
    Scores are not rounded here, because the verdict compares the exact values."""
    rounds = {}

    def get(item):
        key = item.get('round_key', '')
        return rounds.setdefault(key, {'key': key, 'name': item.get('round_name') or 'Interview',
                                       'planned': 0, 'reached': 0, 'answered': 0, 'scores': []})

    for item in plan or []:
        get(item)['planned'] += 1
    for group in group_by_main_question(entries):
        r = get(group[0])
        r['reached'] += 1
        r['answered'] += _is_answered(group)
        score = question_score(group)
        if score is not None:
            r['scores'].append(score)
    results = []
    for r in rounds.values():
        r['planned'] = max(r['planned'], r['reached'])
        r['score'] = _mean(r.pop('scores'))
        r['assessed'] = r['key'] not in UNASSESSED_ROUNDS
        results.append(r)
    return results


def decide_verdict(rounds):
    """Return (verdict key, committee score, reason) from round_results()."""
    assessed = [r for r in rounds if r['assessed']]
    planned = sum(r['planned'] for r in assessed)
    answered = sum(r['answered'] for r in assessed)
    scored = [r for r in assessed if r['score'] is not None]
    committee = _mean([r['score'] for r in scored])

    if not scored or answered < planned * MIN_ANSWERED_SHARE:
        return 'not_enough', committee, (
            f'{answered} of {planned} main questions were answered and graded. '
            'At least half are needed for a verdict.')

    verdict = next((key for minimum, key in VERDICT_BANDS if committee >= minimum), 'strong_no_hire')
    reason = (f'Committee score {_display(committee)}%: the average of the round scores, '
              'without the introduction and closing.')
    weak = [r['name'] for r in scored if r['score'] < WEAK_ROUND_BELOW]
    if weak and verdict in ('strong_hire', 'hire'):
        verdict = 'borderline'
        reason += f" Limited to Borderline because of a round below {WEAK_ROUND_BELOW}%: {', '.join(weak)}."
    elif verdict == 'strong_hire':
        below = [r['name'] for r in scored if r['score'] < STRONG_HIRE_ROUND_MIN]
        if below:
            verdict = 'hire'
            reason += (f" Strong Hire needs every round at {STRONG_HIRE_ROUND_MIN}% or more; "
                       f"below that: {', '.join(below)}.")
    return verdict, committee, reason


def build_report(entries, plan=None):
    """The interview's scores and verdict as JSON-safe data (without the written summary)."""
    rounds = round_results(entries, plan)
    verdict, committee, reason = decide_verdict(rounds)
    overall, average = calculate_scores(entries)
    return {
        'verdict': verdict,
        'verdict_label': VERDICTS[verdict],
        'verdict_reason': reason,
        'committee_score': _display(committee),
        'overall_score': overall,
        'average_score': average,
        'has_scores': any(r['score'] is not None for r in rounds),
        'breakdown': average_breakdown(entries),
        'rounds': [{**r, 'score': _display(r['score'])} for r in rounds],
        'skills': skill_scores(entries),
        'answer_count': len(entries),
    }


def question_details(entries):
    """Rounds -> main questions -> answers (the main answer and its follow-ups), for the feedback page."""
    rounds = []
    for number, group in enumerate(group_by_main_question(entries), start=1):
        main = group[0]
        key = main.get('round_key', '')
        if not rounds or rounds[-1]['key'] != key:
            rounds.append({'key': key, 'name': main.get('round_name') or 'Interview', 'questions': []})
        rounds[-1]['questions'].append({
            'number': number,
            'score': _display(question_score(group)),
            'star': combine_star(group),
            'answers': [{
                'question': e.get('question', ''),
                'follow_up_number': e.get('follow_up_number', 0),
                'answer': e.get('transcript') or e.get('response') or '',
                'has_audio': bool(e.get('audio')),
                'hint_penalty': HINT_PENALTY if e.get('hint_used') else 0,
                'score': _display(entry_score(e)),
                'feedback': re.sub(r'^Feedback:\s*|\s*Score:\s*\d+\.?\d*\s*%?\.?\s*$', '', e.get('feedback', '')),
                'strengths': e.get('strengths') or [],
                'improvements': e.get('improvements') or [],
                'skills': e.get('skills') or [],
                'coding': e.get('coding'),
            } for e in group],
        })
    return rounds


def _unique(items, limit):
    return list(dict.fromkeys(i for i in items if i))[:limit]


def simple_summary(report, entries):
    """Summary built from the scores alone, used when Gemini isn't called or fails."""
    if report['verdict'] == 'not_enough':
        text = f"There isn't enough to give a verdict yet. {report['verdict_reason']}"
    else:
        scored = sorted((r for r in report['rounds'] if r['assessed'] and r['score'] is not None),
                        key=lambda r: r['score'])
        text = f"The result is {report['verdict_label']}. {report['verdict_reason']}"
        if len(scored) > 1:
            text += (f" The strongest round was {scored[-1]['name']} ({scored[-1]['score']}%) and the "
                     f"weakest was {scored[0]['name']} ({scored[0]['score']}%).")
    graded = [e for e in entries if entry_score(e) is not None]
    best = sorted(graded, key=entry_score, reverse=True)
    improvements = _unique((i for e in reversed(best) for i in e.get('improvements') or []), 3)
    weakest = sorted(report['skills'], key=lambda s: s['score'])[:2]
    plan = [f"Practise {s['name']}: it scored {s['score']}/10 in this interview." for s in weakest]
    plan.append('Finish a full interview so every round is assessed.' if report['verdict'] == 'not_enough'
                else 'Repeat this interview type and compare your round scores.')
    return {'text': text, 'strengths': _unique((s for e in best for s in e.get('strengths') or []), 3),
            'improvements': improvements, 'practice_plan': plan, 'source': 'scores'}
