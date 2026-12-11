import logging
import os
import time
from django.contrib.messages.api import success
from dotenv import load_dotenv

import asyncio
from typing import Any

import httpx
from patchright.sync_api import (
    sync_playwright,
    Page,
    Error as PlaywrightError,
    TimeoutError as PlaywrightTimeoutError,
)

from helpers import close_darg, replay_random_mouse_file
load_dotenv()
logging.basicConfig(
    level=logging.INFO,
    format=(
        "%(asctime)s | %(levelname)-8s | "
        "%(name)s | %(message)s"
    )
)
logger = logging.getLogger("worker")

BOT_URL = os.getenv("BOT_URL").rstrip("/")
ACCESS_API_KEY = os.getenv("ACCESS_API_KEY")

logger.info("platform: tiktok, task_type: followers")
#WITHOUT_CHANNEL: True
without_channel = bool(os.getenv("WITHOUT_CHANNEL", "false").lower() == "true")
PLATFORM = "tiktok"
TASK_TYPE = "followers"


# ===================== API helpers =====================

def _headers() -> dict[str, str]:
    return {"X-API-Key": ACCESS_API_KEY}


def api_next_task() -> dict | None:
    with httpx.Client(timeout=30) as client:
        r = client.get(
            f"{BOT_URL}/tasks/next/{PLATFORM}/{TASK_TYPE}",
            headers=_headers(),
        )
        r.raise_for_status()
        return r.json() or None


def api_start_task(task_id: int) -> dict:
    with httpx.Client(timeout=30) as client:
        r = client.post(
            f"{BOT_URL}/tasks/{task_id}/start",
            headers=_headers(), timeout=30,
        )
        r.raise_for_status()
    return r.json()


def api_not_followed_accounts(
    task_id:int,
    count: int,
    offset: int = 0,
) -> list[dict]:
    with httpx.Client(timeout=30) as client:
        r = client.get(
            f"{BOT_URL}/accounts/not-interacted",
            params={
                "task_id": task_id,
                "limit": count,
                "offset": offset,
            },
            headers=_headers(), timeout=30,
        )
        r.raise_for_status()
        data = r.json()
        return data if isinstance(data, list) else []


def api_update_cookies(
    account_id: int,
    cookies: list[dict],
) -> None:
    with httpx.Client(timeout=30) as client:
        r = client.put(
            f"{BOT_URL}/accounts/{account_id}/cookies",
            headers=_headers(),
            json={"cookies": cookies},
            timeout=30,
        )
        r.raise_for_status()


def api_register_interaction(
    account_id: int,
    task_id: int,
) -> None:
    with httpx.Client(timeout=30) as client:
        r = client.post(
            f"{BOT_URL}/accounts/{account_id}/interactions",
            headers=_headers(),
            json={"task_id": task_id},
            timeout=30,
        )
        r.raise_for_status()


def api_send_result(
    task_id: int,
    success_count: int,
    failed_count: int,
    notes: str | None = None,
) -> dict:
    with httpx.Client(timeout=30) as client:
        r = client.post(
            f"{BOT_URL}/tasks/result",
            headers=_headers(),
            json={
                "task_id": task_id,
                "success_count": success_count,
                "failed_count": failed_count,
                "notes": notes,
            },
            timeout=30,
        )
        r.raise_for_status()
        return r.json()


# ===================== Cookies =====================

def normalize_cookies(cookies: Any) -> list[dict]:
    """يحوّل الكوكيز (dict أو list) إلى الشكل الذي يقبله Playwright."""
    if not cookies:
        return []

    out: list[dict] = []

    if isinstance(cookies, dict):  # {name: value}
        for name, value in cookies.items():
            out.append({
                "name": name, "value": str(value),
                "domain": ".tiktok.com", "path": "/",
            })
        return out

    for c in cookies:
        if not isinstance(c, dict):
            continue
        name, value = c.get("name"), c.get("value")
        if not name or value is None:
            continue
        nc = {
            "name": name,
            "value": str(value),
            "domain": c.get("domain") or ".tiktok.com",
            "path": c.get("path") or "/",
        }
        exp = c.get("expires")
        if isinstance(exp, (int, float)) and exp > 0:
            nc["expires"] = float(exp)
        if "httpOnly" in c:
            nc["httpOnly"] = bool(c["httpOnly"])
        if "secure" in c:
            nc["secure"] = bool(c["secure"])
        ss = c.get("sameSite")
        if ss in ("Strict", "Lax", "None"):
            nc["sameSite"] = ss
        out.append(nc)

    return out

