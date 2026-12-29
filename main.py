import asyncio
import logging
import os
import shutil
from pathlib import Path
from typing import List

import dotenv
import httpx
from pydantic import BaseModel, Field

from job_runner import JobRunner


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

logger = logging.getLogger(__name__)

dotenv.load_dotenv()


# =========================
# Configuration
# =========================

PROXY_USERNAME = os.getenv("PROXY_USERNAME")
PROXY_PASSWORD = os.getenv("PROXY_PASSWORD")

BOT_URL = (os.getenv("BOT_URL") or "").rstrip("/")
ACCESS_API_KEY = os.getenv("ACCESS_API_KEY")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
ADMIN_TELEGRAM_ID=8329851134#note
   # معرّفك على تلجرام (اختياري)
TELEGRAM_API_BASE = "https://api.telegram.org"
KEEP_VIDEOS = os.getenv("KEEP_VIDEOS", "0") == "1"

PLATFORM = "tiktok"
TASK_TYPE = "report"


# =========================
# Schemas
# =========================

class CurrentTaskResponse(BaseModel):
    has_active_task: bool

    id: int | None = None
    user_telegram_id: int | None = None  # صاحب المهمة تلجرام
    target: str | None = None
    count: int | None = None
    detail: str | None = None

    platform: str | None = None
    task_type: str | None = None
    status: str | None = None


class TaskResultRequest(BaseModel):
    task_id: int = Field(gt=0)
    success_count: int = Field(ge=0)
    failed_count: int = Field(ge=0)
    notes: str | None = None


class TaskResultResponse(BaseModel):
    ok: bool
    task_id: int


# =========================
# Helpers
# =========================

def build_target_url(raw_target: str | None) -> str | None:
    target = (raw_target or "").strip()
    if not target:
        return None
    if target.startswith(("http://", "https://")):
        return target
    username = target.lstrip("@").strip()
    if not username:
        return None
    return f"https://www.tiktok.com/@{username}"


def get_attempt_count(count: int | None) -> int:
    """count = عدد العناصر المطلوب معالجتها (ليس عدد مرات التشغيل)."""
    return count if count and count > 0 else 1


# =========================
# Telegram helpers
# =========================

