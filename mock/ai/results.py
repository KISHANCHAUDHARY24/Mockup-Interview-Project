"""The result of one graded answer: its shape, and how a Gemini reply is read safely."""
import json
import re

from mock.ai.plan_generation import too_similar
from mock.ai.text import clean
from mock.interviews.scoring import CRITERIA, STAR_LEVELS, STAR_PARTS

FOLLOW_UP_MAX_WORDS = 35


def make_result(feedback, score, breakdown=None, strengths=None, improvements=None, follow_up='', follow_up_reason='',
            skills=None, star=None):
    """Build the evaluation result. `feedback` always ends with 'Score: X.X%.' so it can be parsed."""
    score = round(max(0.0, min(100.0, float(score))), 1)
    feedback = re.sub(r'\s*Score:\s*\d+\.?\d*\s*%?\.?\s*$', '', feedback.strip(), flags=re.IGNORECASE)
    if not feedback.lower().startswith('feedback:'):
        feedback = f"Feedback: {feedback}"
    return {
        'feedback': f"{feedback.rstrip('.')}. Score: {score}%.",
        'score': score,
        'breakdown': breakdown or {c: round(score / 10, 1) for c in CRITERIA},
        'strengths': strengths or [],
        'improvements': improvements or [],
        'follow_up': follow_up,
        'follow_up_reason': follow_up_reason,
        'skills': skills or [],
        'star': star,
        'graded': True,
    }


def ungraded_result():
    """Result for an answer Gemini could not grade: it has no score and is left out of all averages."""
    return {'feedback': 'Feedback: This answer could not be graded because of a technical problem.',
            'score': None, 'breakdown': {}, 'strengths': [], 'improvements': [],
            'follow_up': '', 'follow_up_reason': '', 'skills': [], 'star': None, 'graded': False}


def no_answer_result(feedback, improvement, context=None):
    """Zero score for a missing or nonsense answer, without calling Gemini."""
    context = context or {}
    skills = [{'name': name, 'score': 0.0, 'reason': 'No usable answer.'}
              for name in context.get('competencies') or []]
    star = {**{part: 'missing' for part in STAR_PARTS}, 'tip': ''} if context.get('check_star') else None
    return make_result(feedback, 0.0, {c: 0.0 for c in CRITERIA}, [], [improvement], skills=skills, star=star)


def _parse_skills(items, competencies):
    """Keep one clamped rating per skill of this round; ignore anything else Gemini returns."""
    allowed = {name.lower(): name for name in competencies}
    skills = {}
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        name = allowed.get(str(item.get('name', '')).strip().lower())
        try:
            score = float(item.get('score'))
        except (TypeError, ValueError):
            continue
        if name and name not in skills and score == score:   # score != score only for NaN
            skills[name] = {'name': name, 'score': round(max(0.0, min(10.0, score)), 1),
                            'reason': clean(item.get('reason'), 200)}
    return [skills[name] for name in competencies if name in skills]


def _parse_star(value):
    if not isinstance(value, dict):
        return None
    star = {}
    for part in STAR_PARTS:
        level = str(value.get(part, '')).strip().lower()
        star[part] = level if level in STAR_LEVELS else 'missing'
    star['tip'] = clean(value.get('tip'), 250)
    return star


def parse_evaluation(raw_text, competencies=(), check_star=False):
    """Parse Gemini's JSON evaluation. Falls back to reading 'Score: X%' from plain text;
    a reply with no score at all counts as not graded."""
    try:
        data = json.loads(raw_text)
        breakdown = {}
        for c in CRITERIA:
            value = float(data.get(c, 0))
            breakdown[c] = round(max(0.0, min(10.0, value)), 1)
        score = data.get('score')
        if score is None:
            score = sum(breakdown.values()) * 2  # five criteria out of 10 -> out of 100
        return make_result(
            str(data.get('feedback', '')).strip() or 'No feedback text returned',
            score,
            breakdown,
            [str(s).strip() for s in data.get('strengths', []) if str(s).strip()][:5],
            [str(s).strip() for s in data.get('improvements', []) if str(s).strip()][:5],
            str(data.get('follow_up') or '').strip(),
            clean(data.get('follow_up_reason') or '', 200),
            skills=_parse_skills(data.get('skills'), competencies),
            star=_parse_star(data.get('star')) if check_star else None,
        )
    except (ValueError, TypeError, AttributeError):
        match = re.search(r'Score:\s*(\d+\.?\d*)\s*%?', raw_text or '', re.IGNORECASE)
        if not match:
            return ungraded_result()
        return make_result(raw_text, float(match.group(1)))


def clean_follow_up(follow_up, asked):
    """Return the follow-up question if it is usable, else ''. `asked` = questions already asked in this thread."""
    follow_up = re.sub(r'\s+', ' ', str(follow_up or '')).strip().strip('"')
    if not follow_up or len(follow_up.split()) > FOLLOW_UP_MAX_WORDS:
        return ''
    if too_similar(follow_up, asked):
        return ''
    return follow_up