def check_account(
    page: Page,
    timeout: int = 15000,
    retries: int = 2,
) -> bool | None:

    not_found_texts = (
        "تعذر العثور على هذا الحساب",
        "couldn't find this account",
        "couldn't find this user",
        "account not found",
    )

    profile_selector = (
        '[data-e2e="user-title"]'
    )

    for attempt in range(retries + 1):

        try:
            if page.is_closed():
                return None

            if not page.evaluate("() => navigator.onLine"):
                return None

            # انتظار تحميل بيانات الحساب
            page.wait_for_load_state(
                "domcontentloaded",
                timeout=timeout,
            )

            # فحص نص الصفحة
            body = page.locator("body").inner_text(
                timeout=5000
            )

            body_lower = body.casefold()

            # فحص رسائل عدم وجود الحساب
            if any(
                text.casefold() in body_lower
                for text in not_found_texts
            ):
                return False

            # فحص وجود عنوان الحساب
            profile = page.locator(profile_selector)

            if profile.count() > 0 and profile.first.is_visible():
                username = page.locator(
                    '[data-e2e="user-title"]'
                ).first.inner_text().strip()

                if username:
                    return True

            # لم نجد دليلاً كافياً
            if attempt < retries:
                time.sleep(2)
                continue

            return None

        except PlaywrightTimeoutError:
            if attempt < retries:
                time.sleep(2)
                continue
            return None

        except PlaywrightError as e:
            logger.error(f"check_account error: {e}")
            return None

    return None


def click_follow_button(
    page: Page,
    timeout: int = 60000,
    click_timeout: int = 15000,
    retry_delay: float = 2,
) -> bool | None:
    start_time = time.monotonic()
    deadline = start_time + timeout / 1000

    follow_btn = page.locator('.user-profile-header [data-e2e="follow-button"]')
    followed_btn = page.locator(
        '.user-profile-header '
        'button[data-e2e="follow-button"][aria-label^="أتابعه"]'
    )

    clicked = False
    net_problem = False

    while time.monotonic() < deadline:
        if page.is_closed():
            return None
        remaining_ms = max(1, int((deadline - time.monotonic()) * 1000))

        try:
            if not page.evaluate("() => navigator.onLine"):
                net_problem = True
                time.sleep(retry_delay)
                continue

            if followed_btn.is_visible():
                return True

            if not clicked:
                try:
                    follow_btn.wait_for(
                        state="visible", timeout=min(5000, remaining_ms),
                    )
                except PlaywrightTimeoutError:
                    time.sleep(retry_delay)
                    continue

                if followed_btn.is_visible():
                    return True

                clicked = True
                try:
                    follow_btn.click(
                        timeout=min(
                            click_timeout,
                            max(1, int((deadline - time.monotonic()) * 1000)),
                        )
                    )
                except PlaywrightError:
                    pass
            else:
                try:
                    followed_btn.wait_for(
                        state="visible", timeout=min(3000, remaining_ms),
                    )
                    return True
                except PlaywrightTimeoutError:
                    time.sleep(retry_delay)

        except PlaywrightError:
            net_problem = True
            time.sleep(retry_delay)
        except Exception:
            return None

    return None if net_problem else (False if clicked else None)


# ===================== التدفق الرئيسي =====================

def run():
    task = api_next_task()

    if task is None or task.get("has_active_task") is not True:
        logger.info("No active task found.")
        return

    task_id = task["id"]
    target_username = task["target"].lstrip("@")
    count = task["count"]

    #start task
    api_start_task(task_id=task_id)

    with sync_playwright() as p:
        if without_channel:
            logger.info("open browser without channel")
            browser = p.chromium.launch(
                headless=False,
                args=[
                    "--lang=ar",
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                    "--window-size=1365,768",
                ],
            )
        else:
            browser = p.chromium.launch(
                headless=False,
                channel="msedge",
                args=["--lang=ar"],
            )

        try:
            # تحقق اولي قبل البدء من ان الحساب موجود ام لا
            page = browser.new_page(locale="ar", user_agent="Mozilla/5.0 ...")
            page.goto(f"https://www.tiktok.com/@{target_username}", wait_until="domcontentloaded")
            replay_random_mouse_file(page)
            if not check_account(page):
                logger.warning("[-]Target user not found")
                api_send_result(task_id=task_id, success_count=0, failed_count=count, notes="الهف غير موجود ربما")
                return
            not_interacted = api_not_followed_accounts(task_id, count)
            success = 0
            for account in not_interacted:
                account_id = account["id"]

                context = browser.new_context(
                    locale="ar",
                    user_agent=account.get("user_agent") or "Mozilla/5.0 ..."
                )

                try:
                    page = context.new_page()

                    # تحميل جلسة الحساب المصرح بها
                    page.add_cookies(normalize_cookies(account.get("cookies", [])))
                    # والتحقق من صلاحيتها قبل الاستخدام

                    page.goto(
                        f"https://www.tiktok.com/@{target_username}",
                        wait_until="domcontentloaded",
                    )

                    if not check_account(page):
                        logger.warning("[-]Target user not found")
                        continue
                    replay_random_mouse_file(page)
                    close_darg(page)
                    follow = click_follow_button(page)
                    if follow:
                        success += 1
                        api_register_interaction(account_id=account_id, task_id=task_id)

                    new_cookies = context.cookies()
                    api_update_cookies(account_id, new_cookies)
                finally:
                    context.close()

            api_send_result(task_id=task_id, success_count=success, failed_count=(count - success), notes="الهدف غير موجود")

        finally:
            browser.close()

if __name__ == "__main__":
    run()