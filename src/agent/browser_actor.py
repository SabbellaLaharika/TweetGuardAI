"""Playwright browser automation actor with persistent session state."""

import logging
import os
from pathlib import Path
from typing import Optional

from playwright.sync_api import BrowserContext, Error as PlaywrightError, Page, sync_playwright

logger = logging.getLogger(__name__)


class SocialMediaActor:
    """Executes login and tweet posting via Playwright against the mock social server."""

    def __init__(
        self,
        state_file: Optional[str] = None,
        base_url: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        headless: bool = True,
        timeout_ms: int = 15000,
    ) -> None:
        self.state_file = Path(
            state_file or os.getenv("BROWSER_STATE_PATH", "data/browser_state.json")
        )
        self.base_url = (
            base_url or os.getenv("MOCK_SOCIAL_URL", "http://localhost:8080")
        ).rstrip("/")
        self.username = username if username is not None else os.getenv("MOCK_USERNAME", "testuser")
        self.password = password if password is not None else os.getenv("MOCK_PASSWORD", "testpassword")
        self.headless = headless
        self.timeout_ms = timeout_ms

    def setup_session(self, context: BrowserContext, page: Page) -> None:
        """Log in via /login and persist Playwright storage state to disk."""
        login_url = f"{self.base_url}/login"
        logger.info("No browser state found at %s; logging in at %s", self.state_file, login_url)

        response = page.goto(login_url, wait_until="domcontentloaded", timeout=self.timeout_ms)
        if response is None or response.status >= 400:
            status = response.status if response else "no response"
            raise RuntimeError(f"Failed to load login page {login_url}: status={status}")

        page.wait_for_selector("#username", timeout=self.timeout_ms)
        page.wait_for_selector("#password", timeout=self.timeout_ms)
        page.wait_for_selector("#login-btn", timeout=self.timeout_ms)

        page.fill("#username", self.username)
        page.fill("#password", self.password)

        with page.expect_navigation(wait_until="domcontentloaded", timeout=self.timeout_ms):
            page.click("#login-btn")

        if "error=invalid" in page.url:
            raise RuntimeError("Login failed: mock social server rejected credentials.")

        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        context.storage_state(path=str(self.state_file))
        logger.info("Saved Playwright session state to %s", self.state_file)

    def post_content(self, text: str) -> bool:
        """Post tweet text using saved session state when available.

        Raises RuntimeError on any login, selector, or network failure.
        """
        if not text or not text.strip():
            raise ValueError("Cannot post empty tweet text.")

        compose_url = f"{self.base_url}/compose/tweet"

        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=self.headless)
                try:
                    if self.state_file.exists():
                        logger.info("Loading existing browser state from %s", self.state_file)
                        context = browser.new_context(storage_state=str(self.state_file))
                        page = context.new_page()
                    else:
                        context = browser.new_context()
                        page = context.new_page()
                        self.setup_session(context, page)

                    response = page.goto(
                        compose_url,
                        wait_until="domcontentloaded",
                        timeout=self.timeout_ms,
                    )
                    if response is None or response.status >= 400:
                        status = response.status if response else "no response"
                        raise RuntimeError(
                            f"Failed to load compose page {compose_url}: status={status}"
                        )

                    page.wait_for_selector("#tweet-text", timeout=self.timeout_ms)
                    page.wait_for_selector("#post-btn", timeout=self.timeout_ms)

                    page.fill("#tweet-text", text)
                    with page.expect_navigation(
                        wait_until="domcontentloaded",
                        timeout=self.timeout_ms,
                    ):
                        page.click("#post-btn")

                    success_el = page.query_selector("#post-success")
                    if success_el is None:
                        raise RuntimeError(
                            f"Post confirmation (#post-success) not found at {page.url}"
                        )

                    logger.info("Successfully posted tweet via Playwright.")
                    return True
                finally:
                    browser.close()
        except PlaywrightError as exc:
            raise RuntimeError(f"Playwright execution failed: {exc}") from exc
