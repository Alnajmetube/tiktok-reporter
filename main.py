import asyncio
import os
import logging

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

PLATFORM = "tiktok"
TASK_TYPE = "report"


# =========================
# Schemas
# =========================

class CurrentTaskResponse(BaseModel):
    has_active_task: bool

    id: int | None = None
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
    """
    تحويل اسم المستخدم أو الرابط إلى رابط حساب TikTok.
    """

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
    return count if count and count > 0 else 1


# =========================
# Worker
# =========================

async def run_worker_once() -> None:

    if not BOT_URL or not ACCESS_API_KEY:
        raise ValueError(
            "Missing BOT_URL or ACCESS_API_KEY"
        )

    headers = {
        "X-API-Key": ACCESS_API_KEY
    }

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
            PLATFORM,
            TASK_TYPE,
        )

        fetch_response = await client.get(
            f"/tasks/next/{PLATFORM}/{TASK_TYPE}"
        )

        fetch_response.raise_for_status()

        task = CurrentTaskResponse.model_validate(
            fetch_response.json()
        )

        logger.info(
            "Task response: %s",
            task.model_dump(),
        )

        if not task.has_active_task or task.id is None:
            logger.info("No pending tasks available.")
            return

        task_id = task.id

        target_url = build_target_url(task.target)

        attempts = get_attempt_count(task.count)

        reason = task.detail or "profile_picture"

        logger.info(
            "Received task #%s | target=%s | count=%s | reason=%s",
            task_id,
            target_url,
            attempts,
            reason,
        )

        # ==================================
        # 2. Confirm task start
        # ==================================

        logger.info(
            "Confirming start for task #%s...",
            task_id,
        )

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
            logger.warning(
                "Task #%s is no longer available.",
                task_id,
            )
            return

        if start_response.status_code == 404:
            logger.error(
                "Task #%s was not found.",
                task_id,
            )
            return

        start_response.raise_for_status()

        start_data = start_response.json()

        start_status = str(
            start_data.get("status") or ""
        ).lower()

        if not start_data.get("ok") or (
            start_status and start_status != "running"
        ):
            logger.error(
                "Server did not confirm task execution: %s",
                start_data,
            )
            return

        logger.info(
            "Task #%s successfully started.",
            task_id,
        )

        # ==================================
        # 3. Execute task
        # ==================================

        succeeded = 0
        notes = None

        if not target_url:
            logger.error(
                "Task #%s has an invalid or empty target.",
                task_id,
            )

            notes = "Execution skipped: invalid or empty target."

        else:
            runner = JobRunner(
                url=target_url,
                reason=reason,
                proxy_username=PROXY_USERNAME,
                proxy_password=PROXY_PASSWORD,
                max_workers=1,
            )

            logger.info(
                "Executing task #%s | target=%s | attempts=%s",
                task_id,
                target_url,
                attempts,
            )

            try:
                stats = await asyncio.to_thread(
                    runner.run,
                    trys=attempts,
                )

                stats = stats if isinstance(stats, dict) else {}

                succeeded = max(
                    0,
                    int(stats.get("succeeded", 0) or 0),
                )

                succeeded = min(succeeded, attempts)

            except Exception as exc:
                logger.exception(
                    "Execution failed for task #%s",
                    task_id,
                )

                notes = (
                    f"Execution error: {type(exc).__name__}: {exc}"
                )

                succeeded = 0

        # ==================================
        # 4. Calculate results
        # ==================================

        failed = attempts - succeeded

        logger.info(
            "Execution finished | success=%s | failed=%s | total=%s",
            succeeded,
            failed,
            attempts,
        )

        # ==================================
        # 5. Send task result
        # ==================================

        result_request = TaskResultRequest(
            task_id=task_id,
            success_count=succeeded,
            failed_count=failed,
            notes=notes or f"total={attempts}",
        )

        logger.info(
            "Sending result for task #%s...",
            task_id,
        )

        result_response = await client.post(
            "/tasks/result",
            json=result_request.model_dump(),
        )

        result_response.raise_for_status()

        result_data = TaskResultResponse.model_validate(
            result_response.json()
        )

        logger.info(
            "Server result: %s",
            result_data.model_dump(),
        )


# =========================
# Main
# =========================

if __name__ == "__main__":
    asyncio.run(run_worker_once())