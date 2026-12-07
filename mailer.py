"""Outbound email for Brydl Dashboard.

One job: deliver transactional mail (currently just password-reset
links) through customer SMTP credentials from the environment. There
is deliberately no mail dependency (no Flask-Mail): smtplib is stdlib,
and the free-tier deploy keeps its dependency list short.

When SMTP_HOST is unset (local development) the mail body is written
to the application log instead of being sent — the whole flow stays
testable offline and nothing is emailed by surprise.

All configuration comes from config.py environment knobs:
SMTP_HOST / SMTP_PORT / SMTP_USERNAME / SMTP_PASSWORD / MAIL_FROM /
SMTP_STARTTLS.
"""

import logging
import smtplib
from email.message import EmailMessage

from config import (
    MAIL_FROM,
    SMTP_HOST,
    SMTP_PASSWORD,
    SMTP_PORT,
    SMTP_STARTTLS,
    SMTP_USERNAME,
)

logger = logging.getLogger(__name__)


def _get_smtp_config():
    host = SMTP_HOST
    port = SMTP_PORT or 587
    username = SMTP_USERNAME
    password = SMTP_PASSWORD
    starttls = SMTP_STARTTLS
    mail_from = MAIL_FROM or "no-reply@brydldata.com.ng"
    try:
        from flask import current_app, has_app_context
        if has_app_context():
            if "SMTP_HOST" in current_app.config:
                host = current_app.config.get("SMTP_HOST")
            if "SMTP_PORT" in current_app.config:
                port = current_app.config.get("SMTP_PORT")
            if "SMTP_USERNAME" in current_app.config or "SMTP_USER" in current_app.config:
                username = current_app.config.get("SMTP_USERNAME") or current_app.config.get("SMTP_USER")
            if "SMTP_PASSWORD" in current_app.config or "SMTP_PASS" in current_app.config:
                password = current_app.config.get("SMTP_PASSWORD") or current_app.config.get("SMTP_PASS")
            if "SMTP_STARTTLS" in current_app.config or "SMTP_USE_TLS" in current_app.config:
                starttls = current_app.config.get("SMTP_STARTTLS", current_app.config.get("SMTP_USE_TLS"))
            if "MAIL_FROM" in current_app.config or "SMTP_FROM" in current_app.config:
                mail_from = current_app.config.get("MAIL_FROM") or current_app.config.get("SMTP_FROM") or mail_from
    except Exception:
        pass
    return host, port, username, password, starttls, mail_from


def mail_enabled() -> bool:
    """Return True when SMTP is configured.

    Returns:
        True if SMTP_HOST is set — mail will actually be sent.
    """
    host, _, _, _, _, _ = _get_smtp_config()
    return bool(host)


def test_smtp_connection(test_recipient: str) -> tuple[bool, str]:
    """Test SMTP server connectivity and send a diagnostic probe email.

    Args:
        test_recipient: Email address to send the probe to.

    Returns:
        A tuple of (success: bool, status_message: str).
    """
    host, port, username, password, starttls, mail_from = _get_smtp_config()
    if not host:
        return False, "SMTP is currently disabled (SMTP_HOST is not set in environment)."

    subject = "Brydl AI — SMTP Diagnostic Test"
    body = (
        "This is an automated diagnostic test message from the Brydl AI Platform.\n\n"
        "If you are reading this, your outbound SMTP configuration is active and operating correctly.\n\n"
        f"SMTP Host: {host}\n"
        f"SMTP Port: {port}\n"
        f"Sender Address: {mail_from}\n\n"
        "— Brydl AI Systems Desk (Gretek Technologies Limited)\n"
        "https://brydldata.com.ng"
    )

    message = EmailMessage()
    message["From"] = mail_from
    message["To"] = test_recipient
    message["Subject"] = subject
    message.set_content(body)

    try:
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=12) as server:
                if username and password:
                    server.login(username, password)
                server.send_message(message)
        else:
            with smtplib.SMTP(host, port, timeout=12) as server:
                if starttls:
                    server.starttls()
                if username and password:
                    server.login(username, password)
                server.send_message(message)
        return True, f"SMTP Diagnostic Probe Successful: Connected to {host}:{port} and dispatched test email to {test_recipient}."
    except smtplib.SMTPAuthenticationError as e:
        logger.error("SMTP Diagnostic: Authentication failed on %s: %s", host, e)
        return False, f"SMTP Authentication Error ({e.smtp_code}): Check your SMTP credentials."
    except (smtplib.SMTPConnectError, ConnectionRefusedError, TimeoutError) as e:
        logger.error("SMTP Diagnostic: Connection error on %s:%s: %s", host, port, e)
        return False, f"SMTP Connection Error: Could not connect to {host}:{port} ({e})."
    except Exception as e:
        logger.exception("SMTP Diagnostic: Unexpected error on %s: %s", host, e)
        return False, f"SMTP Diagnostic Error: {type(e).__name__} — {str(e) or 'Unknown error'}"


