# Repository Guidelines

## Project Structure

Cairn Reorder desk is a Streamlit demo for reviewing synthetic purchase-order proposals.

- `streamlit_app.py` configures navigation and initializes the demo. `app_pages/` contains the Review queue, Activity, and Guardrails pages.
- `utils/store.py` handles SQLite reads and writes through SQLAlchemy. `utils/rules.py` validates decisions, `utils/seed.py` generates demo data, and `utils/ui.py` and `utils/charts.py` contain shared presentation helpers.
- `tests/test_app.py` contains headless tests. `static/` holds SVG branding, `.streamlit/config.toml` defines the light and dark themes, and `preview.png` shows the app.

## Local Development

From the repository root, create and activate a virtual environment with `python -m venv .venv` and `source .venv/bin/activate`.

- `python -m pip install -r requirements.txt pytest` installs the pinned Streamlit preview, runtime dependencies, and test runner.
- `python -m streamlit run streamlit_app.py` starts the app.
- `python -m pytest tests` runs the headless suite.

Keep demo data synthetic. The current app startup and `AppTest` fixture create local SQLite files. Run these database-backed workflows only after they support the supplied external database configuration.

## Database Configuration

- Use an external database for development, demos, and database-backed tests. Do not run or use a local database, including one in a local container, a SQLite file, or an in-memory SQLite database.
- Before running database-dependent commands, obtain the connection configuration for the target database. Provide a DSN or the database engine, host, port, database name, and any required authentication settings. If configuration is missing or incomplete, report the missing settings and wait for them.

## Python Style

Use four-space indentation, `snake_case` for modules and functions, and `PascalCase` for classes. Match nearby type annotations and keep server-side decision validation in `utils/rules.py`.

## Testing

Name pytest modules `test_*.py` and tests `test_*`. Use Streamlit `AppTest` for page and interaction tests with the configured external test database. Cover queue writeback and rejected decisions when changing approval behavior.

## Commits and Pull Requests

The current history contains one commit, `init version`. Prefer short, descriptive subjects. In pull requests, summarize the affected workflow and test results, link related issues, and include screenshots for visible UI changes.

## Agent and Database Instructions

Prefer Codebase Memory MCP for code discovery. Index this repository if needed, then use `search_graph`, `trace_path`, and `get_code_snippet`.

Use conditional updates or CAS for database concurrency. Avoid `SELECT ... FOR UPDATE` and its ORM equivalents. Check affected rows, handle conflicts explicitly, and regression-test concurrent changes for idempotency, resource and tenant isolation, stale writers, and watermark preservation after failures.
