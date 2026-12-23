"""Round templates for IT interviews.

An interview is a list of rounds, like a real interview loop at an IT company:
introduction, warm-up, core technical questions, problem solving, behavioural
questions and a closing question. This module only holds the structure; the
questions themselves come from Gemini (see api.generate_interview_plan), except
for the fixed opening and closing questions.
"""
from dataclasses import dataclass

ROLE_TRACKS = {
    'frontend': 'Frontend',
    'backend': 'Backend',
    'fullstack': 'Full-stack',
    'data_ml': 'Data / ML',
    'devops': 'DevOps / Cloud',
    'qa': 'QA / Testing',
    'mobile': 'Mobile',
}

LEVELS = {
    'fresher': 'Fresher / Intern',
    'junior': 'Junior (1-3 yrs)',
    'mid': 'Mid (3-6 yrs)',
    'senior': 'Senior (6+ yrs)',
}

INTERVIEW_TYPES = {
    'technical': 'Technical',
    'behavioral': 'Behavioural / HR',
    'system_design': 'System design',
    'full_loop': 'Full loop',
}

INTERVIEWERS = {
    'priya': 'Priya',
    'aarav': 'Aarav',
}

LENGTHS = {
    'quick': 'Quick',
    'standard': 'Standard',
    'extended': 'Extended',
}
DEFAULT_LENGTH = 'standard'     # also for interviews started before there was a choice

# What the interviewer expects at each level; goes into the grading prompt.
LEVEL_EXPECTATIONS = {
    'fresher': 'solid basics, clear thinking and willingness to learn; little or no work experience',
    'junior': 'working knowledge of the core tools and small features delivered with some guidance',
    'mid': 'independent delivery, good depth, and reasons for technical choices',
    'senior': 'deep knowledge, trade-offs, system-level thinking, ownership and leading others',
}

# Optional difficulty override from the setup form ('' = based on level).
DIFFICULTY_CHOICES = {'': 'Based on my level', 'Beginner': 'Beginner',
                      'Intermediate': 'Intermediate', 'Advanced': 'Advanced'}

DIFFICULTY_STEPS = ('easy', 'medium', 'hard')
LEVEL_OFFSET = {'fresher': -1, 'junior': 0, 'mid': 1, 'senior': 1}
DIFFICULTY_OFFSET = {'Beginner': -1, 'Intermediate': 0, 'Advanced': 1}

# System design rounds only make sense from mid level up.
SYSTEM_DESIGN_LEVELS = {'mid', 'senior'}

OPENING_QUESTION = "Tell me about yourself and your background for this {role} role."
CLOSING_QUESTION = "Do you have any questions for us?"


@dataclass(frozen=True)
class Round:
    key: str
    name: str
    purpose: str            # what the round is for; goes into the prompt
    competencies: tuple     # skills this round tests
    count: int              # number of questions
    difficulty: str         # base difficulty: easy / medium / hard
    time_limit: int         # seconds allowed per answer
    fixed: str = ''         # 'opening' or 'closing' for questions that don't come from Gemini


def _r(key, name, purpose, competencies, count, difficulty, time_limit, fixed=''):
    return Round(key, name, purpose, tuple(competencies), count, difficulty, time_limit, fixed)


INTRO = _r('intro', 'Introduction', 'Candidate introduces themselves.',
           ['communication'], 1, 'easy', 90, fixed='opening')
CLOSING = _r('closing', 'Closing', 'Candidate asks the interviewer questions.',
             ['curiosity', 'communication'], 1, 'easy', 90, fixed='closing')

# Has count 0 in the templates: it is only asked with the counts of CODING_COUNTS.
CODING = _r('coding', 'Coding', 'One programming task, solved in a code editor and checked with tests.',
            ['correctness', 'edge cases', 'code quality', 'complexity'], 0, 'medium', 20 * 60)

