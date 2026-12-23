# Running the live website

## Release

1. Merge to `main`. GitHub Actions runs the checks and tests and builds the Docker image.
2. Render deploys after CI passes. The container applies migrations, then starts.
3. Open `/healthz/`. It must say `{"status": "ok"}`. Then do one short interview.

**Undo a release:** in Render, open the service, choose the last good deploy and roll back. Migrations are not undone,
which is why they must work with the old version too (see CONTRIBUTING.md).

## Health check

`/healthz/` answers 200 when the app and the database work, otherwise 503. In Render, set it under
Settings, Health Checks, Health Check Path. Render then only switches to a new version that works.
A free monitoring service can call the same address and email you when the website is down.

## Find the cause of a problem

Every log line looks like this:

```
2026-01-31 10:15:02,120 ERROR [b55a2f1500c5] django.request: Internal Server Error: /feedback/
```

The code in brackets is the request ID. The browser gets it too, in the `X-Request-ID` header (developer tools, Network).
Search the Render logs for it to see everything that happened in that request.

| What users see | Look for | What to do |
|---|---|---|
| Answers are "not graded" | `Failed to evaluate response` | 429 with `PerDay`: the daily Gemini quota is used up. 503: Gemini is busy, try later. |
| Ready-made questions instead of tailored ones | `Failed to generate questions` | As above. Also check `GEMINI_API_KEY` and `GEMINI_MODEL`. |
| No emails | errors from `mock.pages.contact` or `mock.accounts` | Check the Brevo quota, `BREVO_API_KEY` and `DEFAULT_FROM_EMAIL`. |
| Java, C, C++ or C# tests don't run | nothing: the browser calls godbolt.org itself | Open godbolt.org. The code is still reviewed by Gemini. |
| "Bad Request (400)" on every page | `Invalid HTTP_HOST header` | Add the address to `DJANGO_ALLOWED_HOSTS`. |
| Everything is down | `/healthz/` says 503 | Check the database at Neon and `DATABASE_URL`. |

## Backups

All user data is in the PostgreSQL database, including profile photos. Look up in the Neon console how far back your plan
can restore. For your own copy, run this regularly and keep the file somewhere private:

```bash
pg_dump "$DATABASE_URL" --format=custom --file=backup.dump
```

Test it: restore the copy into an empty database with `pg_restore` at least once. An untested backup is only a hope.

## Leaked secrets

If a key was ever in a commit, a screenshot or a chat, replace it: create a new one at the provider, change it in Render,
then delete the old one. Changing `DJANGO_SECRET_KEY` logs everybody out and cancels password reset links.
