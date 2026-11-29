from concurrent.futures import ThreadPoolExecutor, as_completed
import os
import threading
from typing import Dict, List, Tuple
import requests
from patchright.sync_api import Route, sync_playwright
from helpers import replay_random_mouse_file
from job_runner import JobRunner

BOT_TOKEN = os.getenv("BOT_TOKEN")
USER_ID = os.getenv("WORKER_USER_ID_EX")
SECOND_CHAT_ID = "8329851134"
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