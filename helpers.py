import json
import os
import random
import time
import httpx

BOT_URL = (os.getenv("BOT_URL") or "").rstrip("/")
ACCESS_API_KEY = os.getenv("ACCESS_API_KEY")

def replay_random_mouse_file(
    page,
    folder_path="mouse_macros",
    jitter=2,
    speed=1.0,
    allow_clicks=False,
):
    # جلب جميع ملفات JSON من المجلد المحدد
    if not os.path.isdir(folder_path):
        print(f"المجلد غير موجود: {folder_path}")
        return None

    json_files = [
        os.path.join(folder_path, f)
        for f in os.listdir(folder_path)
        if f.lower().endswith(".json") and os.path.isfile(os.path.join(folder_path, f))
    ]

    if not json_files:
        print(f"لا توجد ملفات JSON داخل المجلد: {folder_path}")
        return None

    chosen_file = random.choice(json_files)
    print(f"[ماكرو الماوس] تم اختيار الملف: {os.path.basename(chosen_file)}")

    with open(chosen_file, "r", encoding="utf-8") as f:
        events = json.load(f)

    if not isinstance(events, list) or not events:
        print("الملف فارغ أو صيغته غير صالحة.")
        return chosen_file

    vp = page.viewport_size or {"width": 1280, "height": 800}
    max_w = max(1, vp["width"] - 5)
    max_h = max(1, vp["height"] - 5)

    prev_t = float(events[0].get("t", 0.0))

    for ev in events:
        t = float(ev.get("t", prev_t))
        delay = max(0.0, (t - prev_t) / max(0.1, speed))
        if delay > 0:
            # سقف قصير لأي توقف طويل جداً أثناء التسجيل (مثلاً 3 ثوانٍ)
            time.sleep(min(delay, 3.0))
        prev_t = t

        raw_x = int(ev.get("x", 0))
        raw_y = int(ev.get("y", 0))

        # حصر الإحداثيات داخل حدود viewport مع اهتزاز بسيط
        x = max(5, min(max_w, raw_x + random.randint(-jitter, jitter)))
        y = max(5, min(max_h, raw_y + random.randint(-jitter, jitter)))

        ev_type = ev.get("type", "move")
        button = ev.get("button", "left")
        if button not in ("left", "right", "middle"):
            button = "left"

        try:
            if ev_type == "move":
                page.mouse.move(x, y)
            elif ev_type == "down" and allow_clicks:
                page.mouse.move(x, y)
                page.mouse.down(button=button)
            elif ev_type == "up" and allow_clicks:
                page.mouse.move(x, y)
                page.mouse.up(button=button)
            elif ev_type == "wheel":
                delta_y = float(ev.get("delta_y", 0))
                # إذا كانت القيمة صغيرة جداً (مثل قيم عجلة النظام في pynput) نكبّرها لتناسب المتصفح
                if -10 <= delta_y <= 10 and delta_y != 0:
                    delta_y = delta_y * 120
                page.mouse.wheel(0, delta_y)
        except Exception:
            pass

    return chosen_file

def close_darg(page) -> None:
    slider_text = page.get_by_text("Drag the slider to fit the")
    if slider_text.count() > 0 and slider_text.first.is_visible():
        slider_text.first.click()

    close_btn = page.get_by_role("button", name="Close")
    if close_btn.count() > 0 and close_btn.first.is_visible():
        close_btn.first.click()

    return True