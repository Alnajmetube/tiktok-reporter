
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

proxy_username = os.getenv("PROXY_USERNAME")
proxy_password = os.getenv("PROXY_PASSWORD")

bot_url = (os.getenv("BOT_URL") or "").rstrip("/")
workers_api_secret = os.getenv("WORKERS_API_SECRET")


class CurrentTaskResponse(BaseModel):
    has_active_task: bool
    id: int | None = None
    target: str | None = None
    count: int | None = None
    detail: str | None = None
    plateform: str | None = None
    status: str | None = None


class TaskResultRequest(BaseModel):
    task_id: int
    success_count: int = Field(ge=0)
    failed_count: int = Field(ge=0)
    notes: str | None = None


class TaskResultResponse(BaseModel):
    ok: bool
    task_id: int
    refunded: bool
    refund_amount: int = 0


async def run_worker_once() -> None:

    if not bot_url or not workers_api_secret:
        raise ValueError(
            "Missing BOT_URL or WORKERS_API_SECRET"
        )

    headers = {
        "X-API-Key": workers_api_secret
    }

    async with httpx.AsyncClient(
        base_url=bot_url,
        headers=headers,
        timeout=60.0,
    ) as client:

        # 1. جلب المهمة من السيرفر
        logger.info("Requesting TikTok task...")

        fetch_response = await client.post(
            "/workers/tiktok-reporter"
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

        raw_target = (task.target or "").strip()

        if not raw_target:
            logger.error("Task target is empty.")
            return

        if raw_target.startswith(("http://", "https://")):
            target_url = raw_target
        else:
            username = raw_target.lstrip("@")
            target_url = (
                f"https://www.tiktok.com/@{username}"
                if username
                else "https://www.tiktok.com/"
            )

        reason = task.detail or "profile_picture"

        trys = (
            task.count
            if task.count and task.count > 0
            else 1
        )

        # 2. تأكيد بدء المهمة قبل التنفيذ
        logger.info(
            "Confirming start for task #%s...",
            task_id,
        )

        try:
            start_response = await client.post(
                f"/workers/tiktok-reporter/{task_id}/start"
            )

        except httpx.HTTPError:
            logger.exception(
                "Could not confirm task start. Execution cancelled."
            )
            return

        if start_response.status_code == 409:
            logger.warning(
                "Task #%s is no longer available. Execution cancelled.",
                task_id,
            )
            return

        if start_response.status_code == 404:
            logger.error(
                "Task #%s was not found. Execution cancelled.",
                task_id,
            )
            return

        start_response.raise_for_status()

        start_data = start_response.json()

        if (
            not start_data.get("ok")
            or start_data.get("status") != "RUNNING"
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

        # 3. إنشاء JobRunner
        runner = JobRunner(
            url=target_url,
            reason=reason,
            proxy_username=proxy_username,
            proxy_password=proxy_password,
            max_workers=1,
        )

        # 4. تنفيذ المهمة
        logger.info(
            "Executing task #%s | target=%s | count=%s",
            task_id,
            target_url,
            trys,
        )

        try:
            stats = await asyncio.to_thread(
                runner.run,
                trys=trys,
            )

        except Exception:
            logger.exception(
                "Execution failed for task #%s",
                task_id,
            )
            raise

        stats = stats if isinstance(stats, dict) else {}

        succeeded = max(
            0,
            int(stats.get("succeeded", 0) or 0),
        )

        failed = max(
            0,
            int(stats.get("failed", 0) or 0),
        )

        # مطابقة مجموع النتائج مع عدد المحاولات
        succeeded = min(succeeded, trys)
        failed = trys - succeeded

        total = succeeded + failed

        logger.info(
            "Execution finished | success=%s | failed=%s | total=%s",
            succeeded,
            failed,
            total,
        )

        # 5. إرسال النتيجة إلى السيرفر
        result_request = TaskResultRequest(
            task_id=task_id,
            success_count=succeeded,
            failed_count=failed,
            notes=f"total={total}",
        )

        result_response = await client.post(
            "/workers/tiktok-reporter/result",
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


if __name__ == "__main__":
    asyncio.run(run_worker_once())
