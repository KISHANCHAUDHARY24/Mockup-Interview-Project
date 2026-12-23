# Architecture

InterviewAI is one Django application, divided into areas (a "modular monolith"). This suits a small team: one thing to
deploy, but clear borders, so several people can work without touching the same files.

## Where things are

```
interview/                  project settings, root addresses, server entry points
mock/                       the main app
  accounts/                 signup, login, Google sign-in, password reset, profile
    views/                  one file per topic: login, google, password_reset, profile
    forms.py                signup, login and password forms
    profile_form.py         checks the profile form
    services.py             account rules that several views share
    photos.py               checks and shrinks profile photos
    google_auth.py          the Google OpenID Connect steps
  interviews/               the interview itself
    views.py                pages and requests
    setup.py                checks the setup form
    plans.py                round templates per type, level and length
    questions.py            what the page gets for each question
    answers.py              takes an answer, has it graded, chooses what comes next
    scoring.py              scores and verdict rules (no database, no web)
    history.py, signals.py  save a finished interview
    limits.py               one interview for guests, optional daily limit
  ai/                       everything that talks to Gemini or speech recognition
    gemini.py               the connection and the retry
    plan_generation.py      writes the questions
    evaluation.py           grades answers in words
    code_review.py          grades code
    hints.py, summary.py, speech.py
  coding/                   the coding round
    catalog.py              the 24 problems, their tests and reference solutions
    problems.py             choosing a problem and what the browser may see
    languages.py            test programs for Java, C, C++, C# and PHP
  pages/                    public pages and the contact form
  backoffice/               the admin site at /admin/: login limit, dashboard, one file per area
  core/                     health check, request IDs, security headers, email, static files
  models/                   database tables, one file per area
  templates/                HTML, in the same areas, plus `site` for shared parts
  tests/                    one file per topic; support.py has shared helpers
cv/                         interview from a CV and a job advert
static/                     CSS, JavaScript and images, one folder per page; `site/popup.js` is the one popup message
docs/                       these documents
```

## Which area may use which

```mermaid
flowchart TD
    accounts --> interviews
    interviews --> ai
    interviews --> cv
    cv --> ai
    ai --> coding
    ai --> plans["interviews: plans, scoring"]
    interviews --> coding
    accounts & interviews & pages & cv & ai --> models
    cv --> limits["interviews: limits"]
    accounts & interviews --> core
    backoffice --> accounts
    backoffice --> models
```

`plans.py` and `scoring.py` are plain rules without web or database code, so `ai` may use them. Nothing else in
`interviews` may be imported by `ai`.

## One answer, step by step

1. The page sends the answer to `interviews/views.py`, `interview_start`.
2. `interviews/answers.py` checks it and collects what the grader should know.
3. `ai/evaluation.py` (words) or `ai/code_review.py` (code) makes one Gemini call. If it fails, the answer is kept and
   marked as not graded.
4. The result goes into the session, and the reply has the next question or a follow-up.
5. At the end, `interviews/scoring.py` calculates the verdict and `interviews/history.py` saves it for users with an account.

## Decisions and their reasons

| Decision | Reason |
|---|---|
| The main app is still called `mock` | The live tables and migrations carry this name. Renaming it would risk user data and change nothing for users. |
| A running interview is kept in the session | Guests can use it without an account, and nothing unfinished is left in the tables. |
| The verdict is calculated by our own rules | It is repeatable and testable. Gemini only explains it. |
| Users' code never runs on our server | It could harm the server. See `static/start_interview/code-runner.js`. |
| One settings file, controlled by environment variables | The same Docker image runs everywhere, and secrets stay out of the code. |
| No React, no build step | The pages are simple enough, and a new developer can start at once. |