TEMPLATES = {
    'technical': [
        INTRO,
        _r('warmup', 'Warm-up', 'A short, friendly question about fundamentals or a recent project.',
           ['communication', 'fundamentals'], 1, 'easy', 120),
        _r('core', 'Core technical', 'Conceptual and practical questions on the core skills of the role.',
           ['technical depth', 'accuracy'], 4, 'medium', 180),
        _r('problem', 'Problem solving', 'A practical problem or debugging scenario to reason through out loud.',
           ['problem solving', 'trade-offs'], 2, 'medium', 300),
        CODING,
        CLOSING,
    ],
    'behavioral': [
        INTRO,
        _r('background', 'Background', 'Questions about the candidate\'s career, projects and motivation.',
           ['communication', 'motivation'], 2, 'easy', 150),
        _r('star', 'Behavioural (STAR)', 'Past-experience questions that ask for a specific situation '
           '("Tell me about a time..."), answered with Situation, Task, Action, Result.',
           ['ownership', 'teamwork', 'conflict handling'], 4, 'medium', 150),
        _r('situational', 'Situational', 'Hypothetical workplace situations ("What would you do if...").',
           ['judgement', 'communication'], 2, 'medium', 150),
        CLOSING,
    ],
    'system_design': [
        INTRO,
        _r('requirements', 'Requirements', 'Present one system to design and ask the candidate to clarify '
           'functional and non-functional requirements.',
           ['requirements gathering', 'communication'], 1, 'medium', 300),
        _r('high_level', 'High-level design', 'Components, APIs and data model for that same system.',
           ['architecture', 'API design', 'data modelling'], 2, 'medium', 300),
        _r('deep_dive', 'Deep dive and scaling', 'Scaling, caching, bottlenecks and failure handling for that system.',
           ['scalability', 'reliability'], 2, 'hard', 300),
        _r('tradeoffs', 'Trade-offs', 'Trade-offs and alternatives in the candidate\'s design.',
           ['trade-offs', 'judgement'], 1, 'hard', 300),
        CLOSING,
    ],
    'full_loop': [
        INTRO,
        _r('warmup', 'Warm-up', 'A short, friendly question about fundamentals or a recent project.',
           ['communication', 'fundamentals'], 1, 'easy', 120),
        _r('core', 'Core technical', 'Conceptual and practical questions on the core skills of the role.',
           ['technical depth', 'accuracy'], 3, 'medium', 180),
        _r('problem', 'Problem solving', 'A practical problem or debugging scenario to reason through out loud.',
           ['problem solving', 'trade-offs'], 2, 'medium', 300),
        CODING,
        _r('behavioral', 'Behavioural', 'Past-experience questions ("Tell me about a time...") answered with STAR.',
           ['ownership', 'teamwork'], 2, 'medium', 150),
        CLOSING,
    ],
}

# Questions per round when the length is not standard (the templates above hold the standard counts).
# A round that is not listed is left out.
ROUND_COUNTS = {
    'technical': {
        'quick': {'intro': 1, 'core': 2, 'problem': 1, 'closing': 1},
        'extended': {'intro': 1, 'warmup': 1, 'core': 6, 'problem': 4, 'closing': 1},
    },
    'behavioral': {
        'quick': {'intro': 1, 'background': 1, 'star': 1, 'situational': 1, 'closing': 1},
        'extended': {'intro': 1, 'background': 3, 'star': 6, 'situational': 3, 'closing': 1},
    },
    'system_design': {
        'quick': {'intro': 1, 'requirements': 1, 'high_level': 1, 'deep_dive': 1, 'closing': 1},
        'extended': {'intro': 1, 'requirements': 2, 'high_level': 3, 'deep_dive': 3, 'tradeoffs': 2, 'closing': 1},
    },
    'full_loop': {
        'quick': {'intro': 1, 'core': 1, 'problem': 1, 'behavioral': 1, 'closing': 1},
        'extended': {'intro': 1, 'warmup': 1, 'core': 4, 'problem': 3, 'behavioral': 4, 'closing': 1},
    },
}

