# Repository Guidelines

## Project Structure

Cairn Reorder desk is a Streamlit demo for reviewing synthetic purchase-order proposals.

- `streamlit_app.py` configures navigation and initializes the demo. `app_pages/` contains the Review queue, Activity, and Guardrails pages.
- `utils/store.py` handles session-scoped PostgreSQL reads and writes through SQLAlchemy. `utils/rules.py` validates decisions, `utils/seed.py` generates demo data, and `utils/ui.py` and `utils/charts.py` contain shared presentation helpers.
- `tests/test_app.py` contains headless tests. `static/` holds SVG branding, `.streamlit/config.toml` defines the light and dark themes, and `preview.png` shows the app.

## Local Development

本地开发和容器中的服务统一监听 `0.0.0.0`，禁止将 `127.0.0.1` 用作监听地址。浏览器使用 `localhost`、宿主机 IP 或部署域名访问。

From the repository root, create and activate a virtual environment with `python -m venv .venv` and `source .venv/bin/activate`.

- `python -m pip install -r requirements.txt pytest` installs the runtime dependencies and test runner for Python 3.12.
- `(cd config/development && python -m streamlit run ../../streamlit_app.py)` starts the app.
- `python -m pytest tests` runs the headless suite.

Keep demo data synthetic. Apply `sql/init.sql` to the provisioned external database before running the database-backed workflows. Set `REORDER_DESK_TEST_DATABASE_URL` to a separate initialized test database to enable the AppTest integration cases.

## Deployment and Environment Configuration

- Keep production container builds in the root `Dockerfile`. The image must start the app with the production profile, run as a non-root user, and report health through `/_stcore/health`. Keep `.dockerignore` aligned with the runtime files copied into the image.
- Keep environment-specific defaults in `config/development/.streamlit/config.toml` and `config/production/.streamlit/config.toml`. Run Streamlit from the corresponding profile directory and keep shared theme settings in the app-level `.streamlit/config.toml`. Use development-only hot reload and detailed browser errors in the development profile.
- Commit only non-sensitive defaults or placeholders. Inject credentials, database connection settings, and other environment-specific secrets at runtime. Keep local environment files and Streamlit secrets out of Git and the Docker build context.
- Document local startup, image build and run commands, and the health check in `README.md`. Verify the documented local startup and the production container's health when changing deployment configuration.

## Database Configuration

- Use an external database for development, demos, and database-backed tests. Do not run or use a local database, including one in a local container, a SQLite file, or an in-memory SQLite database.
- Supply the external PostgreSQL DSN as `REORDER_DESK_DATABASE_URL`. Scope queries and writes by the browser session identifier. Report missing or invalid settings without exposing connection credentials.

## Python Style

Use four-space indentation, `snake_case` for modules and functions, and `PascalCase` for classes. Match nearby type annotations and keep server-side decision validation in `utils/rules.py`.

## Testing

Name pytest modules `test_*.py` and tests `test_*`. Use Streamlit `AppTest` for page and interaction tests with the configured external test database. Cover queue writeback and rejected decisions when changing approval behavior.

## Commits and Pull Requests

The current history contains one commit, `init version`. Prefer short, descriptive subjects. In pull requests, summarize the affected workflow and test results, link related issues, and include screenshots for visible UI changes.

## Agent and Database Instructions

Prefer Codebase Memory MCP for code discovery. Index this repository if needed, then use `search_graph`, `trace_path`, and `get_code_snippet`.

Use conditional updates or CAS for database concurrency. Avoid `SELECT ... FOR UPDATE` and its ORM equivalents. Check affected rows, handle conflicts explicitly, and regression-test concurrent changes for idempotency, resource and tenant isolation, stale writers, and watermark preservation after failures.
