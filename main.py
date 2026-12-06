import asyncio
import os
import pprint

import httpx
from pydantic import BaseModel, Field

from job_runner import JobRunner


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


proxy_username = os.getenv("PROXY_USERNAME")
proxy_password = os.getenv("PROXY_PASSWORD")
bot_url = (os.getenv("BOT_URL") or "").rstrip("/")
workers_api_secret = os.getenv("WORKERS_API_SECRET")


async def run_worker_once() -> None:
    if not bot_url or not workers_api_secret:
        raise ValueError("Missing BOT_URL or WORKERS_API_SECRET")

    headers = {"X-API-Key": workers_api_secret}

    async with httpx.AsyncClient(base_url=bot_url, headers=headers, timeout=30.0) as client:
        # 1. جلب المهمة والتحقق من وجودها عبر CurrentTaskResponse
        fetch_response = await client.post("/workers/tiktok-reporter")
        fetch_response.raise_for_status()
        task = CurrentTaskResponse.model_validate(fetch_response.json())
        pprint.pprint(task)

        if not task.has_active_task or task.id is None:
            print("No active task.")
            return

        raw_target = (task.target or "").strip()
        if raw_target.startswith(("http://", "https://")):
            target_url = raw_target
        else:
            username = raw_target.lstrip("@")
            target_url = f"https://www.tiktok.com/@{username}" if username else "https://www.tiktok.com/"

        reason = task.detail or "profile_picture"
        trys = task.count if task.count and task.count > 0 else 1

        # 2. تنفيذ المهمة عبر JobRunner
        runner = JobRunner(
            url=target_url,
            reason=reason,
            proxy_username=proxy_username,
            proxy_password=proxy_password,
            max_workers=1,
        )
        stats = await asyncio.to_thread(runner.run, trys=trys)
        stats = stats if isinstance(stats, dict) else {}

        succeeded = max(0, int(stats.get("succeeded", 0) or 0))
        failed = max(0, int(stats.get("failed", 0) or 0))

        # مطابقة المجموع مع task.count كما يفرضه الباك-إند
        if succeeded + failed != trys:
            succeeded = min(succeeded, trys)
            failed = trys - succeeded

        total = succeeded + failed

        # 3. تجهيز وإرسال النتيجة عبر TaskResultRequest واستقبال TaskResultResponse
        result_request = TaskResultRequest(
            task_id=task.id,
            success_count=succeeded,
            failed_count=failed,
            notes=f"total={total}",
        )

        result_response = await client.post(
            "/workers/tiktok-reporter/result",
            json=result_request.model_dump(),
        )
        result_response.raise_for_status()
        result_data = TaskResultResponse.model_validate(result_response.json())

        print(result_data.model_dump())


if __name__ == "__main__":
    asyncio.run(run_worker_once())