
from playwright.sync_api import sync_playwright


SESSION_ID = "YOUR_SESSION_ID"


def open_tiktok(cookies: dict):
    print("Cookies received:")
    print(cookies)

    # يمكنك استخدام cookies هنا
    # مثال: تمريرها إلى دالة أخرى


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

    # Convert cookies to dict
    cookies_dict = {
        cookie["name"]: cookie["value"]
        for cookie in context.cookies()
    }

    # Pass cookies to function
    open_tiktok(cookies_dict)

    input("Press Enter to close...")
    browser.close()
