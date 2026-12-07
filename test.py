

SESSION_ID = "279db6b747a14acbb69823e90eb1d2a5"

from playwright.sync_api import sync_playwright
import json
def load_cookies(context, cookies: list[dict]):
    context.add_cookies(cookies)

with open("tiktok_cookies.json", "r", encoding="utf-8") as f:
    cookies = json.load(f)
    
with sync_playwright() as p:
    browser = p.chromium.launch(
        channel="msedge",
        headless=False
    )

    context = browser.new_context()

    context.add_cookies([
        {
            "name": "sessionid",
            "value": SESSION_ID,
            "domain": ".tiktok.com",
            "path": "/",
            "httpOnly": True,
            "secure": True,
            "sameSite": "Lax",
        }
    ])

    page = context.new_page()

    page.goto(
        "https://www.tiktok.com/@eisaa274",
        wait_until="domcontentloaded"
    )

    page.wait_for_timeout(5000)

    print("URL:", page.url)

    # Extract all cookies
    cookies = context.cookies()

    print(f"\nTotal Cookies: {len(cookies)}")

    # Print cookies
    print(json.dumps(
        cookies,
        indent=4,
        ensure_ascii=False
    ))

    # Save to JSON
    with open("tiktok_cookies.json", "w", encoding="utf-8") as f:
        json.dump(
            cookies,
            f,
            indent=4,
            ensure_ascii=False
        )

    print("\nCookies saved successfully!")

    input("Press Enter to close...")

    browser.close()
