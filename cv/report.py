"""The CV part of the feedback report. It uses the scores the answers already have, so there is no
extra Gemini call and the same answers always give the same result."""
from mock.interviews import scoring

EXPLAINED_WELL = 70
EXPLAINED_PARTLY = 40


def _status(score):
    if score is None:
        return 'none', 'Not graded'
    if score >= EXPLAINED_WELL:
        return 'good', 'Explained well'
    if score >= EXPLAINED_PARTLY:
        return 'partly', 'Partly explained'
    return 'weak', 'Not shown yet'


def _results(names_and_groups):
    groups = {}
    for name, group in names_and_groups:
        groups.setdefault(name, []).append(scoring.question_score(group))
    results = []
    for name, scores in groups.items():
        graded = [s for s in scores if s is not None]
        score = sum(graded) / len(graded) if graded else None
        key, label = _status(score)
        results.append({'name': name, 'score': None if score is None else round(score, 1),
                        'status': key, 'label': label})
    return results


def build_section(plan, entries, topics):
    """{'cv': [...], 'job': [...], 'not_asked': [...]} or None if no CV or job advert was used."""
    plan = plan or []
    answered = [(plan[group[0]['plan_index']], group) for group in scoring.group_by_main_question(entries)
                if (group[0].get('plan_index') or 0) < len(plan)]
    cv = _results((item['cv_topic'], group) for item, group in answered if item.get('cv_topic'))
    job = _results((item['job_skill'], group) for item, group in answered if item.get('job_skill'))
    if not topics and not job:
        return None
    asked = {result['name'] for result in cv}
    return {'cv': cv, 'job': job, 'not_asked': [t for t in topics or [] if t not in asked]}
