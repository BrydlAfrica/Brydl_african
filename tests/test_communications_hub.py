"""Communications Hub, Executive In-App Messaging, and SMTP Diagnostics test suite."""
from __future__ import annotations
import os
import re
import shutil
import sys
from unittest.mock import patch, MagicMock

ROOT = os.environ.get("BRYDL_ROOT") or os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
)
sys.path.insert(0, ROOT)
os.chdir(ROOT)
shutil.rmtree("instance", ignore_errors=True)
shutil.rmtree("backups", ignore_errors=True)
os.environ["BRYDL_DISABLE_JOBS"] = "1"

from app import create_app
from extensions import db
from models import FeedbackThread, FeedbackReply, Notification, User, AuditLog
import mailer

FAIL = []


def expect(condition: bool, message: str) -> None:
    if not condition:
        FAIL.append(message)
        print("  FAIL:", message)
    else:
        print("   ok:", message)


def get_csrf(html: str) -> str:
    m = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', html)
    return m.group(1) if m else ""


def login(client, email, password):
    page = client.get("/login").get_data(as_text=True)
    return client.post(
        "/login",
        data={"email": email, "password": password, "csrf_token": get_csrf(page)},
        follow_redirects=True,
    )


app = create_app()
TERMS_V = app.config.get("TERMS_VERSION", "1.0") or "1.0"

with app.app_context():
    db.drop_all()
    db.create_all()

    admin = User(name="Executive Admin", email="admin@gretek.com", role="admin", terms_version=TERMS_V)
    admin.set_password("adminpass123")

    pm = User(name="Project Manager Lead", email="pm@gretek.com", role="project_manager", terms_version=TERMS_V)
    pm.set_password("pmpass123")

    qa = User(name="QA Reviewer", email="qa@gretek.com", role="qa", terms_version=TERMS_V)
    qa.set_password("qapass123")

    ann1 = User(name="Annotator One", email="ann1@gretek.com", role="annotator", terms_version=TERMS_V)
    ann1.set_password("annpass123")

    ann2 = User(name="Annotator Two", email="ann2@gretek.com", role="annotator", terms_version=TERMS_V)
    ann2.set_password("annpass123")

    db.session.add_all([admin, pm, qa, ann1, ann2])
    db.session.commit()

    admin_id = admin.id
    pm_id = pm.id
    qa_id = qa.id
    ann1_id = ann1.id
    ann2_id = ann2.id

admin_c = app.test_client()
expect(login(admin_c, "admin@gretek.com", "adminpass123").status_code == 200, "admin login")

pm_c = app.test_client()
expect(login(pm_c, "pm@gretek.com", "pmpass123").status_code == 200, "pm login")

qa_c = app.test_client()
expect(login(qa_c, "qa@gretek.com", "qapass123").status_code == 200, "qa login")

ann1_c = app.test_client()
expect(login(ann1_c, "ann1@gretek.com", "annpass123").status_code == 200, "ann1 login")

ann2_c = app.test_client()
expect(login(ann2_c, "ann2@gretek.com", "annpass123").status_code == 200, "ann2 login")

print("== 1. SMTP Diagnostic Probe Functions ==")
with app.app_context():
    app.config["SMTP_ENABLED"] = False
    success, msg = mailer.test_smtp_connection("recipient@example.com")
    expect(success is False, "SMTP probe correctly reports disabled when SMTP_ENABLED=False")
    expect("currently disabled" in msg, f"Informative disabled message: {msg}")

    app.config["SMTP_ENABLED"] = True
    app.config["SMTP_HOST"] = "smtp.test.com"
    app.config["SMTP_PORT"] = 587
    app.config["SMTP_USER"] = "sender@test.com"
    app.config["SMTP_PASSWORD"] = "password123"
    app.config["SMTP_USE_TLS"] = True
    app.config["SMTP_USE_SSL"] = False

    with patch("smtplib.SMTP") as mock_smtp:
        mock_instance = MagicMock()
        mock_smtp.return_value.__enter__.return_value = mock_instance
        success, msg = mailer.test_smtp_connection("probe@example.com")
        expect(success is True, "SMTP probe returns success with active mocked connection")
        expect("SMTP Diagnostic Probe Successful" in msg, "Probe reports success string")
        mock_instance.starttls.assert_called_once()
        mock_instance.login.assert_called_once_with("sender@test.com", "password123")
        mock_instance.send_message.assert_called_once()

