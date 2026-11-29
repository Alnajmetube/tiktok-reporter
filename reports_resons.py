

import re


def _prepare_report(page) -> None:
    slider_text = page.get_by_text("Drag the slider to fit the")
    if slider_text.count() > 0 and slider_text.first.is_visible():
        slider_text.first.click()

    close_btn = page.get_by_role("button", name="Close")
    if close_btn.count() > 0 and close_btn.first.is_visible():
        close_btn.first.click()

    more_btn = page.locator(
        'button[data-e2e="user-more"], button[aria-label*="الإجراءات"], button[aria-label*="More"]'
    ).first
    more_btn.wait_for(state="visible", timeout=15000)
    more_btn.click()

    report_btn = page.locator(
        'div[role="button"][aria-label="إبلاغ"], div[role="button"][aria-label*="إبلاغ"], div[role="button"][aria-label*="Report"]'
    ).first
    report_btn.wait_for(state="visible", timeout=15000)
    report_btn.click(timeout=15000)

    page.locator('label[data-e2e="report-card-reason"]').filter(
        has_text=re.compile(r"الإبلاغ عن حساب|Report account")
    ).first.click(timeout=15000)


def _submit_report(page) -> bool:
    submit_btn = (
        page.get_by_role("button", name="إرسال", exact=True)
        .or_(page.get_by_role("button", name="Submit", exact=True))
        .or_(page.get_by_role("button", name="Send", exact=True))
        .first
    )
    submit_btn.wait_for(state="visible", timeout=15000)
    submit_btn.click(timeout=15000)
    return True

def report_impersonation(page) -> bool:
    _prepare_report(page)

    page.locator('label[data-e2e="report-card-reason"]').filter(
        has_text=re.compile(r"التظاهر بأنك شخص آخر|Pretending to be someone")
    ).first.click(timeout=15000)

    page.locator('label[data-e2e="report-card-reason"]').filter(
        has_text=re.compile(r"^\s*(أنا|Me)\s*$", re.I)
    ).first.click(timeout=15000)

    return _submit_report(page)

def report_lees_13(page) -> bool:
    _prepare_report(page)

    underage_option = page.locator('label[data-e2e="report-card-reason"]').filter(
            has_text=re.compile(r"قد يكون عُمر المستخدم أقل من 13 عامًا|User may be under 13")
    ).first
    underage_option.wait_for(state="visible", timeout=15000)
    underage_option.click(timeout=15000)

    return _submit_report(page)
# اشياء غير لاىقه
def report_inappropriate_content_prfile_picture(page) -> bool:
    _prepare_report(page)

    profile_info_option = page.locator('label[data-e2e="report-card-reason"]').filter(
        has_text=re.compile(r"معلومات ملف شخصي غير لائقة|Inappropriate profile information")
    ).first
    profile_info_option.wait_for(state="visible", timeout=15000)
    profile_info_option.click(timeout=15000)

    profile_pic_option = page.locator('label[data-e2e="report-card-reason"]').filter(
        has_text=re.compile(r"صورة الملف الشخصي|Profile picture|Profile photo")
    ).first
    profile_pic_option.wait_for(state="visible", timeout=15000)
    profile_pic_option.click(timeout=15000)

    return _submit_report(page)


def report_inappropriate_content_nikname(page) -> bool:
    _prepare_report(page)

    profile_info_option = page.locator('label[data-e2e="report-card-reason"]').filter(
        has_text=re.compile(r"معلومات ملف شخصي غير لائقة|Inappropriate profile information")
    ).first
    profile_info_option.wait_for(state="visible", timeout=15000)
    profile_info_option.click(timeout=15000)

    nickname_option = page.locator('label[data-e2e="report-card-reason"]').filter(
        has_text=re.compile(r"^\s*(اللقب|Nickname)\s*$", re.I)
    ).first
    nickname_option.wait_for(state="visible", timeout=15000)
    nickname_option.click(timeout=15000)


    return _submit_report(page)

def report_inappropriate_content_username(page) -> bool:
    _prepare_report(page)

    profile_info_option = page.locator('label[data-e2e="report-card-reason"]').filter(
        has_text=re.compile(r"معلومات ملف شخصي غير لائقة|Inappropriate profile information")
    ).first
    profile_info_option.wait_for(state="visible", timeout=15000)
    profile_info_option.click(timeout=15000)

    username_option = page.locator('label[data-e2e="report-card-reason"]').filter(
        has_text=re.compile(r"^\s*(اسم المستخدم|Username)\s*$", re.I)
    ).first
    username_option.wait_for(state="visible", timeout=15000)
    username_option.click(timeout=15000)
    

    return _submit_report(page)

def report_inappropriate_content_cv(page) -> bool:
    _prepare_report(page)

    profile_info_option = page.locator('label[data-e2e="report-card-reason"]').filter(
        has_text=re.compile(r"معلومات ملف شخصي غير لائقة|Inappropriate profile information")
    ).first
    profile_info_option.wait_for(state="visible", timeout=15000)
    profile_info_option.click(timeout=15000)

    bio_option = page.locator('label[data-e2e="report-card-reason"]').filter(
        has_text=re.compile(r"^\s*(السيرة الذاتية|Bio)\s*$", re.I)
    ).first
    bio_option.wait_for(state="visible", timeout=15000)
    bio_option.click(timeout=15000)
    

    return _submit_report(page)

def report_inappropriate_content_link(page) -> bool:
    _prepare_report(page)

    profile_info_option = page.locator('label[data-e2e="report-card-reason"]').filter(
        has_text=re.compile(r"معلومات ملف شخصي غير لائقة|Inappropriate profile information")
    ).first
    profile_info_option.wait_for(state="visible", timeout=15000)
    profile_info_option.click(timeout=15000)

    link_option = page.locator('label[data-e2e="report-card-reason"]').filter(
        has_text=re.compile(r"^\s*(ربط|Link)\s*$", re.I)
    ).first
    link_option.wait_for(state="visible", timeout=15000)
    link_option.click(timeout=15000)

    return _submit_report(page)

def report_inappropriate_content_bg_img(page) -> bool:
    _prepare_report(page)

    profile_info_option = page.locator('label[data-e2e="report-card-reason"]').filter(
        has_text=re.compile(r"معلومات ملف شخصي غير لائقة|Inappropriate profile information")
    ).first
    profile_info_option.wait_for(state="visible", timeout=15000)
    profile_info_option.click(timeout=15000)

    background_pic_option = page.locator('label[data-e2e="report-card-reason"]').filter(
        has_text=re.compile(r"^\s*(صورة الخلفية|Background image|Background photo|Cover photo)\s*$", re.I)
    ).first
    background_pic_option.wait_for(state="visible", timeout=15000)
    background_pic_option.click(timeout=15000)

    return _submit_report(page)

#note not work right now
def other_thing(page):
    _prepare_report(page)
    other_option = page.locator('label[data-e2e="report-card-reason"]').filter(
        has_text=re.compile(r"^\s*(شيء آخر|Something else|Other)\s*$", re.I)
    ).first
    other_option.wait_for(state="visible", timeout=15000)
    other_option.click(timeout=15000)

    return _submit_report(page)