def send_password_reset_email(recipient: str, reset_url: str) -> bool:
    """Send (or, without SMTP configured, log) a password-reset link.

    Args:
        recipient: The annotator's/admin's email address.
        reset_url: The absolute reset link containing the one-off
            token. Never logged at info level WITH the token when SMTP
            is enabled; in dev-fallback the link IS the delivery, so
            it goes to the log by design.

    Returns:
        True when delivered (sent, or dev-logged), False on failure.
    """
    subject = "Reset your Brydl AI password"
    body = (
        "Hello,\n\n"
        "Someone (hopefully you) asked to reset your Brydl AI password.\n"
        "Open this link within the hour to choose a new one:\n\n"
        f"{reset_url}\n\n"
        "The link works once. If you didn't request this, ignore this"
        " email — your password stays as it is.\n\n"
        "— Brydl AI (Gretek Technologies Limited)\n"
        "https://brydldata.com.ng"
    )
    host, port, username, password, starttls, mail_from = _get_smtp_config()
    if not host:
        logger.warning(
            "SMTP not configured; DEV-FALLBACK password reset link for"
            " %s: %s",
            recipient,
            reset_url,
        )
        return True

    message = EmailMessage()
    message["From"] = mail_from
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)

    try:
        if port == 465:
            with smtplib.SMTP_SSL(
                host, port, timeout=10
            ) as server:
                if username and password:
                    server.login(username, password)
                server.send_message(message)
        else:
            with smtplib.SMTP(host, port, timeout=10) as server:
                if starttls:
                    server.starttls()
                if username and password:
                    server.login(username, password)
                server.send_message(message)
        return True
    except OSError:
        logger.exception(
            "Password-reset email to %s could not be sent.", recipient
        )
        return False


def send_project_inquiry_notification(inquiry_data: dict) -> bool:
    """Deliver an enterprise project scoping inquiry notification.

    Notifies solutions and operations team of a new enterprise client inquiry.
    If SMTP is not configured, logs the payload for local auditability.

    Args:
        inquiry_data: Dictionary containing client contact, company, project type,
            target languages, timeline, and scope description.

    Returns:
        True when delivered (or logged in development fallback), False on failure.
    """
    subject = f"New Enterprise Project Inquiry: {inquiry_data.get('company_name', 'Enterprise')} — {inquiry_data.get('project_type', 'Scoping')}"
    body = (
        "Enterprise Project Scoping Inquiry Received\n"
        "==========================================\n\n"
        f"Contact Name: {inquiry_data.get('full_name', '-')}\n"
        f"Work Email:   {inquiry_data.get('work_email', '-')}\n"
        f"Company/Org:  {inquiry_data.get('company_name', '-')}\n"
        f"Project Type: {inquiry_data.get('project_type', '-')}\n"
        f"Languages:    {inquiry_data.get('target_languages', '-')}\n"
        f"Timeline:     {inquiry_data.get('timeline', '-')}\n\n"
        "Project Scope & Requirements:\n"
        "-----------------------------\n"
        f"{inquiry_data.get('project_scope', '-')}\n\n"
        "— Brydl Enterprise Solutions Desk (Gretek Technologies Limited)\n"
    )

    recipient = MAIL_FROM or "enterprise@brydl.com"
    if not mail_enabled():
        logger.info(
            "SMTP not configured; logged enterprise inquiry from %s <%s> (%s): %s",
            inquiry_data.get("full_name"),
            inquiry_data.get("work_email"),
            inquiry_data.get("company_name"),
            inquiry_data.get("project_type"),
        )
        return True

    message = EmailMessage()
    message["From"] = MAIL_FROM
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)

    try:
        if SMTP_PORT == 465:
            with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=10) as server:
                if SMTP_USERNAME:
                    server.login(SMTP_USERNAME, SMTP_PASSWORD)
                server.send_message(message)
        else:
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as server:
                if SMTP_STARTTLS:
                    server.starttls()
                if SMTP_USERNAME:
                    server.login(SMTP_USERNAME, SMTP_PASSWORD)
                server.send_message(message)
        return True
    except OSError:
        logger.exception("Enterprise inquiry email could not be sent.")
        return False


