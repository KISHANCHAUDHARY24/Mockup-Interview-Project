# InterviewAI: AI-Powered Mock Interview Platform

Practice job interviews with an AI interviewer. InterviewAI generates questions for your role, industry and experience level, lets you answer by **typing or speaking**, and grades every answer with **scores, strengths and improvements**. Your history and progress are saved on your profile.

**Live demo:** _add your Render link here_ (free tier: the first load can take ~30 s while the server wakes up)

![CI](https://github.com/KISHANCHAUDHARY24/Mockup-Interview-Project/actions/workflows/ci.yml/badge.svg)

---

## Features

- **Round-based interviews, like a real IT interview loop**: choose a role track (Frontend, Backend, Full-stack, Data / ML, DevOps / Cloud, QA / Testing, Mobile), a level (Fresher to Senior) and an interview type: **Technical**, **Behavioural / HR**, **System design** (mid and senior) or a **Full loop**. Each type has its own rounds, for example Introduction → Warm-up → Core technical → Problem solving → Behavioural → Closing, with a difficulty and an answer time limit per round.
- **Coding round**: Technical and Full loop interviews (Standard and Extended, every role track except DevOps) include one task with 20 minutes. There are 24 own problems: 18 for Python, JavaScript, Java, C, C++, C# and PHP, and 6 for SQL. Our server never runs the code. Python, JavaScript, PHP and SQL run in the user's browser, in a sandbox without network access. For Java, C, C++ and C#, the browser sends the code to [Compiler Explorer](https://godbolt.org), a free public service without a guarantee; if it is down, the code is still reviewed by Gemini. The score is 60% tests and 40% Gemini's code review.
- **Interview length**: Quick (5 questions, up to 2 follow-ups), Standard (8 to 10, up to 5) or Extended (12 to 14, up to 8). The setup form shows the questions and time for the chosen type, calculated from the same round templates.
- **Tailored questions**: all rounds are generated in **one batched Gemini call** (JSON schema output) from the role, level, skills, target company and difficulty. The interview always opens with "Tell me about yourself" and closes with "Do you have any questions for us?".
- **Interview from a CV**: an optional PDF or pasted text is read by Gemini (no separate NLP model), the candidate checks the result, and about half of the questions are then about their own skills and projects. A job advert adds questions about the skills it asks for. The report shows which parts of the CV were explained well. The CV itself is never stored.
- **No repeats**: questions already asked to the user are excluded, and a `difflib` similarity filter drops rephrasings.
- **Interview room like a video call**: an animated interviewer (Priya or Aarav, original SVG drawings) reads each question aloud, with round progress, a timer and an optional webcam preview. The camera is only shown to the user: it is never recorded, uploaded or analysed.
- **Voice or text answers**: live speech-to-text in the browser (Web Speech API) that the user can edit before submitting. When the browser has no live text, the recording is sent and transcribed on the server (pydub + FFmpeg + SpeechRecognition).
- **Setup check**: before the first question, an optional check of the speaker, microphone (level meter and live words) and camera, with clear help when something is blocked, missing or in use.
- **Safe to leave**: the logo, the Back button and the End button ask "End the interview?" first. For a refresh or a closed tab, the browser asks its own question.
- **Hints**: one per main question, on request, for 5 points off that answer (none in the introduction, closing and follow-ups).
- **AI follow-up questions**: like a real interviewer, the AI may probe an answer with up to 2 follow-up questions about what the candidate actually said ("Which tools did you use for that orders API?"). They come from the same Gemini call that grades the answer, so they add no extra waiting or cost. There are no follow-ups in the introduction and closing, and at most 2, 5 or 8 per interview depending on its length.
- **AI grading**: each answer is scored 0–100 with five criteria (clarity, relevance, confidence, conciseness, problem solving), written feedback, strengths and improvements, judged against what is expected at the chosen level. The same call rates the skills of the round, and behavioural answers get a STAR check (Situation, Task, Action, Result).
- **Committee-style verdict**: round scores lead to a verdict from Strong No Hire to Strong Hire. The verdict is decided by fixed rules in Python (`interviews/scoring.py`), and one Gemini call explains it.
- **Feedback report**: verdict, summary, round and skill scores, strengths, improvements, a practice plan, every question grouped by round, charts (Chart.js) and a downloadable PDF (jsPDF). It is a practice result, not a real hiring decision.
- **Profile and history**: past interviews, score trend chart, profile photo, and a "Delete my account" button that removes the account and its data at once.
- **One interview without an account**: after that a free account is needed, with no limit for now. A daily limit per account is built in but off: set `DAILY_INTERVIEW_LIMIT=3` to allow 3 a day. A report made without an account is saved when its owner logs in.
- **Accounts**: email and password, or **Google sign-in** (OpenID Connect with state, nonce and PKCE); forgot password by email with one-use links, remember me for 30 days, show password, password rules and login rate limiting.

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | Django templates, HTML, CSS, vanilla JavaScript, Chart.js, jsPDF |
| Backend | Python, Django 5.2 (MVT) |
| AI | Google Gemini (`google-genai` SDK) with structured JSON output |
| Speech and camera | Web Speech API, MediaRecorder, getUserMedia, pydub, FFmpeg, SpeechRecognition |
| Database | SQLite (local), PostgreSQL (production, via `DATABASE_URL`) |
| Production | Gunicorn, WhiteNoise, Docker |
| CI/CD | GitHub Actions, then Render auto-deploy after CI passes |

## How it works

```
Browser ──► Django views ──► mock/ai (service layer) ──► Gemini API
   ▲             │                    └──► Speech-to-text
   │             ▼
   └──── templates + JS ◄── ORM ◄── SQLite / PostgreSQL
```

1. **Setup**: the user picks a role track, level, interview type and interviewer. `interviews/plans.py` turns that into rounds, and one Gemini call fills every round with questions.
2. **Interview**: the page shows the round and progress ("Round 3 of 6 · Core technical · Question 4 of 10") with a time limit per round. Each answer (text or audio) is sent to the server, transcribed if needed, and graded by Gemini. The same call decides whether to ask a follow-up; if it does, the follow-up is asked before moving on, and its score is averaged into its main question.
3. **Feedback**: `interviews/scoring.py` turns the answers into question, round and skill scores and a verdict. One Gemini call writes the summary and practice plan (a simple summary is used if it fails). The report is saved to the user's history.

## Run locally

Requirements: Python 3.12+ and FFmpeg on your PATH.

```bash
git clone https://github.com/KISHANCHAUDHARY24/Mockup-Interview-Project.git
cd Mockup-Interview-Project
python -m venv venv
venv\Scripts\activate          # Windows  (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env         # macOS/Linux: cp .env.example .env, then fill in the values
python manage.py migrate
python manage.py runserver
```

Open http://localhost:8000.

## Run with Docker

```bash
docker build -t interviewai .
docker run --rm -p 8000:8000 --env-file .env interviewai
```

Open http://localhost:8000.

## Environment variables

| Variable | Purpose |
|---|---|
| `GEMINI_API_KEY` | Google Gemini API key |
| `GEMINI_MODEL` | Gemini model name |
| `DAILY_INTERVIEW_LIMIT` | Interviews each account may start per day; `0` or empty = no limit |
| `DJANGO_SECRET_KEY` | Django secret key |
| `DJANGO_DEBUG` | `True` locally, `False` in production |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated host names |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | e.g. `https://your-app.onrender.com` |
| `DATABASE_URL` | PostgreSQL URL in production (SQLite is used if unset) |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Google sign-in (the button is hidden in production if unset) |
| `CONTACT_EMAIL` | Who gets an email about new contact messages (default: the address on the contact page) |
| `BREVO_API_KEY` | Sends the password reset and contact emails through Brevo's HTTPS API |
| `DEFAULT_FROM_EMAIL` | Sender of those emails, e.g. `InterviewAI <you@example.com>` |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` | Any SMTP server instead of Brevo |
| `WEB_CONCURRENCY` | Number of Gunicorn workers (default 3) |

Secrets are never committed: `.env` is in `.gitignore` and `.dockerignore`.

### Google sign-in

1. In [Google Cloud Console](https://console.cloud.google.com/auth/clients), set up the consent screen (scopes `openid`, `email`, `profile`), then create an OAuth client of type **Web application**.
2. Add these **Authorized redirect URIs**, exactly: `http://localhost:8000/accounts/google/callback/` and `https://your-app.onrender.com/accounts/google/callback/`.
3. Put the client ID and secret in `.env`, and in Render's Environment page.

### Password reset emails

Without any email settings, the email with the link is printed in the terminal during development, and password reset and contact emails are switched off in production (contact messages are still saved in the admin page). Render's free plan blocks the SMTP ports 25, 465 and 587, so use `BREVO_API_KEY` there; Gmail SMTP only works locally or on a paid plan.

## Tests

```bash
python manage.py test mock cv
```

212 tests cover authentication, Google sign-in, password reset, rate limiting, round templates, interview plan generation (Gemini mocked), the interview flow, follow-up questions and their limits, answer evaluation and parsing, skill ratings and STAR checks, round scores and verdict rules, the committee summary, hints and their penalty, the interview page, the profile API and uploads.

## CI/CD

On every push, GitHub Actions ([`ci.yml`](.github/workflows/ci.yml)):

1. runs `manage.py check` and a missing-migrations check,
2. runs the test suite,
3. builds the Docker image.

Render is set to **auto-deploy only after CI passes**, so a failing build never goes live. The container runs migrations on start and serves the app with Gunicorn.

## Project structure

```
interview/          Django project: settings, root addresses, WSGI
mock/               main app, divided into areas
  accounts/         signup, login, Google sign-in, password reset, profile
  interviews/       setup, rounds, questions, answers, scores, report
  ai/               everything that talks to Gemini or speech recognition
  coding/           coding problems and languages
  pages/            public pages and the contact form
  backoffice/       the admin site at /admin/
  core/             health check, request IDs, security headers, email, static files
  models/           database tables
  templates/        HTML, in the same areas
  tests/            test suite
cv/                 interview from a CV and a job advert
static/             CSS, JavaScript, images
docs/               architecture, operations, production readiness
Dockerfile          production image (Python 3.12 + FFmpeg + Gunicorn)
.github/            CI pipeline and pull request template
```

| Document | For |
|---|---|
| [CONTRIBUTING.md](CONTRIBUTING.md) | Developers: setup, workflow and code rules |
| [docs/architecture.md](docs/architecture.md) | Where everything belongs, and why |
| [docs/operations.md](docs/operations.md) | Releases, health check, logs, backups, problems |
| [docs/production-readiness.md](docs/production-readiness.md) | What is done and what is still open |

## Known limitations and next steps

- AI calls run synchronously inside the request. Next step: a Celery + Redis background queue.
- Profile photos are small (400 x 400 WebP) and kept in the database, so they survive restarts on free hosting. With many users: Cloudinary or S3.
- CVs can be PDF or pasted text. Next step: Word files.
