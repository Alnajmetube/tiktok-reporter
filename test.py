
import asyncio
from patchright.async_api import async_playwright


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            channel="msedge",
        )

        context = await browser.new_context(
            viewport={
                "width": 1365,
                "height": 768
            }
        )

        page = await context.new_page()

        try:
            print("[+] Opening CreepJS...")

            await page.goto(
                "https://pixelscan.net/bot-check",
                wait_until="domcontentloaded",
                timeout=120000
            )

            print("[+] Waiting for page...")

            await page.wait_for_load_state(
                "networkidle",
                timeout=30000
            )

        except Exception as e:
            print(f"[!] Loading notice: {e}")

        print("[+] Browser is ready.")
        print("[+] You can interact with the page now.")
        print("[+] Press ENTER here when finished.")

        await asyncio.get_running_loop().run_in_executor(
            None,
            input
        )

        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
