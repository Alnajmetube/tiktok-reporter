from concurrent.futures import ThreadPoolExecutor, as_completed
import logging
import sys
import time

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(threadName)s | %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("browser_debug.log", encoding="utf-8"),
    ],
)

logger = logging.getLogger("BrowserDebug")

import threading
from typing import Dict, Tuple
from patchright.sync_api import Route, sync_playwright
from helpers import replay_random_mouse_file
from reports_resons import (
    report_impersonation,
    report_lees_13,
    report_inappropriate_content_prfile_picture,
    report_inappropriate_content_nikname,
    report_inappropriate_content_username,
    report_inappropriate_content_cv,
    report_inappropriate_content_link,
    report_inappropriate_content_bg_img,
)
class JobRunner:
    def __init__(self, url: str, reason: str, proxy_username: str, proxy_password: str, max_workers: int = 3, channel=False) -> None:
        self.url = url
        self.reason = reason
        self.channel = channel
        self.proxy = {
            "server": "http://p.webshare.io:80",
            "username": f"{proxy_username}",
            "password": proxy_password,
        }
        self.max_workers = max_workers
        self._lock = threading.Lock()
        self._cache_lock = threading.Lock()
        # تخزين: (status, headers, body) لكل رابط ثابت
        self._response_cache: Dict[str, Tuple[int, Dict[str, str], bytes]] = {}
        self.succeeded = 0
        self.failed = 0

        self.reasons_set = {
            "impersonation": report_impersonation,
            "under_13": report_lees_13,
            "profile_picture": report_inappropriate_content_prfile_picture,
            "nickname": report_inappropriate_content_nikname,
            "username": report_inappropriate_content_username,
            "cv": report_inappropriate_content_cv,
            "link": report_inappropriate_content_link,
            "bg_img": report_inappropriate_content_bg_img,
        }

    def _handle_route(self, route: Route) -> None:
        request = route.request
        cacheable_types = {"script", "stylesheet", "image", "font"}
        if request.method != "GET" or request.resource_type not in cacheable_types:
            try:
                route.continue_()
            except Exception:
                pass
            return

        req_url = request.url
        with self._cache_lock:
            cached = self._response_cache.get(req_url)

        if cached is not None:
            status, headers, body = cached
            try:
                route.fulfill(status=status, headers=headers, body=body)
            except Exception:
                pass
            return

        try:
            response = route.fetch()
            body = response.body()
            headers = dict(response.headers)
            with self._cache_lock:
                self._response_cache[req_url] = (response.status, headers, body)
            route.fulfill(status=response.status, headers=headers, body=body)
        except Exception:
            try:
                route.continue_()
            except Exception:
                pass

    def _single_attempt(self) -> bool:
        try:
            with sync_playwright() as playwright:
                if self.channel is True:
                    browser = playwright.chromium.launch(
                        channel="msedge",
                        headless=False,
                        args=["--lang=ar"],
                        #proxy=self.proxy if self.proxy.get("username") and self.proxy.get("password") else None,
                    )
                else:
                    browser = playwright.chromium.launch(
                        headless=False,
                        args=["--lang=ar"],
                        #proxy=self.proxy if self.proxy.get("username") and self.proxy.get("password") else None,
                    )
                try:
                    context = browser.new_context(locale="ar")
                    context.route("**/*", self._handle_route)
                    page = context.new_page()
                    page.set_default_timeout(8000)

                    page.goto(self.url, wait_until="domcontentloaded")

                    # human effects
                    replay_random_mouse_file(page)
                    return self.reasons_set.get(self.reason)(page)
                finally:
                    try:
                        context.close()
                    except Exception:
                        pass
                    try:
                        browser.close()
                    except Exception:
                        pass
        except Exception as exc:
            print(f"Attempt failed: {exc}")
            return False
        
    def _worker(self, attempt_number: int) -> None:
        started = time.perf_counter()
        logger.info("[Attempt %s] Started", attempt_number)

        try:
            ok = self._single_attempt()
        except Exception:
            logger.exception("[Attempt %s] Unexpected error", attempt_number)
            ok = False

        elapsed = time.perf_counter() - started

        with self._lock:
            if ok:
                self.succeeded += 1
                logger.info(
                    "[Attempt %s] Finished | SUCCESS | %.2fs",
                    attempt_number,
                    elapsed,
                )
            else:
                self.failed += 1
                logger.warning(
                    "[Attempt %s] Finished | FAILED | %.2fs",
                    attempt_number,
                    elapsed,
                )


    def run(self, trys: int = 10) -> Dict[str, int]:
        self.succeeded = 0
        self.failed = 0
        self._response_cache.clear()

        logger.info("Starting %s worker tasks", trys)

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = [
                executor.submit(self._worker, attempt_number)
                for attempt_number in range(1, trys + 1)
            ]

            for future in as_completed(futures):
                future.result()

        stats = {
            "total": trys,
            "succeeded": self.succeeded,
            "failed": self.failed,
            "cached_assets": len(self._response_cache),
        }

        logger.info("Worker execution finished | Stats: %s", stats)

        return stats