"""The "your account has been created" email with a set-password link.

An admin never chooses or sees a new user's password. The login is created
with a long random password nobody knows, and the person sets their own
through a one-time Firebase password-reset link sent to their address. Only
the owner of that mailbox can complete it, so the step also proves the email
is theirs.

Two delivery routes, decided per account:
- SMTP configured (SMTP_HOST, SMTP_USER, SMTP_PASSWORD in backend/.env): the
  API sends a branded email here, with the link from the Admin SDK.
- Not configured, or the send failed: the API reports "client" and the
  browser asks Firebase Auth to send its own password-reset email instead
  (adminDb.createUserAccount). Either way the user receives a real email.
"""
import html
import logging
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

logger = logging.getLogger(__name__)

ROLE_LABELS = {"admin": "administrator", "teacher": "teacher", "therapist": "therapist",
               "parent": "parent", "caregiver": "caregiver"}


def smtp_configured() -> bool:
    return all(os.getenv(key, "").strip() for key in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD"))


def login_url() -> str:
    return (os.getenv("FRONTEND_URL", "").strip().rstrip("/") or "http://localhost:3000") + "/"


def build_message(name: str, email: str, role: str, link: str, sender: str) -> MIMEMultipart:
    role_label = ROLE_LABELS.get(role, role)
    sign_in = login_url()
    text = (
        f"Hello {name},\n\n"
        f"An administrator at Special Care 360 has created a {role_label} account for you.\n\n"
        f"Set your password using this link:\n{link}\n\n"
        f"Then sign in at {sign_in} with this email address ({email}) and your new password.\n\n"
        "The link works once and expires after one hour. If it has expired, open the sign-in page, "
        "choose 'Forgot password' and enter this email address to get a new one.\n\n"
        "If you were not expecting this, you can ignore this email.\n"
    )
    safe = {key: html.escape(value) for key, value in
            {"name": name, "email": email, "role": role_label, "link": link, "sign_in": sign_in}.items()}
    body = f"""<html><body style="font-family: Arial, sans-serif; color: #2b3a55; line-height: 1.5;">
<div style="max-width: 560px; margin: 0 auto; border: 1px solid #d6e2e8; border-radius: 12px; overflow: hidden;">
  <div style="background: #1f6f6c; color: #ffffff; padding: 18px 24px;">
    <h1 style="margin: 0; font-size: 20px;">Your Special Care 360 account is ready</h1>
  </div>
  <div style="padding: 24px;">
    <p>Hello {safe['name']},</p>
    <p>An administrator at Special Care 360 has created a <strong>{safe['role']}</strong> account for you.</p>
    <p>To finish, set your own password:</p>
    <p style="text-align: center; margin: 28px 0;">
      <a href="{safe['link']}" style="background: #1f6f6c; color: #ffffff; padding: 12px 24px;
         border-radius: 8px; text-decoration: none; font-weight: bold;">Set my password</a>
    </p>
    <p>Then sign in at <a href="{safe['sign_in']}">{safe['sign_in']}</a> with
       <strong>{safe['email']}</strong> and your new password.</p>
    <p style="font-size: 13px; color: #5a6473;">The link works once and expires after one hour. If it has
       expired, choose "Forgot password" on the sign-in page and enter this email address.
       If you were not expecting this email, you can ignore it.</p>
  </div>
</div></body></html>"""
    message = MIMEMultipart("alternative")
    message["Subject"] = "Your Special Care 360 account - set your password"
    message["From"] = sender
    message["To"] = email
    message.attach(MIMEText(text, "plain"))
    message.attach(MIMEText(body, "html"))
    return message


def send_account_invite(firebase_auth, name: str, email: str, role: str) -> str:
    """Email the set-password link. Returns "sent", or "client" when the
    browser should ask Firebase to send its own email instead."""
    if not smtp_configured():
        return "client"
    try:
        settings = firebase_auth.ActionCodeSettings(url=login_url())
        link = firebase_auth.generate_password_reset_link(email, settings)
        user, password = os.getenv("SMTP_USER").strip(), os.getenv("SMTP_PASSWORD").strip()
        sender = os.getenv("SMTP_FROM", "").strip() or user
        port = int(os.getenv("SMTP_PORT", "587") or 587)
        host = os.getenv("SMTP_HOST").strip()
        server = smtplib.SMTP_SSL(host, port, timeout=15) if port == 465 else smtplib.SMTP(host, port, timeout=15)
        try:
            if port != 465:
                server.starttls()
            server.login(user, password)
            server.sendmail(sender, [email], build_message(name, email, role, link, sender).as_string())
        finally:
            server.quit()
        return "sent"
    except Exception:
        logger.exception("Account email to a new user failed; falling back to the Firebase email")
        return "client"