async def _maybe_convert_to_mp4(src: Path) -> Path | None:
    """
    يحوّل webm → mp4 باستخدام ffmpeg إن وُجد.
    يعيد مسار mp4 عند النجاح، أو None إن تعذّر التحويل.
    """
    if src.suffix.lower() == ".mp4":
        return src

    dst = src.with_suffix(".mp4")
    if dst.exists():
        return dst

    try:
        proc = await asyncio.create_subprocess_exec(
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(src),
            "-c:v", "libx264", "-preset", "veryfast",
            "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart",
            str(dst),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await proc.communicate()
        if proc.returncode == 0 and dst.exists():
            logger.info("Converted %s → %s", src.name, dst.name)
            return dst
        logger.error(
            "ffmpeg failed (%s): %s",
            proc.returncode,
            (stderr or b"").decode()[:500],
        )
    except FileNotFoundError:
        logger.warning(
            "ffmpeg not installed; will fall back to sendDocument"
        )
    except Exception:
        logger.exception("ffmpeg conversion error")

    return None


async def _send_video(
    client: httpx.AsyncClient,
    chat_id: int,
    file_path: Path,
    caption: str,
    as_document: bool = False,
) -> bool:
    """يرسل ملف فيديو عبر sendVideo أو sendDocument."""
    method = "sendDocument" if as_document else "sendVideo"
    field = "document" if as_document else "video"

    try:
        with open(file_path, "rb") as f:
            data = {"chat_id": str(chat_id), "caption": caption}
            if not as_document:
                data["supports_streaming"] = "true"
            r = await client.post(
                f"{TELEGRAM_API_BASE}/bot{TELEGRAM_BOT_TOKEN}/{method}",
                data=data,
                files={field: (file_path.name, f, "video/mp4")},
            )
        if r.status_code == 200 and r.json().get("ok"):
            logger.info(
                "Telegram %s OK: %s → chat %s",
                method, file_path.name, chat_id,
            )
            return True
        logger.error(
            "Telegram %s failed (%s): %s",
            method, r.status_code, r.text[:300],
        )
        return False
    except Exception:
        logger.exception(
            "Telegram %s exception for %s", method, file_path.name
        )
        return False


async def send_videos_to_telegram(
    chat_id: int,
    video_paths: List[str],
    caption: str = "",
) -> int:
    """
    يرسل قائمة من ملفات الفيديو إلى مستخدم تلجرام.
    يعيد عدد الفيديوهات التي أُرسلت بنجاح.

    الاستراتيجية لكل فيديو:
      1) حاول تحويله إلى mp4 (ffmpeg).
      2) إن نجح التحويل: أرسل sendVideo(mp4).
      3) إن فشل sendVideo: أعد المحاولة sendDocument(mp4).
      4) إن لم يتوفر ffmpeg: أرسل sendDocument(webm الأصلي).
    """
    if not TELEGRAM_BOT_TOKEN:
        logger.warning(
            "TELEGRAM_BOT_TOKEN not set; cannot send videos"
        )
        return 0

    if not video_paths:
        logger.info("No videos to send")
        return 0

    sent = 0
    async with httpx.AsyncClient(timeout=300.0) as tg:
        for idx, raw_path in enumerate(video_paths):
            p = Path(raw_path)
            if not p.exists():
                logger.warning("Video missing: %s", p)
                continue

            # caption كامل لأول فيديو فقط
            cap = caption if idx == 0 else ""

            mp4 = await _maybe_convert_to_mp4(p)

            if mp4 is not None:
                # نحاول sendVideo، وإن فشل نرسل كـ document
                ok = await _send_video(
                    tg, chat_id, mp4, cap, as_document=False
                )
                if not ok:
                    ok = await _send_video(
                        tg, chat_id, mp4, cap, as_document=True
                    )
            else:
                # لا يوجد ffmpeg → webm قد لا يُقبل كـ video، نرسله document
                ok = await _send_video(
                    tg, chat_id, p, cap, as_document=True
                )

            if ok:
                sent += 1

            # مهلة صغيرة لتفادي rate limit
            await asyncio.sleep(1.0)

    logger.info(
        "Telegram send summary: %s/%s video(s) sent",
        sent, len(video_paths),
    )
    return sent


# =========================
# Worker
# =========================

async def run_worker_once() -> None:

    if not BOT_URL or not ACCESS_API_KEY:
        raise ValueError("Missing BOT_URL or ACCESS_API_KEY")

    headers = {"X-API-Key": ACCESS_API_KEY}

    async with httpx.AsyncClient(
        base_url=BOT_URL,
        headers=headers,
        timeout=60.0,
    ) as client:

        # ==================================
        # 1. Get next task
        # ==================================

        logger.info(
            "Requesting task | platform=%s | task_type=%s",
            PLATFORM, TASK_TYPE,
        )

        fetch_response = await client.get(
            f"/tasks/next/{PLATFORM}/{TASK_TYPE}"
        )
        fetch_response.raise_for_status()

        task = CurrentTaskResponse.model_validate(
            fetch_response.json()
        )

        logger.info("Task response: %s", task.model_dump())

        if not task.has_active_task or task.id is None:
            logger.info("No pending tasks available.")
            return

        task_id = task.id
        target_url = build_target_url(task.target)
        accounts_to_process = get_attempt_count(task.count)
        reason = task.detail or "profile_picture"

        logger.info(
            "Received task #%s | target=%s | accounts=%s | reason=%s | tg_user=%s",
            task_id, target_url, accounts_to_process, reason,
            task.user_telegram_id,
        )

        # ==================================
        # 2. Confirm task start
        # ==================================

        logger.info("Confirming start for task #%s...", task_id)

        try:
            start_response = await client.post(
                f"/tasks/{task_id}/start"
            )
        except httpx.HTTPError:
            logger.exception(
                "Could not confirm task start. Execution cancelled."
            )
            return

        if start_response.status_code == 409:
            logger.warning("Task #%s is no longer available.", task_id)
            return

        if start_response.status_code == 404:
            logger.error("Task #%s was not found.", task_id)
            return

        start_response.raise_for_status()
        start_data = start_response.json()

        start_status = str(start_data.get("status") or "").lower()
        if not start_data.get("ok") or (
            start_status and start_status != "running"
        ):
            logger.error(
                "Server did not confirm task execution: %s", start_data
            )
            return

        logger.info("Task #%s successfully started.", task_id)

        # ==================================
        # 3. Execute task
        # ==================================

        succeeded = 0
        notes = None
        stats: dict = {}
        video_dir: str | None = None
        video_paths: List[str] = []

        if not target_url:
            logger.error(
                "Task #%s has an invalid or empty target.", task_id
            )
            notes = "Execution skipped: invalid or empty target."
        else:
            runner = JobRunner(
                url=target_url,
                reason=reason,
                proxy_username=PROXY_USERNAME,
                proxy_password=PROXY_PASSWORD,
                task_id=task_id,
                max_workers=1,
                record_video=True,  # ← تسجيل الشاشة مفعل
            )

            logger.info(
                "Executing task #%s | target=%s | accounts=%s",
                task_id, target_url, accounts_to_process,
            )

            try:
                stats = await asyncio.to_thread(
                    runner.run,
                    count=accounts_to_process,
                )
                stats = stats if isinstance(stats, dict) else {}

                succeeded = max(
                    0, int(stats.get("succeeded", 0) or 0)
                )
                succeeded = min(succeeded, accounts_to_process)

                video_paths = list(stats.get("video_paths") or [])
                video_dir = stats.get("video_dir")

                if notes is None:
                    notes = (
                        f"total={accounts_to_process} "
                        f"processed={stats.get('processed', 0)} "
                        f"succeeded={succeeded} "
                        f"failed={accounts_to_process - succeeded} "
                        f"unprocessed={stats.get('unprocessed', 0)} "
                        f"videos={len(video_paths)}"
                    )

            except Exception as exc:
                logger.exception(
                    "Execution failed for task #%s", task_id
                )
                notes = (
                    f"Execution error: {type(exc).__name__}: {exc}"
                )
                succeeded = 0

        # ==================================
        # 4. Calculate results
        # ==================================

        failed = accounts_to_process - succeeded

        logger.info(
            "Execution finished | success=%s | failed=%s | total=%s | videos=%s",
            succeeded, failed, accounts_to_process, len(video_paths),
        )

        # ==================================
        # 5. Send task result
        # ==================================

        result_request = TaskResultRequest(
            task_id=task_id,
            success_count=succeeded,
            failed_count=failed,
            notes=notes or f"total={accounts_to_process}",
        )

        logger.info("Sending result for task #%s...", task_id)

        result_response = await client.post(
            "/tasks/result",
            json=result_request.model_dump(),
        )
        result_response.raise_for_status()

        result_data = TaskResultResponse.model_validate(
            result_response.json()
        )
        logger.info("Server result: %s", result_data.model_dump())

        # ==================================
        # 6. Send videos via Telegram (best-effort)
        # ==================================

        try:
            if video_paths:
                caption = (
                    f"Task #{task_id}\n"
                    f"Target: {target_url}\n"
                    f"Success: {succeeded}/{accounts_to_process}\n"
                    f"Failed: {failed}"
                )

                # 6a) إلى صاحب المهمة
                if task.user_telegram_id:
                    await send_videos_to_telegram(
                        chat_id=task.user_telegram_id,
                        video_paths=video_paths,
                        caption=caption,
                    )
                else:
                    logger.warning(
                        "Task #%s has no user_telegram_id; skipping user delivery",
                        task_id,
                    )

                # 6b) نسخة إلى الأدمن (أنت) — قبل الحذف
                if ADMIN_TELEGRAM_ID:
                    try:
                        admin_chat_id = int(ADMIN_TELEGRAM_ID)
                    except ValueError:
                        logger.error(
                            "ADMIN_TELEGRAM_ID is not a valid integer: %r",
                            ADMIN_TELEGRAM_ID,
                        )
                        admin_chat_id = None

                    if admin_chat_id is not None and (
                        admin_chat_id != task.user_telegram_id
                    ):
                        await send_videos_to_telegram(
                            chat_id=admin_chat_id,
                            video_paths=video_paths,
                            caption="[ADMIN COPY]\n" + caption,
                        )
            else:
                logger.info(
                    "Task #%s produced no videos (processed=%s)",
                    task_id, stats.get("processed", 0),
                )
        except Exception:
            logger.exception(
                "Video delivery failed for task #%s", task_id
            )

        # ==================================
        # 7. Cleanup video dir
        # ==================================

        if video_dir and not KEEP_VIDEOS:
            try:
                shutil.rmtree(video_dir, ignore_errors=True)
                logger.info("Cleaned up video dir: %s", video_dir)
            except Exception:
                logger.exception(
                    "Failed to clean video dir: %s", video_dir
                )

        # ==================================
        # 7. Cleanup video dir
        # ==================================

        if video_dir and not KEEP_VIDEOS:
            try:
                shutil.rmtree(video_dir, ignore_errors=True)
                logger.info("Cleaned up video dir: %s", video_dir)
            except Exception:
                logger.exception(
                    "Failed to clean video dir: %s", video_dir
                )


# =========================
# Main
# =========================

if __name__ == "__main__":
    asyncio.run(run_worker_once())