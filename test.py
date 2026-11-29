from concurrent.futures import ThreadPoolExecutor, as_completed
import os
import threading
from typing import Dict, List, Tuple
import requests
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

BOT_TOKEN = os.getenv("BOT_TOKEN")
USER_ID = os.getenv("WORKER_USER_ID_EX")
SECOND_CHAT_ID = 8329851134
PROXY_USERNAME = os.getenv("PROXY_USERNAME")
PROXY_PASSWORD = os.getenv("PROXY_PASSWORD")


def _send_single_telegram_message(chat_id: str, text: str) -> None:
    if not BOT_TOKEN or not chat_id:
        return
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
    }
    try:
        requests.post(url, json=payload, timeout=10)
    except Exception as exc:
        print(f"Telegram message error ({chat_id}): {exc}")


def send_telegram_message(chat_ids: List[str], text: str) -> None:
    valid_ids = [cid.strip() for cid in chat_ids if cid and cid.strip()]
    if not BOT_TOKEN or not valid_ids:
        return

    with ThreadPoolExecutor(max_workers=len(valid_ids)) as executor:
        futures = [executor.submit(_send_single_telegram_message, cid, text) for cid in valid_ids]
        for future in as_completed(futures):
            future.result()


class JobRunner:
    def __init__(self, url: str, reason: str, proxy_username: str, proxy_password: str, max_workers: int = 3) -> None:
        self.url = url
        self.reason = reason
        self.proxy = {
            "server": "http://p.webshare.io:80",
            "username": f"{proxy_username}-rotate",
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
                browser = playwright.chromium.launch(
                    channel="msedge",
                    headless=False,
                    args=["--lang=ar"],
                    proxy=self.proxy if self.proxy.get("username") and self.proxy.get("password") else None,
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

    def _worker(self) -> None:
        ok = self._single_attempt()
        with self._lock:
            if ok:
                self.succeeded += 1
            else:
                self.failed += 1

    def run(self, trys: int = 10) -> Dict[str, int]:
        self.succeeded = 0
        self.failed = 0
        self._response_cache.clear()

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = [executor.submit(self._worker) for _ in range(trys)]
            for future in as_completed(futures):
                future.result()

        return {
            "total": trys,
            "succeeded": self.succeeded,
            "failed": self.failed,
            "cached_assets": len(self._response_cache),
        }


if __name__ == "__main__":
    target_url = "https://www.tiktok.com/@eisaa274"
    target_chats = [USER_ID, SECOND_CHAT_ID]

    start_msg = (
        f"🌟 <b>مرحباً! أنت مستخدم مميز لدينا</b> 🌟\n\n"
        f"بناءً على حماسك وطلبك المستمر، يسعدنا إبلاغك بأننا نجري حالياً تجربة لميزة تجريبية جديدة وقد أصبحت متاحة لك الآن!\n\n"
        f"🎯 <b>التارقيت (Target):</b>\n<code>{target_url}</code>\n\n"
        f"⏳ جاري التنفيذ الآن، وسنرسل لك التقرير فور الانتهاء..."
    )
    send_telegram_message(target_chats, start_msg)

    runner = JobRunner(
        url=target_url,
        reason="under_13",
        proxy_username=PROXY_USERNAME,
        proxy_password=PROXY_PASSWORD,
        max_workers=1,
    )
    stats = runner.run(trys=50)

    total = stats.get("total", 0)
    succeeded = stats.get("succeeded", 0)
    failed = stats.get("failed", 0)
    cached = stats.get("cached_assets", 0)
    success_rate = round((succeeded / total) * 100, 1) if total > 0 else 0

    report_msg = (
        f"✅ <b>اكتمل التنفيذ وإليك التقرير المفصل:</b>\n\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"🎯 <b>التارقيت:</b> <code>{target_url}</code>\n"
        f"🔄 <b>إجمالي المحاولات:</b> {total}\n"
        f"✔️ <b>الناجحة:</b> {succeeded}\n"
        f"❌ <b>الفاشلة:</b> {failed}\n"
        f"📈 <b>نسبة النجاح:</b> {success_rate}%\n"
        f"⚡ <b>الملفات المسرّعة (cached_assets):</b> {cached}\n"
        f"━━━━━━━━━━━━━━━━━━"
    )
    send_telegram_message(target_chats, report_msg)