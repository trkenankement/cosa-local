"""A logged-in Chromium page with the Cosa panel, and what happened in it.

Tests get it from Instance.open_browser() and do not import this module: it
needs playwright, and collecting the tests must work without.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import json
import time
from typing import TYPE_CHECKING, Any

from playwright.sync_api import ConsoleMessage, Error, Locator, Page, Playwright, WebSocket, sync_playwright

from . import harness

if TYPE_CHECKING:
    from .harness import Instance

PANEL_PATH = '/cosa-local'
PANEL_SCRIPT = '/cosa_local_assets/'  # address of the panel's modules
VIEWPORTS = {
    'desktop': {'viewport': {'width': 1280, 'height': 900}},
    'phone': {
        'viewport': {'width': 390, 'height': 844},
        'device_scale_factor': 2,
        'is_mobile': True,
        'has_touch': True,
    },
}
LOCALES = {'tr': 'tr-TR', 'en': 'en-GB'}
# Read by the panel itself every few seconds, not caused by a click.
POLLING = ('cosa_local/entries', 'cosa_local/program/get', 'cosa_local/templates/list')

# Failed Home Assistant commands reject with a plain object. The browser reports
# those only as "Object", so the page prints their content under this mark.
REJECTION = 'UNHANDLED REJECTION '
REPORT_REJECTIONS = f"""
window.addEventListener('unhandledrejection', event => {{
  if (!(event.reason instanceof Error)) console.error('{REJECTION}' + JSON.stringify(event.reason));
}});
"""

ALL_TEXT = r"""() => {
  const texts = [];
  const visit = node => {
    if (node.nodeType === Node.TEXT_NODE && node.textContent.trim()) texts.push(node.textContent.trim());
    if (['STYLE', 'SCRIPT'].includes(node.nodeName)) return;
    (node.shadowRoot ? [node.shadowRoot] : []).concat([...node.childNodes]).forEach(visit);
  };
  visit(document.body);
  return texts.join('\n');
}"""


@dataclass
class PageError:
    """An uncaught exception, an unhandled rejection or another console error."""

    kind: str  # 'exception' or 'console'
    text: str
    source: str  # stack or script address

    def rejected_with(self, answer: dict[str, Any] | None) -> bool:
        """The page did not handle this failed answer."""
        if not self.text.startswith(REJECTION) or not (answer or {}).get('error'):
            return False
        return json.loads(self.text.removeprefix(REJECTION)) == answer['error']


@dataclass
class PanelCall:
    """One WebSocket command of the panel and its answer."""

    message: dict[str, Any]
    sent_at: float
    answer: dict[str, Any] | None = None  # {'success': ..., 'result' or 'error': ...}
    seconds: float | None = None

    @property
    def type(self) -> str:
        return self.message['type']

    @property
    def result(self) -> Any:
        return (self.answer or {}).get('result')


class SharedPlaywright:
    """Playwright allows one driver per thread; several browsers share it."""

    driver: Playwright | None = None
    users = 0

    @classmethod
    def acquire(cls) -> Playwright:
        if cls.driver is None:
            cls.driver = sync_playwright().start()
        cls.users += 1
        return cls.driver

    @classmethod
    def release(cls) -> None:
        cls.users -= 1
        if cls.users == 0:
            cls.driver.stop()
            cls.driver = None


class Browser:
    """One browser window. ``page`` is the plain Playwright page.

    * ``viewport``: ``desktop`` or ``phone``; ``dark``: dark theme.
    * ``language``: by default the language of the instance.
    * ``path``: page to open; ``None`` opens the panel and selects the device.

    ``click`` answers the confirmation question that the panel shows; the titles
    are kept in ``dialogs``.
    """

    def __init__(
        self,
        instance: Instance,
        *,
        viewport: str = 'desktop',
        dark: bool = False,
        language: str | None = None,
        path: str | None = None,
        headless: bool = True,
    ) -> None:
        self.instance = instance
        self.errors: list[PageError] = []
        self.calls: list[PanelCall] = []
        self.dialogs: list[str] = []
        self._closed = False
        playwright = SharedPlaywright.acquire()
        try:
            self._browser = playwright.chromium.launch(
                executable_path=harness.chromium_path(), headless=headless, args=['--no-proxy-server']
            )
            language = language or instance.language
            self._context = self._browser.new_context(
                **VIEWPORTS[viewport],
                color_scheme='dark' if dark else 'light',
                locale=LOCALES[language],
                timezone_id='Europe/Istanbul',
                accept_downloads=True,
            )
            self._context.add_init_script(login_script(instance, language))
            self.page = self.new_page()
            self.open(path or PANEL_PATH)
            if path is None:
                self.wait_panel()
        except BaseException:
            self.close()
            raise

    def new_page(self) -> Page:
        """Another tab with the same login, also recorded in calls and errors."""
        page = self._context.new_page()
        page.set_default_timeout(10000)
        page.on('pageerror', self._record_exception)
        page.on('console', self._record_console)
        page.on('websocket', self._record_calls)
        return page

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            if hasattr(self, '_browser'):
                self._browser.close()
        finally:
            SharedPlaywright.release()

    # ---- panel ------------------------------------------------------------

    @property
    def panel(self) -> Locator:
        return self.page.locator('cosa-local-panel')

    @property
    def panel_errors(self) -> list[PageError]:
        """Errors of the Cosa panel, without those of Home Assistant itself."""
        return [
            error
            for error in self.errors
            if PANEL_SCRIPT in error.source
            or PANEL_SCRIPT in error.text
            or any(error.rejected_with(call.answer) for call in self.calls)
        ]

    def open(self, path: str = PANEL_PATH) -> None:
        self.page.goto(self.instance.url + path, wait_until='domcontentloaded')

    def wait_panel(self) -> None:
        """Until the panel shows the device entry (or the only entry there is)."""
        try:
            self.page.wait_for_selector('#tab-general', timeout=30000)
        except Error as error:
            raise RuntimeError(
                f'the panel did not open: {self.page.url}, errors {self.errors}, '
                f'page text {self.visible_text()[:500]!r}'
            ) from error
        entry = self.instance.entry_id or self.instance.simulation_entry_id
        if entry:
            self.select_entry(entry)

    def select_entry(self, entry_id: str) -> None:
        """Choose a device at the top of the panel and wait for its data."""
        selector = self.panel.locator('.entrySelector select')
        if selector.count() and selector.input_value() != entry_id:
            selector.select_option(entry_id)
        self.wait_until(
            lambda: any(
                call.type == 'cosa_local/program/get' and call.answer and call.message['entry_id'] == entry_id
                for call in self.calls
            )
        )
        self.page.wait_for_timeout(100)  # one more frame to draw it

    def open_tab(self, name: str) -> None:
        """``general``, ``program``, ``statistics`` or ``device``."""
        self.page.click('#tab-' + name)
        self.page.wait_for_selector(f'#tab-{name}[aria-selected=true]')

    def text(self) -> str:
        """The visible text of the panel, one item per line."""
        return self.panel.evaluate("panel => panel.shadowRoot.querySelector('main').innerText")

    def visible_text(self) -> str:
        """Text of the whole Home Assistant page, through all shadow roots."""
        return self.page.evaluate(ALL_TEXT)

    def press(self, selector: str) -> None:
        """Click, and say yes if the panel asks first."""
        self.page.locator(selector).first.click()
        self.page.wait_for_timeout(50)
        if self.page.locator('#dialog').count():
            self.dialogs.append(self.page.locator('#dialog-title').inner_text())
            self.page.locator('#dialog-ok').click()

    def click(self, selector: str, *, settle: float = 0.5, timeout: float = 45) -> list[PanelCall]:
        """Click and return the commands this caused, with their answers.

        Waits until no new command came for ``settle`` seconds and all are
        answered, or until ``timeout``: an unanswered command has no answer.
        """
        first = len(self.calls)
        self.press(selector)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            before = len(self.calls)
            self.page.wait_for_timeout(settle * 1000)
            if len(self.calls) == before and all(call.answer for call in self.calls[first:]):
                break
        return [call for call in self.calls[first:] if call.type not in POLLING]

    def wait_until(self, condition: Callable[[], Any], timeout: float = 10) -> None:
        """Wait for a Python condition while browser events keep arriving."""
        deadline = time.monotonic() + timeout
        while not condition():
            if time.monotonic() > deadline:
                raise TimeoutError('condition not met in the browser')
            self.page.wait_for_timeout(50)

    def wait_text(self, text: str, timeout: float = 10) -> None:
        self.wait_until(lambda: text in self.text(), timeout)

    def call_ws(self, message: dict[str, Any]) -> Any:
        """Send any Home Assistant WebSocket command as the logged-in user."""
        try:
            return self.page.evaluate(
                "message => document.querySelector('home-assistant').hass.callWS(message)", message
            )
        except Error as error:
            raise RuntimeError(f'{message["type"]}: {error.message}') from None

    # ---- recording --------------------------------------------------------

    def _record_exception(self, error: Error) -> None:
        if str(error) != 'Object':  # printed with its content, see REJECTION
            self.errors.append(PageError('exception', str(error), error.stack or ''))

    def _record_console(self, message: ConsoleMessage) -> None:
        if message.type == 'error':
            self.errors.append(PageError('console', message.text, message.location.get('url', '')))

    def _record_calls(self, socket: WebSocket) -> None:
        waiting: dict[int, PanelCall] = {}

        def sent(frame: str | bytes) -> None:
            for message in frame_messages(frame):
                if str(message.get('type', '')).startswith('cosa_local/'):
                    waiting[message['id']] = call = PanelCall(message, time.monotonic())
                    self.calls.append(call)

        def received(frame: str | bytes) -> None:
            for message in frame_messages(frame):
                if message.get('type') == 'result' and message.get('id') in waiting:
                    call = waiting.pop(message['id'])
                    call.answer = message
                    call.seconds = round(time.monotonic() - call.sent_at, 2)

        socket.on('framesent', sent)
        socket.on('framereceived', received)


def frame_messages(frame: str | bytes) -> list[dict[str, Any]]:
    try:
        data = json.loads(frame)
    except ValueError:
        return []
    return [message for message in (data if isinstance(data, list) else [data]) if isinstance(message, dict)]


def login_script(instance: Instance, language: str) -> str:
    """Put the login and language where the Home Assistant frontend keeps them."""
    items = {'hassTokens': json.dumps(instance.tokens()), 'selectedLanguage': json.dumps(language)}
    return f"""
if (location.origin === {json.dumps(instance.url)}) {{
  for (const [key, value] of Object.entries({json.dumps(items)}))
    if (localStorage.getItem(key) === null) localStorage.setItem(key, value);
}}
{REPORT_REJECTIONS}"""
