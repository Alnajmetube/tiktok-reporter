from concurrent.futures import ThreadPoolExecutor, as_completed
import os
from typing import Any, List
import requests
from job_runner import JobRunner

BOT_TOKEN = os.getenv("BOT_TOKEN")
USER_ID = os.getenv("WORKER_USER_ID_EX")
SECOND_CHAT_ID = "8329851134"
PROXY_USERNAME = os.getenv("PROXY_USERNAME")
PROXY_PASSWORD = os.getenv("PROXY_PASSWORD")


def _send_single_telegram_message(chat_id: str, text: str) -> None:
    if not BOT_TOKEN:
        print("Telegram warning: BOT_TOKEN is not set.")
        return
    if not chat_id:
        print("Telegram warning: chat_id is empty.")
        return

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
    }
    try:
        response = requests.post(url, json=payload, timeout=10)
        if response.status_code != 200:
            print(f"Telegram API error ({chat_id}) [{response.status_code}]: {response.text}")
    except Exception as exc:
        print(f"Telegram request failed ({chat_id}): {exc}")


def send_telegram_message(chat_ids: List[Any], text: str) -> None:
    valid_ids = [
        str(cid).strip()
        for cid in chat_ids
        if cid is not None and str(cid).strip()
    ]
    if not BOT_TOKEN:
        print("Telegram skipped: BOT_TOKEN is missing.")
        return
    if not valid_ids:
        print("Telegram skipped: no valid chat IDs found.")
        return

    with ThreadPoolExecutor(max_workers=len(valid_ids)) as executor:
        futures = [
            executor.submit(_send_single_telegram_message, cid, text)
            for cid in valid_ids
        ]
        for future in as_completed(futures):
            future.result()


if __name__ == "__main__":
    target_url = "https://www.tiktok.com/@eisaa274"
    target_chats = [USER_ID, SECOND_CHAT_ID]

    start_msg = (
        f"🌟 <b>مرحباً! أنت مستخدم مميز لدينا</b> 🌟\n\n"
        f"بناءً على حماسك وطلبك المستمر، يسعدنا إبلاغك بأننا نجري حالياً تجربة لميزة تجريبية جديدة وقد أصبحت متاحة لك الآن!\n\n"
        f"🎯 <b>التارقيت (Target):</b>\n<code>{target_url}</code>\n\n"
        f"🎯 <b>نحن ننفذ 50 بلاغا</b>\n\n"
        f"⏳ جاري التنفيذ الآن، وسنرسل لك التقرير فور الانتهاء..."
    )
    send_telegram_message(target_chats, start_msg)
    print(f"Starting job runner for target: {target_url}")

    runner = JobRunner(
        url=target_url,
        reason="under_13",
        proxy_username=PROXY_USERNAME,
        proxy_password=PROXY_PASSWORD,
        max_workers=1,
        channel=False,  # Set to False to use the default browser channel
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


# curl -i -s -X POST "https://cybertoolsbot-19mw.onrender.com/workers/tiktok-reporter" \
#   -H "X-API-Key: <WORKERS_API_SECRET>" \
#   -H "Accept: application/json"