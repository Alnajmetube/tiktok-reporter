from concurrent.futures import ThreadPoolExecutor, as_completed
import logging
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Dict, List, Tuple

import httpx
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

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(threadName)s | %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)

logger = logging.getLogger("BrowserDebug")

BOT_URL = (os.getenv("BOT_URL") or "").rstrip("/")
ACCESS_API_KEY = os.getenv("ACCESS_API_KEY")


def _headers() -> dict[str, str]:
    return {"X-API-Key": ACCESS_API_KEY}


def api_not_followed_accounts(
    task_id: int,
    count: int,
    offset: int = 0,
) -> list[dict]:
    with httpx.Client(timeout=30) as client:
        r = client.get(
            f"{BOT_URL}/accounts/not-interacted",
            params={"task_id": task_id, "limit": count, "offset": offset},
            headers=_headers(),
            timeout=30,
        )
        r.raise_for_status()
        data = r.json()
        return data if isinstance(data, list) else []


class JobRunner:
    """
    ينفّذ مهمة "إبلاغ" على عدد محدد من الحسابات.

    المصطلحات:
      - count:       العدد الإجمالي للعناصر المطلوب معالجتها (ليس عدد العمال).
      - processed:   عدد الحسابات التي تم جلبها من API ومحاولة معالجتها.
      - succeeded:   عدد التقارير الناجحة.
      - failed:      عدد التقارير الفاشلة (بعد المحاولة).
      - unprocessed: عدد العناصر التي لم تتوفر أصلاً (count - processed).

    تسجيل الفيديو:
      - عند record_video=True، يُسجَّل فيديو لكل Browser Context (أي لكل حساب).
      - تُجمع المسارات في stats["video_paths"]، والمجلد في stats["video_dir"].
      - المسؤول عن تنظيف video_dir هو المستدعي (worker_main).
    """

    def __init__(
        self,
        url: str,
        reason: str,
        proxy_username: str,
        proxy_password: str,
        task_id: int,
        max_workers: int = 3,
        channel: bool = False,
        record_video: bool = True,
    ) -> None:
        self.url = url
        self.reason = reason
        self.channel = channel
        self.task_id = task_id
        self.record_video = record_video

        self.proxy = {
            "server": "http://p.webshare.io:80",
            "username": f"{proxy_username}",
            "password": proxy_password,
        }
        self.max_workers = max_workers
        self._stats_lock = threading.Lock()
        self._cache_lock = threading.Lock()

        self._response_cache: Dict[str, Tuple[int, Dict[str, str], bytes]] = {}

        self._video_dir: str | None = None
        self._video_paths: List[str] = []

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

    # ---------------------------------------------------------------
    # كاش الموارد الثابتة
    # ---------------------------------------------------------------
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

    # ---------------------------------------------------------------
    # معالجة حساب واحد داخل Context مستقل
    # ---------------------------------------------------------------
    def _process_account(self, browser, account: dict) -> None:
        """
        يعالج حساباً واحداً داخل Browser Context مستقل.
        - يُغلق الـ Context دائماً في finally.
        - يسجّل فيديو للحساب إن كان record_video مفعلاً.
        - لا يرفع استثناءات أبداً (كل شيء يُسجَّل ويُحسب).
        """
        context = None
        account_id = account.get("id")
        ok = False
        video_path: str | None = None

        try:
            context_kwargs = {
                "locale": "ar",
                "user_agent": account.get("user_agent") or "Mozilla/5.0",
            }
            if self.record_video and self._video_dir:
                context_kwargs["record_video_dir"] = self._video_dir

            context = browser.new_context(**context_kwargs)
            context.route("**/*", self._handle_route)
            page = context.new_page()

            # التقاط مسار الفيديو قبل الإغلاق (بعد الإغلاق لا يمكن الوصول للـ page)
            if self.record_video and self._video_dir:
                try:
                    if page.video:
                        video_path = page.video.path()
                except Exception:
                    logger.exception(
                        "Could not capture video path for account %s",
                        account_id,
                    )
                    video_path = None

            page.set_default_timeout(8000)
            page.goto(self.url, wait_until="domcontentloaded")

            replay_random_mouse_file(page)

            report_fn = self.reasons_set.get(self.reason)
            if report_fn is None:
                logger.error(
                    "Unknown reason '%s' for account %s",
                    self.reason,
                    account_id,
                )
            else:
                ok = bool(report_fn(page))

        except Exception as exc:
            logger.exception("Account %s failed: %s", account_id, exc)
            ok = False

        finally:
            if context is not None:
                try:
                    context.close()  # يُنهي الفيديو ويكتبه إلى video_path
                except Exception:
                    logger.exception(
                        "Error closing context for account %s",
                        account_id,
                    )

            # التحقق من وجود الفيديو بعد الإغلاق
            if video_path:
                try:
                    if Path(video_path).exists():
                        with self._stats_lock:
                            self._video_paths.append(video_path)
                    else:
                        logger.warning(
                            "Video file missing after close: %s",
                            video_path,
                        )
                except Exception:
                    logger.exception("Video verification failed: %s", video_path)

            with self._stats_lock:
                if ok:
                    self.succeeded += 1
                    logger.info("Account %s | SUCCESS", account_id)
                else:
                    self.failed += 1
                    logger.warning("Account %s | FAILED", account_id)

    # ---------------------------------------------------------------
    # عامل: متصفح واحد يعالج دفعة من الحسابات
    # ---------------------------------------------------------------
    def _worker(self, accounts: List[dict]) -> None:
        if not accounts:
            return

        browser = None
        try:
            with sync_playwright() as playwright:
                try:
                    if self.channel is True:
                        browser = playwright.chromium.launch(
                            channel="msedge",
                            headless=False,
                            args=["--lang=ar"],
                        )
                    else:
                        browser = playwright.chromium.launch(
                            headless=False,
                            args=["--lang=ar"],
                        )
                except Exception as exc:
                    logger.exception(
                        "Browser launch failed for %s account(s): %s",
                        len(accounts),
                        exc,
                    )
                    with self._stats_lock:
                        self.failed += len(accounts)
                    return

                for account in accounts:
                    self._process_account(browser, account)

        except Exception as exc:
            logger.exception("Browser worker crashed: %s", exc)

        finally:
            if browser is not None:
                try:
                    browser.close()
                except Exception:
                    logger.exception("Error closing browser")

    # ---------------------------------------------------------------
    # نقطة الدخول: معالجة count من الحسابات
    # ---------------------------------------------------------------
    def run(self, count: int) -> Dict[str, object]:
        self.succeeded = 0
        self.failed = 0
        self._video_paths.clear()
        self._response_cache.clear()
        self._video_dir = None

        count = max(0, int(count))

        if count == 0:
            logger.warning("run() called with count=0; nothing to do")
            return {
                "total": 0,
                "processed": 0,
                "succeeded": 0,
                "failed": 0,
                "unprocessed": 0,
                "cached_assets": 0,
                "video_paths": [],
                "video_dir": None,
            }

        # إنشاء مجلد الفيديو إن كان التسجيل مفعلاً
        if self.record_video:
            try:
                self._video_dir = tempfile.mkdtemp(
                    prefix=f"task{self.task_id}_video_"
                )
                logger.info("Video dir created: %s", self._video_dir)
            except Exception:
                logger.exception(
                    "Failed to create video dir; recording disabled"
                )
                self._video_dir = None

        # 1) جلب الحسابات مرة واحدة
        logger.info(
            "Requesting up to %s account(s) for task #%s",
            count,
            self.task_id,
        )
        accounts = api_not_followed_accounts(self.task_id, count)
        if not isinstance(accounts, list):
            accounts = []
        accounts = accounts[:count]

        processed = len(accounts)
        unprocessed = count - processed

        logger.info(
            "Fetched %s account(s) | requested=%s | unprocessed=%s",
            processed,
            count,
            unprocessed,
        )

        # 2) توزيع الحسابات على العمال
        if accounts:
            workers = max(1, min(self.max_workers, processed))
            batches = [accounts[i::workers] for i in range(workers)]
            batches = [b for b in batches if b]

            logger.info(
                "Starting %s worker(s) for %s account(s)",
                len(batches),
                processed,
            )

            with ThreadPoolExecutor(max_workers=workers) as executor:
                futures = [
                    executor.submit(self._worker, batch)
                    for batch in batches
                ]
                for future in as_completed(futures):
                    try:
                        future.result()
                    except Exception:
                        logger.exception("Worker future raised")
        else:
            logger.warning(
                "No accounts available for task #%s", self.task_id
            )

        # 3) مصالحة
        accounted = self.succeeded + self.failed
        if accounted < processed:
            missing = processed - accounted
            logger.warning(
                "Reconciling %s uncounted account(s) as failed", missing
            )
            with self._stats_lock:
                self.failed += missing

        # 4) الإحصائيات النهائية
        stats = {
            "total": count,
            "processed": processed,
            "succeeded": self.succeeded,
            "failed": self.failed,
            "unprocessed": unprocessed,
            "cached_assets": len(self._response_cache),
            "video_paths": list(self._video_paths),
            "video_dir": self._video_dir,
        }

        logger.info("Worker execution finished | Stats: %s", stats)
        return stats