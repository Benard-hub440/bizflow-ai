# Repository Guidelines

## Project Structure & Module Organization

This repository contains a Flask webhook for WhatsApp order handling. `app.py` defines HTTP routes, webhook flow, and TwiML responses. Business logic is organized in `utils/`: AI requests and parsing (`ai.py`, `prompts.py`), order validation and persistence (`orders.py`, `validator.py`, `database.py`), conversation/customer state, loading, and webhooks. `templates/shopkeeper.html` contains the HTML view. Catalogue fixtures live in `products/` and business configuration examples in `businesses/`. Database setup is documented in `schema.sql` and incremental changes belong in `migrations/`. Tests are under `tests/`.

## Build, Test, and Development Commands

Create an isolated environment and install dependencies:

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Run the service with `python app.py`, or use `python run_app.py` to check `.env` and dependencies before starting it. Run `python check_ai.py` to verify the configured AI provider. Initialize a database with `mysql -u root -p < schema.sql`; apply later changes with the matching file in `migrations/`.

## Coding Style & Naming Conventions

Use Python 3, four-space indentation, and clear snake_case names for modules, functions, and variables. Keep Flask handlers thin and place reusable behavior in `utils/`. Use descriptive, lowercase filenames; keep JSON keys and SQL column names consistent with existing schema. No formatter or linter is configured, so review imports, spacing, and line length before submitting.

## Testing Guidelines

Tests use the standard-library `unittest` framework. Name files `test_*.py` and test methods `test_<behavior>`. Run the suite with:

```bash
python -m unittest discover -s tests -v
```

Mock network and database services rather than requiring live Twilio, Ollama, or MySQL instances. Add regression tests for parsing, validation, and order-safety changes.

## Commit & Pull Request Guidelines

Existing commits use short, imperative descriptions such as `Update README.md` and `Remove Python cache files and add .gitignore`; follow that concise style and keep each commit focused. Pull requests should explain the behavior change, identify configuration or schema updates, include test commands and results, and link the relevant issue. Include screenshots only when changing the HTML view, and call out any required `.env` variables or migration steps.

## Security & Configuration

Keep credentials, API keys, webhook secrets, and database settings in `.env`; never commit them. Preserve the deterministic product, price, stock, and duplicate-message checks when changing order flow. Review SQL migrations for safe rollout and test webhook retries before deployment.