print("== 2. Admin Live SMTP Test Route ==")
settings_page = admin_c.get("/admin/settings").get_data(as_text=True)
csrf = get_csrf(settings_page)
with patch("mailer.test_smtp_connection") as mock_test_probe:
    mock_test_probe.return_value = (True, "Handshake and dispatch completed.")
    r = admin_c.post(
        "/admin/settings/smtp-test",
        data={"csrf_token": csrf, "test_email": "diagnostics@gretek.com"},
        follow_redirects=True,
    )
    expect(r.status_code == 200, "Admin SMTP test endpoint responds 200")
    expect("SMTP Diagnostic Success" in r.get_data(as_text=True), "Success message flashed")

# Non-admin cannot test SMTP
ann_csrf = get_csrf(ann1_c.get("/feedback").get_data(as_text=True))
r_ann = ann1_c.post(
    "/admin/settings/smtp-test",
    data={"csrf_token": ann_csrf, "test_email": "hacker@test.com"},
    follow_redirects=False,
)
expect(r_ann.status_code in (302, 403), "Annotator blocked from admin SMTP test")

print("== 3. Password Reset Canonical SITE_URL Resolution ==")
with app.app_context():
    app.config["SITE_URL"] = "https://hub.brydl.ai"
    app.config["SMTP_ENABLED"] = False
    app.config["TESTING"] = True

    anon_c = app.test_client()
    forgot_page = anon_c.get("/forgot-password").get_data(as_text=True)
    f_csrf = get_csrf(forgot_page)

    with patch("routes.auth.send_password_reset_email") as mock_reset_email:
        mock_reset_email.return_value = True
        r_reset = anon_c.post(
            "/forgot-password",
            data={"csrf_token": f_csrf, "email": "ann1@gretek.com"},
            follow_redirects=True,
        )
        expect(r_reset.status_code == 200, "Forgot password endpoint returns 200")
        expect(mock_reset_email.called, "send_password_reset_email called")
        reset_link = mock_reset_email.call_args[0][1]
        expect(reset_link.startswith("https://hub.brydl.ai/reset-password/"), f"Reset link uses SITE_URL domain: {reset_link}")

print("== 4. Executive Direct 1-on-1 In-App Messaging ==")
pm_inbox = pm_c.get("/feedback").get_data(as_text=True)
pm_csrf = get_csrf(pm_inbox)

r_msg = pm_c.post(
    "/feedback",
    data={
        "csrf_token": pm_csrf,
        "kind": "direct",
        "recipient_id": ann1_id,
        "priority": "urgent",
        "subject": "Audio Annotation Quality Milestone Review",
        "body": "Hello Annotator One, your recent submissions for the Hausa audio dataset need review.",
    },
    follow_redirects=True,
)
expect(r_msg.status_code == 200, "PM sends direct message with status 200")
expect("Direct message sent" in r_msg.get_data(as_text=True), "Confirmation flash displayed")

with app.app_context():
    d_thread = db.session.scalar(
        db.select(FeedbackThread).where(FeedbackThread.subject == "Audio Annotation Quality Milestone Review")
    )
    expect(d_thread is not None, "Direct thread persisted in database")
    expect(d_thread.kind == "direct", "Thread kind is direct")
    expect(d_thread.recipient_id == ann1_id, "Recipient is ann1")
    expect(d_thread.author_id == pm_id, "Author is PM")
    expect(d_thread.priority == "urgent", "Priority is urgent")
    direct_thread_id = d_thread.id

    # Check notification for Annotator One
    notif = db.session.scalar(
        db.select(Notification).where(
            Notification.user_id == ann1_id,
            Notification.kind == "message.direct",
        )
    )
    expect(notif is not None, "Notification created for Annotator One")

print("== 5. Access Control on Direct Threads ==")
# Annotator One can view
r_ann1_view = ann1_c.get(f"/feedback/{direct_thread_id}")
expect(r_ann1_view.status_code == 200, "Recipient (Annotator One) can view direct thread")

# Annotator Two is blocked (403 Forbidden)
r_ann2_view = ann2_c.get(f"/feedback/{direct_thread_id}")
expect(r_ann2_view.status_code == 403, "Unrelated user (Annotator Two) blocked with 403")

# Admin can view
r_admin_view = admin_c.get(f"/feedback/{direct_thread_id}")
expect(r_admin_view.status_code == 200, "Admin can view all threads")

print("== 6. Threaded Conversation Replies ==")
ann1_thread_page = ann1_c.get(f"/feedback/{direct_thread_id}").get_data(as_text=True)
ann1_csrf = get_csrf(ann1_thread_page)

r_reply = ann1_c.post(
    f"/feedback/{direct_thread_id}",
    data={"csrf_token": ann1_csrf, "body": "Thank you PM! I have revised the transcriptions."},
    follow_redirects=True,
)
expect(r_reply.status_code == 200, "Annotator One replies successfully")
expect("Reply sent." in r_reply.get_data(as_text=True), "Reply flash confirmation")

