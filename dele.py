

import httpx

url = "https://api.github.com/repos/Alnajmetube/tiktok-reporter/dispatches"

headers = {
    "Accept": "application/vnd.github+json",
    "Authorization": "Bearer ",
    "X-GitHub-Api-Version": "2022-11-28",
}

response = httpx.post(
    url,
    headers=headers,
    json={
        "event_type": "run_reporter"
    },
    timeout=20
)

response.raise_for_status()

print("Workflow dispatch event triggered successfully.")
