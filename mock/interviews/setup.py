"""The setup form: checks what was sent and lists the choices."""
from cv import profile as cv_profile
from mock.interviews import plans

INDUSTRY_LABELS = {'Tech': 'Information Technology', 'Finance': 'Finance', 'Healthcare': 'Healthcare',
                   'Other': 'Other'}
INDUSTRIES = set(INDUSTRY_LABELS)


def validate_setup(post):
    """Server-side validation of the setup form. Returns (data, errors)."""
    data = {
        'job_role': post.get('jobRole', '').strip(),
        'role_track': post.get('roleTrack', '').strip(),
        'industry': post.get('industry', '').strip(),
        'experience_level': post.get('experienceLevel', '').strip(),
        'interview_type': post.get('interviewType', '').strip(),
        'specific_skills': post.get('specificSkills', '').strip(),
        'company_name': post.get('companyName', '').strip(),
        'difficulty': post.get('difficultyLevel', '').strip(),
        'interviewer': post.get('interviewer', '').strip() or 'priya',
        'length': post.get('interviewLength', '').strip() or plans.DEFAULT_LENGTH,
        'additional_notes': post.get('additionalNotes', '').strip(),
        'cv': cv_profile.from_form(post),
        'job_advert': post.get('jobAdvert', '').strip()[:cv_profile.MAX_JOB_ADVERT],
    }
    errors = []
    if not data['job_role'] or len(data['job_role']) > 100:
        errors.append('Job role is required (max 100 characters).')
    if data['role_track'] not in plans.ROLE_TRACKS:
        errors.append('Please select a valid role track.')
    if data['industry'] not in INDUSTRIES:
        errors.append('Please select a valid industry.')
    if data['experience_level'] not in plans.LEVELS:
        errors.append('Please select a valid experience level.')
    if data['interview_type'] not in plans.INTERVIEW_TYPES:
        errors.append('Please select a valid interview type.')
    if data['difficulty'] not in plans.DIFFICULTY_CHOICES:
        errors.append('Please select a valid difficulty.')
    if data['interviewer'] not in plans.INTERVIEWERS:
        errors.append('Please choose a valid interviewer.')
    if data['length'] not in plans.LENGTHS:
        errors.append('Please choose a valid interview length.')
    if len(data['specific_skills']) > 200 or len(data['company_name']) > 100:
        errors.append('Topic (max 200) or company name (max 100) is too long.')
    if len(data['additional_notes']) > 1000:
        errors.append('Additional notes must be under 1000 characters.')
    return data, errors


def setup_form_context(form_data=None):
    form_data = form_data or {}
    lengths = plans.length_options()
    chosen = form_data.get('length')
    return {
        'form_data': form_data,
        'lengths': lengths,
        'chosen_length': chosen if chosen in lengths else plans.DEFAULT_LENGTH,
        # For the numbers on the length choices, which change with the interview type.
        'length_data': {'lengths': lengths, 'system_design_levels': sorted(plans.SYSTEM_DESIGN_LEVELS),
                        'coding_tracks': sorted(plans.CODING_TRACKS)},
        'role_tracks': plans.ROLE_TRACKS,
        'levels': plans.LEVELS,
        'interview_types': plans.INTERVIEW_TYPES,
        'difficulties': plans.DIFFICULTY_CHOICES,
        'interviewers': plans.INTERVIEWERS,
        'industries': INDUSTRY_LABELS,
    }
