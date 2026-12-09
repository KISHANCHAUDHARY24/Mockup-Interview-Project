# InterviewAI: AI-Powered Mock Interview Platform

Practice job interviews with an AI interviewer. InterviewAI generates questions for your role, industry and experience level, lets you answer by **typing or speaking**, and grades every answer with **scores, strengths and improvements**. Your history and progress are saved on your profile.

**Live demo:** _add your Render link here_ (free tier: the first load can take ~30 s while the server wakes up)

![CI](https://github.com/KISHANCHAUDHARY24/Mockup-Interview-Project/actions/workflows/ci.yml/badge.svg)

---

## Features

- **Tailored questions**: 10 questions generated in **one batched Gemini call** (JSON schema output) from role, industry, experience level, interview type, skills, target company and difficulty.
- **No repeats**: questions already asked to the user are excluded, and a `difflib` similarity filter drops rephrasings.
- **Voice or text answers**: live speech-to-text in the browser (Web Speech API), plus server-side transcription of recordings (pydub + FFmpeg + SpeechRecognition).
- **AI grading**: each answer is scored 0–100 with five criteria (clarity, relevance, confidence, conciseness, problem solving), written feedback, strengths and improvements.
- **Feedback report**: charts (Chart.js) and a downloadable PDF (jsPDF).
- **Profile and history**: past interviews, score trend chart, profile picture upload.
- **Accounts**: signup, login and logout, with password validation and login rate limiting.

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | Django templates, HTML, CSS, vanilla JavaScript, Chart.js, jsPDF |
| Backend | Python, Django 5.2 (MVT) |
| AI | Google Gemini (`google-genai` SDK) with structured JSON output |
| Speech | Web Speech API, MediaRecorder, pydub, FFmpeg, SpeechRecognition |
| Database | SQLite (local), PostgreSQL (production, via `DATABASE_URL`) |
| Production | Gunicorn, WhiteNoise, Docker |
| CI/CD | GitHub Actions, then Render auto-deploy after CI passes |

## How it works

```
Browser ──► Django views ──► api.py (service layer) ──► Gemini API
   ▲             │                    └──► Speech-to-text
   │             ▼
   └──── templates + JS ◄── ORM ◄── SQLite / PostgreSQL
```

1. **Setup**: the user fills in the interview form, and one Gemini call returns 10 distinct questions.
2. **Interview**: each answer (text or audio) is sent to the server, transcribed if needed, and graded by Gemini.
3. **Feedback**: scores are combined into an overall result, shown with charts, and saved to the user's history.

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
| `DJANGO_SECRET_KEY` | Django secret key |
| `DJANGO_DEBUG` | `True` locally, `False` in production |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated host names |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | e.g. `https://your-app.onrender.com` |
| `DATABASE_URL` | PostgreSQL URL in production (SQLite is used if unset) |
| `WEB_CONCURRENCY` | Number of Gunicorn workers (default 3) |

Secrets are never committed: `.env` is in `.gitignore` and `.dockerignore`.

## Tests

```bash
python manage.py test mock
```

26 tests cover authentication, rate limiting, question generation (Gemini mocked), answer evaluation and parsing, scoring, the profile API and uploads.

## CI/CD

On every push, GitHub Actions ([`ci.yml`](.github/workflows/ci.yml)):

1. runs `manage.py check` and a missing-migrations check,
2. runs the test suite,
3. builds the Docker image.

Render is set to **auto-deploy only after CI passes**, so a failing build never goes live. The container runs migrations on start and serves the app with Gunicorn.

## Project structure

```
interview/          Django project: settings, root URLs, WSGI
mock/               main app
  models.py         UserProfile, UsedQuestion, InterviewSession, ...
  views.py          pages, interview flow, auth, profile API
  api.py            Gemini question generation and grading, speech-to-text
  forms.py          signup and login validation
  tests.py          test suite
  templates/        HTML templates
static/             CSS, JavaScript, images
Dockerfile          production image (Python 3.12 + FFmpeg + Gunicorn)
.github/workflows/  CI pipeline
```

## Known limitations and next steps

- AI calls run synchronously inside the request. Next step: a Celery + Redis background queue.
- Uploaded media uses local disk, which is temporary on free hosting. Next step: Cloudinary or S3.
- Planned features: AI follow-up questions and resume-based questions.
