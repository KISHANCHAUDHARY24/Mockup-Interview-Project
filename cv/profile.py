"""The short summary of a CV that the interview works with.

It is a dict of lists: skills, projects, experience and education. The candidate checks it on the
setup form and sends it with the form, so the CV itself is never stored.
"""
import re

LIMITS = {'skills': (30, 60), 'projects': (8, 250), 'experience': (8, 250), 'education': (4, 150)}  # items, length
FORM_FIELDS = {'skills': 'cvSkills', 'projects': 'cvProjects', 'experience': 'cvExperience',
               'education': 'cvEducation'}
MAX_CV_TEXT = 20_000
MAX_JOB_ADVERT = 6000
MAX_TOPIC = 80

_EMAIL = re.compile(r'[\w.+-]+@[\w-]+\.[\w.-]+')
_LINK = re.compile(r'(?:https?://|www\.)\S+|\b(?:linkedin|github|gitlab)\.com/\S+', re.IGNORECASE)
_PHONE = re.compile(r'\+?\(?\d[\d ().-]{7,}\d')


def _drop_phone(match):
    # Years such as "2019 - 2023" have 8 digits; phone numbers have more.
    return ' ' if len(re.sub(r'\D', '', match[0])) >= 9 else match[0]


def remove_contact_details(text):
    """Email addresses, links and phone numbers are not needed to ask questions."""
    text = _LINK.sub(' ', _EMAIL.sub(' ', text))
    return _PHONE.sub(_drop_phone, text)


def clean_text(value, limit):
    """Text from the candidate for a prompt: no contact details, and it can't close its data block."""
    text = str(value or '').replace('\r\n', '\n').replace('\0', '')
    text = remove_contact_details(re.sub(r'<{3,}|>{3,}', '', text))
    return re.sub(r'\n{3,}', '\n\n', re.sub(r'[^\S\n]+', ' ', text)).strip()[:limit]


def _clean_list(items, key):
    count, length = LIMITS[key]
    result = {}
    for item in items:
        line = re.sub(r'\s+', ' ', clean_text(item, 1000)).strip(' ,;•*-')[:length].strip()
        if line:
            result.setdefault(line.casefold(), line)
    return list(result.values())[:count]


def make(skills=(), projects=(), experience=(), education=()):
    values = {'skills': skills, 'projects': projects, 'experience': experience, 'education': education}
    return {key: _clean_list(items, key) for key, items in values.items()}


def from_form(post):
    """The summary as the candidate checked it: skills with commas, everything else one per line."""
    return make(**{key: re.split(r'[,;\n]' if key == 'skills' else r'\n', post.get(field, ''))
                   for key, field in FORM_FIELDS.items()})


def topics(profile):
    """What a question can be about: each skill, project and job, by its short name."""
    result = {}
    for key in ('projects', 'experience', 'skills'):
        for line in profile[key]:
            name = line.split(': ', 1)[0]
            if len(name) > MAX_TOPIC:
                name = name[:MAX_TOPIC].rsplit(' ', 1)[0]
            result.setdefault(name.casefold(), name)
    return list(result.values())
