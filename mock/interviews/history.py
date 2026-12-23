"""Saves a finished interview for the profile page."""
import logging

from mock.interviews import scoring
from mock.models import InterviewSession

logger = logging.getLogger(__name__)


def _coding_text(coding):
    if not coding:
        return ''
    tests = 'not run' if coding['passed'] is None else f"{coding['passed']} of {coding['total']} passed"
    time_needed, space = coding['complexity']['time'], coding['complexity']['space']
    return (f"Language: {coding['language']}\nTests: {tests}\n"
            + (f"Complexity: time {time_needed}, space {space}\n" if time_needed and space else ''))


def _feedback_text(report, feedback_data):
    """Plain-text version of the report, saved with the interview."""
    text = (f"Interview length: {report['length']}\n"
            f"Overall Performance Score: {report['overall_score']}%\n"
            f"Average Question Score: {report['average_score']}%\nVerdict: {report['verdict_label']}\n")
    for item in feedback_data:
        label = f"Follow-up {item.get('follow_up_number')}: " if item.get('is_follow_up') else ''
        text += (f"Question: {label}{item['question']}\n"
                 f"Your Response: {item.get('transcript') or item['response']}\n"
                 + _coding_text(item.get('coding'))
                 + f"Feedback: {item['feedback']}\n"
                 + (f"Hint used (-{scoring.HINT_PENALTY})\n" if item.get('hint_used') else '')
                 + f"Audio: {item['audio'] or 'None'}\n\n")
    return text


def save_interview(request, report, feedback_data, user=None):
    """Create this interview's InterviewSession row, or update it if it was already saved."""
    user = user or request.user
    interview_data = request.session.get('interview_data', {})
    values = {
        'job_role': interview_data.get('job_role', '')[:100],
        'interview_type': (interview_data.get('interview_type_label')
                           or interview_data.get('interview_type', 'Unknown')),
        'overall_score': report['overall_score'],
        'average_score': report['average_score'],
        'feedback_text': _feedback_text(report, feedback_data),
        'question_data': feedback_data,
        'verdict': report['verdict'],
        'report': report,
    }
    try:
        saved_id = request.session.get('saved_interview_id')
        if saved_id:
            InterviewSession.objects.filter(id=saved_id, user=user).update(**values)
        else:
            request.session['saved_interview_id'] = InterviewSession.objects.create(user=user, **values).id
        return True
    except Exception:
        logger.exception("An interview could not be saved")
        return False
