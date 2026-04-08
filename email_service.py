"""
email_service.py — Sends the Telegram invite link to the customer after payment.
Uses Gmail SMTP (or any SMTP provider) via smtplib.
Configure with env vars:  EMAIL_FROM, EMAIL_PASSWORD, SMTP_HOST, SMTP_PORT
"""

import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

EMAIL_FROM    = os.environ.get("EMAIL_FROM", "")
EMAIL_PASSWORD = os.environ.get("EMAIL_PASSWORD", "")
SMTP_HOST     = os.environ.get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT     = int(os.environ.get("SMTP_PORT", "587"))


def _build_html(name: str, invite_link: str) -> str:
    first = name.split()[0] if name else "Brother"
    return f"""
<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><title>You're In — Jay Fisher Social</title></head>
<body style="background:#0A0A0A;color:#F0EFED;font-family:Inter,sans-serif;
             margin:0;padding:0;">
  <table width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;
         margin:40px auto;background:#111;border:1px solid rgba(255,255,255,0.08);
         border-radius:12px;overflow:hidden;">
    <tr>
      <td style="background:#0066FF;padding:28px 32px;">
        <h1 style="margin:0;font-size:28px;font-weight:900;
                   letter-spacing:0.04em;color:#fff;">
          JAY FISHER <span style="color:#C8A951;">SOCIAL</span>
        </h1>
      </td>
    </tr>
    <tr>
      <td style="padding:36px 32px;">
        <h2 style="margin:0 0 16px;font-size:22px;color:#fff;">
          You're in, {first}.
        </h2>
        <p style="color:#999;line-height:1.7;margin:0 0 24px;">
          Payment confirmed. Your spot in the Brotherhood is locked.
          Click the button below to join the group — this link is
          <strong style="color:#F0EFED;">one-time use only</strong>
          and expires in 7 days.
        </p>
        <a href="{invite_link}"
           style="display:inline-block;background:#C8A951;color:#0A0A0A;
                  font-weight:700;font-size:16px;text-decoration:none;
                  padding:14px 32px;border-radius:8px;letter-spacing:0.02em;">
          Join the Brotherhood →
        </a>
        <p style="color:#555;font-size:13px;line-height:1.6;margin:24px 0 0;">
          If the button doesn't work, paste this link into Telegram:<br/>
          <a href="{invite_link}" style="color:#0066FF;">{invite_link}</a>
        </p>
        <hr style="border:none;border-top:1px solid rgba(255,255,255,0.08);
                   margin:28px 0;"/>
        <p style="color:#555;font-size:13px;margin:0;">
          Questions? Reply to this email or message
          <a href="https://t.me/JayFisherSocial"
             style="color:#0066FF;">@JayFisherSocial</a> on Telegram.
        </p>
      </td>
    </tr>
  </table>
</body>
</html>
"""


async def send_invite_email(to_email: str, name: str, invite_link: str) -> bool:
    if not EMAIL_FROM or not EMAIL_PASSWORD:
        print(f"[EMAIL] Skipping — no SMTP credentials. Invite link: {invite_link}")
        return False

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = "You're in — Jay Fisher Social Brotherhood"
        msg["From"]    = f"Jay Fisher Social <{EMAIL_FROM}>"
        msg["To"]      = to_email

        plain = (
            f"Hey {name.split()[0] if name else 'Brother'},\n\n"
            f"Payment confirmed. Here's your one-time invite link to the Brotherhood:\n"
            f"{invite_link}\n\n"
            f"This link expires in 7 days and works once only.\n\n"
            f"— Jay Fisher Social"
        )
        msg.attach(MIMEText(plain, "plain"))
        msg.attach(MIMEText(_build_html(name, invite_link), "html"))

        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
            server.starttls()
            server.login(EMAIL_FROM, EMAIL_PASSWORD)
            server.sendmail(EMAIL_FROM, to_email, msg.as_string())

        print(f"[EMAIL] Sent invite to {to_email}")
        return True

    except Exception as e:
        print(f"[EMAIL] Failed to send to {to_email}: {e}")
        return False
