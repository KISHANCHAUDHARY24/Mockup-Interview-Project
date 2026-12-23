# Production readiness

What a professional team would check before a launch, role by role, and where InterviewAI stands.

## Done

| Roles | In this project |
|---|---|
| Software and API architect, system designer | Areas with clear borders, documented in [architecture.md](architecture.md) |
| Backend, frontend and full-stack developer | Small modules, one job per file, automatic code checks |
| Database designer | Constraints, migrations that are safe during a release |
| IAM engineer | Hashed passwords, Google sign-in with state, nonce and PKCE, one-use reset links, login limits |
| Application security engineer | CSRF and XSS protection, HTTPS only, secure cookies, no user code on the server, no secrets in Git |
| DevOps, release manager | Docker image, CI, automatic deploy, health check, rollback steps |
| SRE, application support | Logs with request IDs, crash details in the log, a troubleshooting table |
| QA automation, API and integration tests | Automatic tests of every area. Outside services are replaced with fakes. |
| UX and content design | Phone, tablet and desktop layouts, plain error messages |
| Technical writer | README, CONTRIBUTING and these documents |

## Open, in this order

| # | What | Why | Who |
|---|---|---|---|
| 1 | Run Gemini calls in a background queue (Celery or Django-Q with Redis) | A call takes seconds and blocks one of 3 workers. A few users at once can make everybody wait. | Backend, DevOps |
| 2 | A shared cache (Redis) | Login limits are counted separately in each worker, so the real limit is up to 3 times higher. | Backend |
| 3 | A load test | Nobody has measured how many users can practise at the same time. | Performance engineer |
| 4 | Error alerts (for example Sentry) and uptime monitoring | Today somebody must read the logs to notice a problem. | SRE |
| 5 | A paid plan or own service for Java, C, C++ and C# | godbolt.org is free and gives no guarantee. | Architect |
| 6 | A restore test of the database backup | See [operations.md](operations.md). | DBA |
| 7 | A Content-Security-Policy | A second wall against injected scripts. The inline scripts must move to files first. | Security |
| 8 | `ruff check .` in CI | Today developers must run it themselves. | DevOps |

## Needs real people

No tool can do these. Plan them before a big launch:

- **Penetration test** by an independent security tester.
- **Legal review** of the Privacy and Terms pages for the countries of your users.
- **User acceptance test**: 5 to 10 job seekers do a full interview while you watch.
- **Accessibility check** with a screen reader, and tests on real iPhones and in Safari and Firefox.

## Not needed

Payment, refund and settlement roles: InterviewAI takes no money. Network and platform engineers: Render and Neon do that work.
