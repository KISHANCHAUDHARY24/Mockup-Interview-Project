"""Grades the answer of the coding round: test results plus a review by Gemini. Never runs the code."""
import logging
import re

from mock.ai.evaluation import evaluate_response
from mock.ai.results import no_answer_result, ungraded_result
from mock.coding import problems
from mock.interviews.scoring import coding_score

logger = logging.getLogger(__name__)


def read_test_results(value, problem):
    """The browser's test results as a list of booleans, or None when the tests did not run.

    The browser sends one character per test, such as '1101'. The number of tests comes from our own
    problem, so an impossible result can't get in: anything of another form counts as not run."""
    if not re.fullmatch(r'[01]+', value or '', re.ASCII) or len(value) != len(problem.tests):
        return None
    return [c == '1' for c in value]


def grade_code(question, code, language, problem, results, context=None):
    """Grade a coding answer with the usual single call and mix the review with the tests (scoring.coding_score).
    Returns the same kind of result as evaluate_response plus `coding`, the details for the report."""
    context = context or {}
    total = len(problem.tests)
    passed = None if results is None else sum(results)
    review = None
    complexity = {'time': '', 'space': ''}
    if problems.is_unchanged(problem, language, code):
        passed = None if results is None else 0
        result = no_answer_result('Feedback: No code was written.',
                                  'Write down a simple solution first, even if it is slow.', context)
    else:
        try:
            result = evaluate_response(question, code, context={
                **context, 'coding': {'problem': problem, 'language': language, 'results': results}})
        except Exception as e:
            logger.error("Failed to review code: %s", e)
            result = ungraded_result()
        review = result['score']
        complexity = result.pop('complexity', complexity)
        score = coding_score(passed, total, review)
        if review is None and score is not None:
            result.update(graded=True, feedback='Feedback: The code could not be reviewed because of a technical '
                                                'problem, so this score comes only from the tests')
        if score is not None:
            result['score'] = round(score, 1)
            text = re.sub(r'\s*Score:\s*[\d.]+%\.?\s*$', '', result['feedback'])
            result['feedback'] = f"{text.rstrip('.')}. Score: {result['score']}%."
    result['coding'] = {
        'problem': problem.id, 'title': problem.title, 'description': problem.description,
        'language': problems.LANGUAGES[language], 'passed': passed, 'total': total,
        'review_score': review, 'complexity': complexity,
    }
    return result
