"""Send the finished reel + caption + creator permission list to Telegram and/or email."""
import os, smtplib, ssl
from email.message import EmailMessage
from pathlib import Path
import requests
from . import config

C = config


def run_url():
    if os.getenv("GITHUB_RUN_ID"):
        return f"{os.getenv('GITHUB_SERVER_URL')}/{os.getenv('GITHUB_REPOSITORY')}/actions/runs/{os.getenv('GITHUB_RUN_ID')}"
    return ""


def telegram(video, text, credits_text):
    if not (C.TELEGRAM_TOKEN and C.TELEGRAM_CHAT):
        return False
    base = f"https://api.telegram.org/bot{C.TELEGRAM_TOKEN}"
    ok = False
    if Path(video).stat().st_size < 49 * 1024 * 1024:
        with open(video, "rb") as f:
            r = requests.post(f"{base}/sendVideo", data={"chat_id": C.TELEGRAM_CHAT, "caption": text[:1000],
                                                         "supports_streaming": True},
                              files={"video": f}, timeout=300)
        ok = r.ok
        if not ok:
            print("[deliver] telegram video failed:", r.text[:300])
    for i in range(0, len(credits_text), 3900):
        requests.post(f"{base}/sendMessage", data={"chat_id": C.TELEGRAM_CHAT, "text": credits_text[i:i + 3900],
                                                   "disable_web_page_preview": True}, timeout=60)
    return ok


def email(video, subject, body):
    if not (C.GMAIL_USER and C.GMAIL_APP_PASSWORD and C.DELIVER_TO):
        return False
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = C.GMAIL_USER, C.DELIVER_TO, subject
    msg.set_content(body)
    if Path(video).stat().st_size < 24 * 1024 * 1024:
        msg.add_attachment(Path(video).read_bytes(), maintype="video", subtype="mp4", filename=Path(video).name)
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context()) as s:
            s.login(C.GMAIL_USER, C.GMAIL_APP_PASSWORD)
            s.send_message(msg)
        return True
    except Exception as e:
        print("[deliver] email failed:", e)
        return False


def send(outdir, script, qa_summary):
    video = outdir / "reel.mp4"
    caption = (outdir / "caption.txt").read_text()
    credits = (outdir / "credits.md").read_text()
    link = run_url()
    head = f"Riyasat Bahawalpur — {script.get('episode', '')}\nQA: {qa_summary}\n"
    sent_t = telegram(video, caption, head + "\n" + credits + (f"\nFiles: {link}" if link else ""))
    sent_e = email(video, f"Riyasat Bahawalpur reel — {script.get('episode', '')}",
                   head + "\nCAPTION:\n" + caption + "\n\n" + credits + (f"\n\nAll files: {link}" if link else ""))
    if not (sent_t or sent_e):
        print("[deliver] no delivery channel set; download the reel from the GitHub Actions run artifacts:", link)