def send_notification_email(recipient: str, subject: str, body: str) -> bool:
    """Send a short informational email (task assigned, payout sent...).

    Mirrors send_password_reset_email's transport logic. Without SMTP
    configured this is a no-op (the in-app notification is the durable
    copy — offline-first).

    Args:
        recipient: The annotator's email address.
        subject: The email subject line.
        body: Plain-text body.

    Returns:
        True when sent, False on failure or when SMTP is not set.
    """
    if not mail_enabled():
        return False

    full_body = (
        f"{body.rstrip()}\n\n"
        "— Brydl AI (Gretek Technologies Limited)\n"
        "https://brydldata.com.ng"
    )

    message = EmailMessage()
    message["From"] = MAIL_FROM
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(full_body)

    try:
        if SMTP_PORT == 465:
            with smtplib.SMTP_SSL(
                SMTP_HOST, SMTP_PORT, timeout=10
            ) as server:
                if SMTP_USERNAME:
                    server.login(SMTP_USERNAME, SMTP_PASSWORD)
                server.send_message(message)
        else:
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as server:
                if SMTP_STARTTLS:
                    server.starttls()
                if SMTP_USERNAME:
                    server.login(SMTP_USERNAME, SMTP_PASSWORD)
                server.send_message(message)
        return True
    except OSError:
        logger.exception(
            "Notification email to %s could not be sent.", recipient
        )
        return False


def send_verification_activation_email(
    recipient: str, name: str, activation_url: str, track_label: str
) -> bool:
    """Send official workforce verification & account activation email.

    Args:
        recipient: The annotator's email address.
        name: The annotator's full name.
        activation_url: The secure 48h single-use activation link.
        track_label: The specialization track title.

    Returns:
        True when delivered (sent or dev-logged), False on failure.
    """
    subject = "Official Workforce Verification & Account Activation — Brydl AI"
    body = (
        f"Dear {name},\n\n"
        f"Congratulations! You have been officially verified as a Brydl AI Workforce Annotator "
        f"in the {track_label} pod.\n\n"
        f"All your historical provisional tasks, approved submissions, and earnings have been "
        f"safely transitioned to your official production account.\n\n"
        f"To activate your official account and set your password, visit this secure link within 48 hours:\n\n"
        f"{activation_url}\n\n"
        f"Once activated, your provisional login credentials will be retired.\n\n"
        f"— The Brydl AI Team (Gretek Technologies Limited)\n"
        f"https://brydldata.com.ng"
    )
    if not mail_enabled():
        logger.warning(
            "SMTP not configured; DEV-FALLBACK verification activation link for %s: %s",
            recipient,
            activation_url,
        )
        return True

    message = EmailMessage()
    message["From"] = MAIL_FROM
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)

    try:
        if SMTP_PORT == 465:
            with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=10) as server:
                if SMTP_USERNAME:
                    server.login(SMTP_USERNAME, SMTP_PASSWORD)
                server.send_message(message)
        else:
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as server:
                if SMTP_STARTTLS:
                    server.starttls()
                if SMTP_USERNAME:
                    server.login(SMTP_USERNAME, SMTP_PASSWORD)
                server.send_message(message)
        return True
    except OSError:
        logger.exception("Verification email to %s could not be sent.", recipient)
        return False
