"""Fixtures of the browser tests: Chromium and the desk of the Administrator in German on the site the CI serves, with
the documents of forderungsbote/tests/e2e_data.py, whose names come in the file given with --data.

	pytest forderungsbote/tests/e2e --base-url http://localhost:8000 --data e2e.json --output <directory>

The test modules import neither pytest nor Playwright, because bench run-tests imports every test_*.py of the app in
the environment of the bench, which has neither. A test fails when its page saw a JavaScript error or a response with
a status of 500 or more; a failed test leaves its screenshot and the requests, answers of 400 or more and console
messages of its page in the output directory.
"""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page, Playwright, StorageState, sync_playwright

TIMEOUT_MS = 45_000
FIRST_DESK_TIMEOUT_MS = 180_000


def pytest_addoption(parser: pytest.Parser) -> None:
	group = parser.getgroup("forderungsbote", "browser tests of Forderungsbote")
	group.addoption("--base-url", default="http://localhost:8000", help="the site the CI serves")
	group.addoption("--admin-password", default="admin", help="the password of the Administrator of the site")
	group.addoption("--data", default="e2e.json", help="the names e2e_data.make returned")
	group.addoption("--output", default="test-results", help="where screenshots of failures go")


@pytest.fixture(scope="session")
def base_url(pytestconfig: pytest.Config) -> str:
	return pytestconfig.getoption("base_url").rstrip("/")


@pytest.fixture(scope="session")
def documents(pytestconfig: pytest.Config) -> dict:
	return json.loads(Path(pytestconfig.getoption("data")).read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def output(pytestconfig: pytest.Config) -> Path:
	path = Path(pytestconfig.getoption("output"))
	path.mkdir(parents=True, exist_ok=True)
	return path


@pytest.fixture(scope="session")
def playwright() -> Iterator[Playwright]:
	with sync_playwright() as playwright:
		yield playwright


@pytest.fixture(scope="session")
def browser(playwright: Playwright) -> Iterator[Browser]:
	browser = playwright.chromium.launch()
	yield browser
	browser.close()


@pytest.fixture(scope="session")
def session(playwright: Playwright, base_url: str, pytestconfig: pytest.Config) -> StorageState:
	"""A session of the Administrator in German, whose desk the server has built once."""
	api = playwright.request.new_context(base_url=base_url)
	try:
		login = api.post(
			"/api/method/login",
			form={"usr": "Administrator", "pwd": pytestconfig.getoption("admin_password")},
		)
		assert login.ok, login.text()
		assert api.post(
			"/api/method/frappe.client.set_value",
			form={"doctype": "User", "name": "Administrator", "fieldname": "language", "value": "de"},
		).ok
		assert api.get("/desk", timeout=FIRST_DESK_TIMEOUT_MS).ok
		return api.storage_state()
	finally:
		api.dispose()


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo) -> pytest.TestReport:
	report = yield
	setattr(item, f"report_{report.when}", report)
	return report


def _body(response) -> str:
	try:
		return response.text()[:2000]
	except Exception as error:
		return f"(no body: {error})"


@pytest.fixture
def page(
	browser: Browser, base_url: str, session: StorageState, output: Path, request: pytest.FixtureRequest
) -> Iterator[Page]:
	context = browser.new_context(
		base_url=base_url, storage_state=session, viewport={"width": 1440, "height": 900}, locale="de-DE"
	)
	context.set_default_timeout(TIMEOUT_MS)
	page = context.new_page()
	problems: list[str] = []
	notes: list[str] = []
	page.on("pageerror", lambda error: problems.append(f"JavaScript error: {error}"))
	page.on("console", lambda message: notes.append(f"console {message.type}: {message.text}"))
	page.on("requestfinished", lambda request: notes.append(f"{request.method} {request.url}"))
	page.on(
		"response",
		lambda response: (
			notes.append(f"HTTP {response.status}: {response.url} {_body(response)}")
			if response.status >= 400
			else None
		),
	)
	page.on(
		"response",
		lambda response: (
			problems.append(f"HTTP {response.status}: {response.url}") if response.status >= 500 else None
		),
	)
	try:
		yield page
		failed = getattr(request.node, "report_call", None)
		if failed is not None and failed.failed:
			page.screenshot(path=output / f"{request.node.name}.png", full_page=True)
			(output / f"{request.node.name}.log").write_text("\n".join(notes), encoding="utf-8")
		assert not problems, "the browser saw errors:\n" + "\n".join(problems)
	finally:
		context.close()
