
from patchright.sync_api import (
    sync_playwright,
    TimeoutError as PlaywrightTimeoutError
)

SESSION_ID = "279db6b747a14acbb69823e90eb1d2a5"

PROFILE_URL = "https://www.tiktok.com/@eisaa274"


def click_follow_button(page, timeout=300000):
    try:
        follow_button = page.locator(
            '.user-profile-header '
            '[data-e2e="follow-button"]'
        )

        follow_button.wait_for(
            state="visible",
            timeout=timeout
        )

        follow_button.click(timeout=15000)

        print("[+] Profile follow button clicked")
        return True

    except PlaywrightTimeoutError:
        print("[-] Follow button timeout")
        return False

def run():
    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir="./tiktok_profile",
            channel="msedge",
            headless=False,
            service_workers="allow"
        )

        # context = browser.new_context(
        #     service_workers="allow"
        # )

        context.add_cookies([
            {
                "name": "sessionid",
                "value": SESSION_ID,
                "domain": ".tiktok.com",
                "path": "/",
                "httpOnly": True,
                "secure": True,
                "sameSite": "Lax"
            }
        ])

        page = context.new_page()

        print("[*] Opening TikTok...")

        page.goto(
            PROFILE_URL,
            wait_until="domcontentloaded",
            timeout=60000
        )

        print("[*] Waiting for page loading...")

        try:
            page.wait_for_load_state(
                "load",
                timeout=30000
            )
        except PlaywrightTimeoutError:
            print("[!] Full load event timed out")

        print("[+] Starting interaction...")
        print(
            page.locator('[data-e2e="user-title"]')
            .evaluate("(el) => el.parentElement.parentElement.outerHTML")
        )
        click_follow_button(page)

        input("Press Enter to close...")

        context.close()
        context.close()


if __name__ == "__main__":
    run()
