"""Turns a CV summary and a job advert into rules for the interview questions.

About half of the questions are about the CV, as in a real interview. Each of those carries the
CV topic it is about, so the report can show which parts of the CV the candidate explained well.
"""
import re

from . import profile as cv_profile

NO_TOPIC = 'none'
# These rounds are all about one system to design, so none of their questions checks the CV.
SYSTEM_DESIGN_ROUNDS = {'requirements', 'high_level', 'deep_dive', 'tradeoffs'}

# Used when Gemini gives too few questions about the CV.
WORK_FALLBACKS = (
    'Your CV mentions {topic}. What did you do there yourself, and what was the hardest part?',
    'Let\'s talk about {topic} from your CV. Which decision there was yours, and why did you choose it?',
    'Tell me more about {topic} on your CV. What problem did you solve, and what was the result?',
    'Think back to {topic} on your CV. What would you do differently today, and why?',
)
SKILL_FALLBACKS = (
    'Your CV lists {topic}. Where did you use it, and what did you do with it yourself?',
    'You name {topic} on your CV. What is one problem you had with it, and how did you solve it?',
    'Your CV shows {topic}. When would you not choose it, and what would you use instead?',
    'You have {topic} on your CV. How would you explain it to a new team member, with an example?',
)
# Words in a job advert that look like a technology: Kubernetes, AWS, C++, Node.js, OAuth2
_NAME = re.compile(r'(?<![\w.])(?=[\w.+#/-]*[A-Z])[A-Za-z][\w+#/-]*(?:\.[A-Za-z]\w*)*')


class Background:
    def __init__(self, cv, job_advert=''):
        self.cv = cv
        self.topics = cv_profile.topics(cv)
        self.advert = cv_profile.clean_text(job_advert, cv_profile.MAX_JOB_ADVERT)

    def __bool__(self):
        return bool(self.topics or self.advert)

    def not_on_cv(self):
        """Names in the advert that the CV does not have. It is only a hint for Gemini, which knows better
        which of them are skills, so a few ordinary words in the list do no harm."""
        if not self.topics:
            return []
        cv = {w.casefold() for lines in self.cv.values() for line in lines for w in _NAME.findall(line)}
        names = {w.casefold(): w for w in _NAME.findall(self.advert) if len(w) > 1}
        return [w for key, w in names.items() if key not in cv][:40]

    def shares(self, rounds):
        """How many questions of each round are about the CV: every second one, starting with the first."""
        shares, position, left = {}, 0, 2 * len(self.topics)
        for r in rounds:
            shares[r.key] = 0
            if r.key in SYSTEM_DESIGN_ROUNDS:
                continue
            for _ in range(r.count):
                if position % 2 == 0 and left:
                    shares[r.key] += 1
                    left -= 1
                position += 1
        return shares

    def rules(self):
        text = ''
        if self.topics:
            text += (
                "- For a question about the CV, set cv_topic to the one skill, project or job it is about. Name it in "
                "the question and ask what the candidate personally did, how it works, or why they chose it, so that "
                "somebody who only wrote it on the CV could not answer well. Use a different cv_topic each time and "
                "prefer those that matter for the role. Never add facts that the CV does not state.\n"
                f"- For every other question set cv_topic to \"{NO_TOPIC}\" and do not mention the CV.\n"
                "- In system design rounds do not ask about the CV; only pick a system close to the candidate's "
                "projects.\n")
        if self.advert:
            text += (
                "- The questions that are not about the CV focus on skills the job advert asks for, one skill each. "
                "Set job_skill to that skill, copied word for word from the advert, or leave it empty if the question "
                "is not about one.\n")
            missing = self.not_on_cv()
            if missing:
                text += (
                    "- An interviewer wants to know about the gaps, so choose job_skill from the skills that are in "
                    "the advert but NOT on the CV. They are among these words (ignore words that are not skills): "
                    f"{', '.join(missing)}. Only when all of them are used, choose a skill that is on the CV.\n")
        return text

    def details(self):
        text = ''
        if self.topics:
            lines = [f"{key.capitalize()}: {('; ' if key != 'skills' else ', ').join(self.cv[key])}"
                     for key in ('skills', 'projects', 'experience', 'education') if self.cv[key]]
            text += '<<<CV\n' + '\n'.join(lines) + '\nCV>>>\n'
        if self.advert:
            text += f'<<<JOB ADVERT\n{self.advert}\nJOB ADVERT>>>\n'
        return text

    def add_to_schema(self, item):
        if self.topics:
            item['properties']['cv_topic'] = {'type': 'STRING', 'enum': [NO_TOPIC, *self.topics]}
            item['required'].append('cv_topic')
        if self.advert:
            item['properties']['job_skill'] = {'type': 'STRING'}

    def tags(self, item):
        """What a generated question is about: {'cv_topic': ...}, {'job_skill': ...} or {}. Only topics that
        are really on the CV, and skills that are really in the advert, are kept."""
        wanted = str(item.get('cv_topic') or '').strip().casefold()
        topic = next((t for t in self.topics if t.casefold() == wanted), None)
        if topic:
            return {'cv_topic': topic}
        skill = re.sub(r'\s+', ' ', str(item.get('job_skill') or '')).strip()
        advert = re.sub(r'\s+', ' ', self.advert).casefold()
        return {'job_skill': skill} if skill and len(skill) <= 60 and skill.casefold() in advert else {}

    def fallback(self, used_topics):
        """(question, tags) about a topic that has no question yet, or None."""
        topic = next((t for t in self.topics if t not in used_topics), None)
        if not topic:
            return None
        templates = SKILL_FALLBACKS if topic in self.cv['skills'] else WORK_FALLBACKS
        return templates[len(used_topics) % len(templates)].format(topic=topic), {'cv_topic': topic}
