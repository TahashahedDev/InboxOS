# Contributing to InboxOS

Thanks for your interest. InboxOS is feature-complete and in polish mode — contributions are welcome for bug fixes, documentation, and quality improvements.

## Ground rules

- **No new features** until the existing ones are production-polished
- All CI checks must pass before a PR is merged
- Keep PRs focused — one concern per PR
- Follow the existing code style (ruff enforces Python, ESLint enforces TypeScript)

## Setup

```bash
git clone https://github.com/TahashahedDev/InboxOS.git
cd InboxOS
npm run setup
cp backend/.env.example backend/.env
# Fill in backend/.env — at minimum you need the encryption keys and JWT secret
```

Generate the required keys:

```bash
# Fernet keys (run three times — one per encryption variable):
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

# JWT secret:
python3 -c "import secrets; print(secrets.token_hex(32))"
```

## Development workflow

```bash
npm run dev       # Start backend + frontend
npm run check     # Run all quality checks before committing
```

Quality checks run in this order:

1. `ruff check app/` — Python linting
2. `ruff format --check app/` — Python format check
3. `pytest -q` — Backend tests (SQLite in-memory — no PostgreSQL needed)
4. `tsc --noEmit` — TypeScript type checking
5. `eslint --max-warnings 0` — Frontend linting

All five must pass locally and in CI before a PR can be merged.

## Pull request checklist

- [ ] `npm run check` passes locally
- [ ] No `console.log` / debug output
- [ ] No hardcoded secrets or credentials
- [ ] PR description explains *what* and *why*, not *how*

## Project structure

See [README.md → Architecture](README.md#architecture) for a full map of the codebase.

## Reporting bugs

Use the [bug report template](.github/ISSUE_TEMPLATE/bug_report.yml). For security vulnerabilities, see [SECURITY.md](.github/SECURITY.md).
