# How to work on this project

Read [docs/architecture.md](docs/architecture.md) first. It says where everything belongs.

## Set up

Follow "Run locally" in the [README](README.md), then install the developer tools:

```bash
pip install -r requirements-dev.txt
```

## Make a change

1. Create a branch from `main`: `git switch -c feature/short-name` (or `fix/short-name`).
2. Make one change per branch, with a test.
3. Check it:

   ```bash
   ruff check .
   python manage.py makemigrations --check --dry-run
   python manage.py test mock cv
   ```

4. Push the branch and open a pull request. CI must pass and another developer should review it before it is merged.

Merging to `main` puts the change live, because Render deploys after CI passes. To enforce the review, turn on branch
protection for `main` in the GitHub settings.

## Code rules

- **One job per file.** If a file needs "and" to describe it, split it.
- **Views stay short.** They read the request and choose the reply. Rules go into the other modules of the area.
- **Import full paths**: `from mock.interviews import plans`. A name with a leading underscore belongs to its own file.
- **Outside services** are only called from `mock/ai`, `mock/core/email_backend.py`, `mock/accounts/google_auth.py`,
  `mock/accounts/forms.py` (DNS) and `mock/accounts/views/login.py` (DNS). Always set a timeout and handle a failure.
- **Never run code written by users** on the server.
- **Never log** email addresses, answers, CVs or secrets. Log the user's ID.
- **Prompts:** put text from users between data markers and pass it through `mock/ai/text.py`.
- **Comments** say why, not what.
- **Tests** never call real services. Start each test file with `from .support import setUpModule`, which blocks Gemini.

## Database changes

Render starts the new version while the old one may still be serving, so a migration must work with both:

- Adding a table or an optional column is safe.
- To remove or rename a column, use two releases: first stop using it, then remove it.
- Never edit a migration that is already live.
- Never rename the apps `mock` and `cv`: the tables and migrations are tied to these names.