with app.app_context():
    th = db.session.get(FeedbackThread, direct_thread_id)
    expect(len(th.replies) == 1, "Thread has 1 reply")
    expect(th.replies[0].author_id == ann1_id, "Reply author is ann1")
    expect(th.status == "reviewed", "Status advanced to reviewed")

    # Check notification to PM
    pm_notif = db.session.scalar(
        db.select(Notification).where(
            Notification.user_id == pm_id,
            Notification.kind == "message.reply",
        )
    )
    expect(pm_notif is not None, "PM received message.reply notification")

print("== 7. Thread Resolution and Reopening ==")
pm_thread_page = pm_c.get(f"/feedback/{direct_thread_id}").get_data(as_text=True)
pm_res_csrf = get_csrf(pm_thread_page)

# PM resolves thread
r_res = pm_c.post(
    f"/feedback/{direct_thread_id}/resolve",
    data={"csrf_token": pm_res_csrf},
    follow_redirects=True,
)
expect(r_res.status_code == 200, "PM resolves thread")
with app.app_context():
    th = db.session.get(FeedbackThread, direct_thread_id)
    expect(th.status == "resolved", "Thread status is resolved")
    expect(th.resolved_at is not None, "resolved_at timestamp set")

# Reopen thread
r_reopen = pm_c.post(
    f"/feedback/{direct_thread_id}/resolve",
    data={"csrf_token": pm_res_csrf},
    follow_redirects=True,
)
expect(r_reopen.status_code == 200, "PM reopens thread")
with app.app_context():
    th = db.session.get(FeedbackThread, direct_thread_id)
    expect(th.status == "reviewed", "Thread status reverted to reviewed")
    expect(th.resolved_at is None, "resolved_at timestamp cleared")

print("== 8. Role-Targeted Broadcast Announcements ==")
admin_fb = admin_c.get("/feedback").get_data(as_text=True)
admin_csrf = get_csrf(admin_fb)

r_bcast = admin_c.post(
    "/feedback",
    data={
        "csrf_token": admin_csrf,
        "kind": "broadcast",
        "target_role": "annotator",
        "priority": "urgent",
        "subject": "Platform Maintenance Scheduled for Saturday",
        "body": "Please complete all active batches before 22:00 UTC.",
    },
    follow_redirects=True,
)
expect(r_bcast.status_code == 200, "Admin sends broadcast with status 200")

with app.app_context():
    b_thread = db.session.scalar(
        db.select(FeedbackThread).where(FeedbackThread.subject == "Platform Maintenance Scheduled for Saturday")
    )
    expect(b_thread is not None, "Broadcast thread created")
    expect(b_thread.kind == "broadcast", "Kind is broadcast")
    expect(b_thread.target_role == "annotator", "Target role is annotator")
    bcast_id = b_thread.id

    # Annotators received notification
    for uid in (ann1_id, ann2_id):
        n = db.session.scalar(
            db.select(Notification).where(
                Notification.user_id == uid,
                Notification.kind == "broadcast.new",
            )
        )
        expect(n is not None, f"Annotator {uid} received broadcast notification")

# Annotators can view broadcast
r_ann_bcast = ann1_c.get(f"/feedback/{bcast_id}")
expect(r_ann_bcast.status_code == 200, "Annotator can view broadcast thread")

# Non-admin cannot reply to broadcast
r_ann_bcast_reply = ann1_c.post(
    f"/feedback/{bcast_id}",
    data={"csrf_token": ann1_csrf, "body": "Can I reply?"},
    follow_redirects=True,
)
expect(r_ann_bcast_reply.status_code == 403, "Annotator blocked from replying to broadcast (403)")

print("== 9. Contributor Support Desk Inquiries ==")
ann2_fb = ann2_c.get("/feedback").get_data(as_text=True)
ann2_csrf = get_csrf(ann2_fb)

r_supp = ann2_c.post(
    "/feedback",
    data={
        "csrf_token": ann2_csrf,
        "subject": "Question regarding Hausa Tone Diacritics",
        "body": "Should low tone diacritics be marked explicitly on vowel glides?",
    },
    follow_redirects=True,
)
expect(r_supp.status_code == 200, "Annotator Two sends support desk inquiry")

with app.app_context():
    s_thread = db.session.scalar(
        db.select(FeedbackThread).where(FeedbackThread.subject == "Question regarding Hausa Tone Diacritics")
    )
    expect(s_thread is not None, "Support thread created")
    expect(s_thread.kind == "feedback", "Kind is feedback")
    expect(s_thread.author_id == ann2_id, "Author is ann2")

print()
if FAIL:
    print(f"COMMUNICATIONS HUB TESTS FAILED ({len(FAIL)}):")
    for f in FAIL:
        print(" -", f)
    sys.exit(1)

print("ALL COMMUNICATIONS HUB TESTS PASSED")