# Interviews with a coding round. It takes the place of some other questions, also in a standard interview.
CODING_TRACKS = {'frontend', 'backend', 'fullstack', 'data_ml', 'qa', 'mobile'}
CODING_COUNTS = {
    'technical': {
        'standard': {'intro': 1, 'warmup': 1, 'core': 3, 'problem': 1, 'coding': 1, 'closing': 1},
        'extended': {'intro': 1, 'warmup': 1, 'core': 6, 'problem': 2, 'coding': 1, 'closing': 1},
    },
    'full_loop': {
        'standard': {'intro': 1, 'warmup': 1, 'core': 2, 'problem': 1, 'coding': 1, 'behavioral': 2, 'closing': 1},
        'extended': {'intro': 1, 'warmup': 1, 'core': 4, 'problem': 1, 'coding': 1, 'behavioral': 4, 'closing': 1},
    },
}

# Used when Gemini fails or returns too few usable questions for a round.
FALLBACK_QUESTIONS = {
    'warmup': ["Walk me through a recent project you worked on as a {role}. What was your part in it?"],
    'core': ["What are the most important concepts every {role} should understand, and why?",
             "How do you make sure the code you write as a {role} is maintainable?",
             "Explain a tool or technology you use daily as a {role} and when you would not use it.",
             "How do you test your work as a {role} before it goes to production?",
             "Which common mistakes do beginners make in this field, and how do you avoid them?",
             "How do you review someone else's code, and what do you look for first?"],
    'problem': ["A feature you built is suddenly slow in production. How would you find the cause?",
                "Describe how you would break down a large, unclear task into smaller steps.",
                "Users report an error that you cannot reproduce on your machine. What do you do?",
                "You have to replace an old part of a live system without stopping it. How would you plan that?"],
    'background': ["Why did you choose to work as a {role}?",
                   "Which project are you most proud of, and why?",
                   "What kind of team and work environment brings out your best?"],
    'star': ["Tell me about a time you disagreed with a teammate. What did you do?",
             "Tell me about a time you made a mistake at work or in a project. How did you handle it?",
             "Tell me about a time you had to deliver under a tight deadline.",
             "Tell me about a time you took ownership of a problem nobody else was handling.",
             "Tell me about a time you received critical feedback. How did you respond?",
             "Tell me about a time your priorities changed suddenly in the middle of a project."],
    'situational': ["What would you do if you realised you would miss a deadline?",
                    "What would you do if a senior colleague asked you to skip testing to ship faster?",
                    "What would you do if two managers gave you conflicting instructions?"],
    'behavioral': ["Tell me about a time you had to learn something new quickly.",
                   "Tell me about a time you helped a teammate who was stuck.",
                   "Tell me about a time you had to convince others to accept your idea.",
                   "Tell me about a time a project failed or was cancelled. What did you take from it?"],
    'requirements': ["Let's design a URL shortener. What questions would you ask to clarify the requirements?",
                     "How many users and requests would you plan for, and how does that shape the URL shortener?"],
    'high_level': ["What are the main components of your URL shortener, and how do they talk to each other?",
                   "What would the database schema and the main APIs look like?",
                   "How would you generate short codes that are unique and hard to guess?"],
    'deep_dive': ["How would your design handle 10 times more traffic?",
                  "What happens in your design if the database goes down?",
                  "Where would you add caching, and how would you keep the cached data correct?"],
    'tradeoffs': ["What are the main trade-offs in your design, and what would you change with more time?",
                  "Would you choose an SQL or a NoSQL database here, and what would you give up?"],
}


def plan_rounds(interview_type, level, difficulty='', length=DEFAULT_LENGTH, role_track=''):
    """Return (rounds, note) for an interview type, level and length, with difficulty adjusted.
    There is a coding round only when the role track has one.

    System design for fresher or junior candidates falls back to a technical interview,
    and `note` explains why (empty string otherwise)."""
    note = ''
    if interview_type == 'system_design' and level not in SYSTEM_DESIGN_LEVELS:
        interview_type = 'technical'
        note = ('System design rounds are for mid and senior levels, '
                'so this is a technical interview instead.')
    offset = DIFFICULTY_OFFSET.get(difficulty, LEVEL_OFFSET.get(level, 0))
    counts = ROUND_COUNTS[interview_type].get(length)      # None = the standard counts
    if role_track in CODING_TRACKS:
        counts = CODING_COUNTS.get(interview_type, {}).get(length, counts)
    rounds = []
    for r in TEMPLATES[interview_type]:
        count = r.count if counts is None else counts.get(r.key, 0)
        if not count:
            continue
        if r.fixed:
            rounds.append(r)
            continue
        step = DIFFICULTY_STEPS.index(r.difficulty) + offset
        step = max(0, min(len(DIFFICULTY_STEPS) - 1, step))
        rounds.append(Round(r.key, r.name, r.purpose, r.competencies, count,
                            DIFFICULTY_STEPS[step], r.time_limit, r.fixed))
    return rounds, note


def max_minutes(time_limits):
    """Answer time for all main questions together, in whole minutes (rounded up)."""
    return -(-sum(time_limits) // 60)


def length_options():
    """Questions, minutes and follow-ups per length and interview type, for the setup form.
    Each type has the numbers for role tracks without and with coding."""
    def numbers(interview_type, length, role_track):
        rounds, _ = plan_rounds(interview_type, 'senior', length=length, role_track=role_track)
        return {'questions': sum(r.count for r in rounds),
                'minutes': max_minutes(r.count * r.time_limit for r in rounds),
                'coding': any(r.key == 'coding' for r in rounds)}

    options = {}
    for length, name in LENGTHS.items():
        by_type = {interview_type: {'plain': numbers(interview_type, length, ''),
                                    'coding': numbers(interview_type, length, 'backend')}
                   for interview_type in INTERVIEW_TYPES}
        options[length] = {'name': name, 'follow_ups': MAX_FOLLOW_UPS[length], 'types': by_type}
    return options


def fixed_question(round_, role):
    if round_.fixed == 'opening':
        return OPENING_QUESTION.format(role=role)
    return CLOSING_QUESTION


def fallback_questions(round_key, role):
    return [q.format(role=role) for q in FALLBACK_QUESTIONS.get(round_key, [])]


def plan_item(round_, question, index_in_round):
    """One question of the interview, as stored in the session."""
    return {
        'round_key': round_.key,
        'round_name': round_.name,
        'competencies': list(round_.competencies),
        'difficulty': round_.difficulty,
        'time_limit': round_.time_limit,
        'question': question,
        'index_in_round': index_in_round,
        'round_size': round_.count,
    }


# Follow-up questions: the interviewer may probe an answer, like a real interviewer.
MAX_FOLLOW_UPS_PER_QUESTION = 2
MAX_FOLLOW_UPS = {'quick': 2, 'standard': 5, 'extended': 8}     # per interview
FOLLOW_UP_TIME_LIMIT = 120
NO_FOLLOW_UP_ROUNDS = {'intro', 'closing'}

# One hint per main question, only when the candidate asks (the points it costs are in scoring.py).
NO_HINT_ROUNDS = {'intro', 'closing'}

# Rounds whose answers are checked for Situation, Task, Action and Result.
STAR_ROUNDS = {'star', 'behavioral'}

ROUND_PURPOSES = {r.key: r.purpose for template in TEMPLATES.values() for r in template}


def follow_up_allowed(round_key, number_in_thread, total_so_far, length=DEFAULT_LENGTH):
    """Whether the interviewer may ask (another) follow-up after this answer."""
    return (round_key not in NO_FOLLOW_UP_ROUNDS
            and number_in_thread < MAX_FOLLOW_UPS_PER_QUESTION
            and total_so_far < MAX_FOLLOW_UPS.get(length, MAX_FOLLOW_UPS[DEFAULT_LENGTH]))


def hint_allowed(round_key):
    return round_key not in NO_HINT_ROUNDS


def interviewer_info(key):
    """The interviewer's key and name; anything unknown becomes Priya."""
    key = key if key in INTERVIEWERS else 'priya'
    return {'key': key, 'name': INTERVIEWERS[key]}


def follow_up_time_limit(round_time_limit):
    return min(round_time_limit, FOLLOW_UP_TIME_LIMIT)
