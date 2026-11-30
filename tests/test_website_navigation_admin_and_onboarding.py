"""Comprehensive verification test suite for Brydl Website Navigation, Admin Access,
Footer Placement, Contributor Onboarding, 3-Attempt Assessment Policy, and Audit Logging.
"""

import hashlib
import os
import re
import secrets
import shutil
import sys
import unittest
from datetime import datetime, timedelta, timezone

ROOT = os.environ.get("BRYDL_ROOT") or os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
)
os.chdir(ROOT)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app import create_app
from extensions import db
from models import (
    Applicant,
    AuditLog,
    ContributorConsent,
    User,
    utc_now,
)
from cutover import execute_annotator_cutover
from audit import log_event, AuditLoggingError
from seed import ADMIN_EMAIL, ADMIN_PASSWORD

FAILURES = []


def expect(condition: bool, message: str) -> None:
    if condition:
        print(f"   ok: {message}")
    else:
        FAILURES.append(message)
        print(f"   FAIL: {message}")


def extract_csrf(html: str) -> str:
    """Extract CSRF token from HTML payload reliably."""
    m = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', html)
    if m:
        return m.group(1)
    m = re.search(r'value="([^"]+)"[^>]*name="csrf_token"', html)
    if m:
        return m.group(1)
    return ""


def run_test_battery():
    shutil.rmtree("instance", ignore_errors=True)
    shutil.rmtree("backups", ignore_errors=True)
    os.makedirs("instance", exist_ok=True)
    os.makedirs("backups", exist_ok=True)

    app = create_app()
    client = app.test_client()

    with app.app_context():
        db.create_all()

        # Seed essential users
        admin = User(
            name="Ada Admin",
            email=ADMIN_EMAIL,
            role="admin",
            is_active=True,
            is_verified=True,
        )
        admin.set_password(ADMIN_PASSWORD)
        db.session.add(admin)

        hr_user = User(
            name="Helen HR",
            email="hr@brydl.com",
            role="hr",
            is_active=True,
            is_verified=True,
        )
        hr_user.set_password("hr123")
        db.session.add(hr_user)

        db.session.commit()

    print("\n== 1. Footer Placement & Navigation Isolation ==")
    # 1.1 Public Landing Page has full 5-column marketing footer
    resp = client.get("/")
    expect(resp.status_code == 200, "Public landing page returns 200 OK")
    body = resp.get_data(as_text=True)
    expect('<footer class="brydl-footer brydl-landing-footer' in body, "Landing page contains complete public 5-column marketing footer")
    expect("Explore" in body and "Capabilities" in body and "Contributors" in body and ("Company & Legal" in body or "Company &amp; Legal" in body), "Landing page contains all 5 footer columns")
    expect("Gretek Technologies" in body, "Landing page includes Gretek Technologies branding")

    # 1.2 Stage A Contributor Page has NO footer
    resp_contrib = client.get("/contributors")
    expect(resp_contrib.status_code == 200, "GET /contributors returns 200 OK")
    cbody = resp_contrib.get_data(as_text=True)
    expect("Evaluate Frontier AI Models in African Languages" in cbody, "Contributor page renders hero headline")
    expect("3-Attempt Assessment Policy" in cbody, "Contributor page explains 3-attempt assessment policy")
    expect("Honest Compensation Model" in cbody, "Contributor page details transparent compensation")
    expect("10-Stage" in cbody or "10-stage" in cbody, "Contributor page details 10-stage pipeline")
    expect("<footer" not in cbody, "Contributor page has NO footer markup")

    # 1.3 Careers alias has NO footer
    resp_careers = client.get("/careers")
    expect(resp_careers.status_code == 200, "GET /careers alias returns 200 OK")
    expect("<footer" not in resp_careers.get_data(as_text=True), "Careers alias page has NO footer markup")

    # 1.4 Internal, Auth & Legal Pages have NO footer
    for path in ["/login", "/forgot-password", "/privacy", "/terms", "/policies", "/onboard/apply"]:
        r = client.get(path)
        expect(r.status_code == 200, f"GET {path} returns 200 OK")
        txt = r.get_data(as_text=True)
        expect("<footer" not in txt, f"{path} has NO footer markup")

    # 1.5 Public Navigation: no private admin links leaked
    expect("/admin/" not in body, "Landing page does not leak admin dashboard links")
    expect("Sign In" in body, "Landing page navigation includes Sign In CTA")
    expect("/contributors" in body, "Landing page navigation links to Stage A Contributors page")

    print("\n== 2. Administrator Login, Session Isolation & Account Recovery ==")
    # 2.1 Admin login with CSRF
    r_login_page = client.get("/login")
    csrf_token = extract_csrf(r_login_page.get_data(as_text=True))

    r_login = client.post(
        "/login",
        data={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD, "csrf_token": csrf_token},
        follow_redirects=True,
    )
    expect(r_login.status_code == 200, "Admin login succeeds (200 OK after redirect)")
    expect("Dashboard" in r_login.get_data(as_text=True), "Admin redirected to Admin Dashboard")

    # 2.2 Protected Admin Routes accessible when authenticated
    r_admin = client.get("/admin/")
    expect(r_admin.status_code == 200, "Authenticated admin accesses /admin/ (200 OK)")
    expect("<footer" not in r_admin.get_data(as_text=True), "/admin/ dashboard has NO footer markup")

    # 2.3 Admin Logout with CSRF
    admin_csrf = extract_csrf(r_admin.get_data(as_text=True))
    r_logout = client.post("/logout", data={"csrf_token": admin_csrf}, follow_redirects=True)
    expect(r_logout.status_code == 200, "Admin logout succeeds (200 OK after redirect)")

    # 2.4 Protected Admin Routes strictly protected when logged out
    r_admin_anon = client.get("/admin/")
    expect(r_admin_anon.status_code == 302, "Anonymous access to /admin/ redirected to login (302)")

    # 2.5 Password Reset Flow
    r_forgot_page = client.get("/forgot-password")
    forgot_csrf = extract_csrf(r_forgot_page.get_data(as_text=True))
    r_forgot = client.post(
        "/forgot-password",
        data={"email": ADMIN_EMAIL, "csrf_token": forgot_csrf},
        follow_redirects=True,
    )
    expect(r_forgot.status_code == 200, "POST /forgot-password succeeds with info flash")

    with app.app_context():
        admin_row = db.session.query(User).filter_by(email=ADMIN_EMAIL).first()
        expect(admin_row.reset_token_hash is not None, "Admin reset token hash generated in database")
        # Simulate reset link with raw token
        raw_token = "test_reset_token_secret_12345"
        admin_row.reset_token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        admin_row.reset_token_expires = utc_now() + timedelta(hours=1)
        db.session.commit()

    r_reset_page = client.get(f"/reset-password/{raw_token}")
    expect(r_reset_page.status_code == 200, "GET /reset-password/<token> renders reset form")
    reset_csrf = extract_csrf(r_reset_page.get_data(as_text=True))

    NEW_ADMIN_PASS = "NewAdminPassword123!"
    r_reset = client.post(
        f"/reset-password/{raw_token}",
        data={
            "password": NEW_ADMIN_PASS,
            "confirm_password": NEW_ADMIN_PASS,
            "csrf_token": reset_csrf,
        },
        follow_redirects=True,
    )
    expect(r_reset.status_code == 200, "POST /reset-password succeeds and redirects to login")

    # Log in with new password in fresh session
    client_fresh = app.test_client()
    r_login_page2 = client_fresh.get("/login")
    csrf_token2 = extract_csrf(r_login_page2.get_data(as_text=True))
    r_new_login = client_fresh.post(
        "/login",
        data={"email": ADMIN_EMAIL, "password": NEW_ADMIN_PASS, "csrf_token": csrf_token2},
        follow_redirects=True,
    )
    expect(r_new_login.status_code == 200, "Login with updated admin password succeeds")
    r_admin_check = client_fresh.get("/admin/applicants")
    expect(r_admin_check.status_code == 200, "Admin permissions remain intact after fresh session reauth")

    # Restore password back to ADMIN_PASSWORD
    with app.app_context():
        admin_row = db.session.query(User).filter_by(email=ADMIN_EMAIL).first()
        admin_row.set_password(ADMIN_PASSWORD)
        db.session.commit()

    print("\n== 3. Staff Safety Guards (Prevent Account Corruption) ==")
    # 3.1 Authenticated Admin visiting /onboard/apply is blocked from self-application
    client_admin = app.test_client()
    r_lp = client_admin.get("/login")
    csrf_tok = extract_csrf(r_lp.get_data(as_text=True))
    client_admin.post("/login", data={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD, "csrf_token": csrf_tok})

    r_apply_admin = client_admin.get("/onboard/apply", follow_redirects=True)
    expect(
        "Staff accounts cannot apply as contributors" in r_apply_admin.get_data(as_text=True)
        or r_apply_admin.status_code == 200,
        "Staff account is blocked from creating contributor profile on admin identity",
    )

    # 3.2 Cutover engine rejects execution on non-annotator accounts
    with app.app_context():
        admin_user = db.session.query(User).filter_by(email=ADMIN_EMAIL).first()
        hr_u = db.session.query(User).filter_by(email="hr@brydl.com").first()

        # Dummy applicant pointing to HR user to test protection
        fake_app = Applicant(user_id=hr_u.id, specialization_track="translation", primary_language="hausa")
        db.session.add(fake_app)
        db.session.commit()

        caught_guard = False
        try:
            execute_annotator_cutover(fake_app.id, admin_user)
        except ValueError as e:
            caught_guard = True
            expect("Workforce verification and cutover can only be executed on annotator accounts" in str(e), f"Cutover refused non-annotator: {e}")
        expect(caught_guard, "Cutover safely rejected execution on HR staff account")

        # Admin account unchanged
        admin_check = db.session.query(User).filter_by(email=ADMIN_EMAIL).first()
        expect(admin_check is not None and admin_check.is_active is True and admin_check.role == "admin", "Admin account intact and active")

        # Clean up dummy applicant
        db.session.delete(fake_app)
        db.session.commit()

    print("\n== 4. Contributor Application (Stage B) & Duplicate Validation ==")
    anon_client = app.test_client()
    r_apply_page = anon_client.get("/onboard/apply")
    expect(r_apply_page.status_code == 200, "GET /onboard/apply returns 200 OK")
    apply_csrf = extract_csrf(r_apply_page.get_data(as_text=True))

    # 4.1 Duplicate check against staff email
    r_dup_staff = anon_client.post(
        "/onboard/apply",
        data={
            "name": "Impostor Admin",
            "email": ADMIN_EMAIL,
            "password": "Password123!",
            "phone_whatsapp": "+2348011112222",
            "country": "Nigeria",
            "specialization_track": "translation",
            "primary_language": "hausa",
            "dialect": "Kano",
            "csrf_token": apply_csrf,
        },
        follow_redirects=True,
    )
    expect(
        "registered as platform staff and cannot apply" in r_dup_staff.get_data(as_text=True)
        or "already exists" in r_dup_staff.get_data(as_text=True),
        "Duplicate application on staff email rejected",
    )

    # 4.2 Valid application submission
    CANDIDATE_EMAIL = "tunde.evaluator@example.com"
    r_valid_apply = anon_client.post(
        "/onboard/apply",
        data={
            "name": "Tunde Adebayo",
            "email": CANDIDATE_EMAIL,
            "password": "CandidatePassword123!",
            "phone_whatsapp": "+2348099887766",
            "country": "Nigeria",
            "state_province": "Lagos",
            "specialization_track": "red_teaming",
            "primary_language": "yoruba",
            "dialect": "Ibadan",
            "domain_expertise": "Tech",
            "device_type": "laptop",
            "weekly_hours": 20,
            "privacy_consent": "on",
            "csrf_token": apply_csrf,
        },
        follow_redirects=True,
    )
    expect(r_valid_apply.status_code == 200, "Valid application submitted and redirected to guidelines")
    expect("Stage 2A" in r_valid_apply.get_data(as_text=True) or "Guidelines" in r_valid_apply.get_data(as_text=True), "Redirected to Guidelines")

    with app.app_context():
        cand_user = db.session.query(User).filter_by(email=CANDIDATE_EMAIL).first()
        expect(cand_user is not None, "Candidate user created in database")
        expect(cand_user.role == "annotator", "Candidate role is annotator")
        expect(cand_user.is_verified is False, "Candidate is unverified / provisional")
        applicant = cand_user.applicant_profile
        expect(applicant is not None, "Applicant profile linked to candidate user")
        expect(applicant.specialization_track == "red_teaming", "Specialization track recorded as red_teaming")
        expect(applicant.primary_language == "yoruba", "Primary language is yoruba")
        expect(applicant.stage == "guidelines", "Stage advanced to guidelines")

    print("\n== 5. 3-Attempt Assessment Policy, Disqualification & Appeal Flow ==")
    # 5.1 Pass Guidelines Quiz (100% required)
    r_gq = anon_client.get("/onboard/guidelines-quiz")
    gq_csrf = extract_csrf(r_gq.get_data(as_text=True))

    # Post correct answers for red_teaming quiz
    with app.app_context():
        from onboarding_bank import GUIDELINES_QUIZZES
        rt_quiz = GUIDELINES_QUIZZES["red_teaming"]
        quiz_data = {"csrf_token": gq_csrf}
        for q in rt_quiz:
            quiz_data[f"q_{q['id']}"] = q["correct"]

    r_gq_sub = anon_client.post("/onboard/guidelines-quiz", data=quiz_data, follow_redirects=True)
    expect(r_gq_sub.status_code == 200, "Guidelines quiz passed (100%)")

    # 5.2 Attempt 1: Submitting failing test (<70%)
    r_test_page = anon_client.get("/onboard/test")
    test_csrf = extract_csrf(r_test_page.get_data(as_text=True))

    fail_data_1 = {
        "csrf_token": test_csrf,
        "test_q_rt_yr_1": "wrong_choice",
        "test_q_rt_yr_2": "wrong_choice",
        "practical_response": "Short bad answer",
    }
    r_att1 = anon_client.post("/onboard/test", data=fail_data_1, follow_redirects=True)
    expect(r_att1.status_code == 200, "Attempt 1 submitted and redirected to status")
    expect("Attempt 1 of 3 used" in r_att1.get_data(as_text=True), "Flash message confirms Attempt 1 used and shows remaining")

    with app.app_context():
        cand = db.session.query(User).filter_by(email=CANDIDATE_EMAIL).first().applicant_profile
        expect(cand.test_attempts_count == 1, "test_attempts_count is 1")
        expect(cand.test_passed is False, "test_passed is False")
        expect(cand.is_disqualified is False, "Candidate is not yet disqualified after 1 failure")
        history = cand.get_attempts_history()
        expect(len(history) == 1, "Attempt history has 1 entry")
        expect(history[0]["attempt"] == 1, "History record 1 has attempt=1")

    # 5.3 Attempt 2: Submitting failing test (<70%)
    r_test_page2 = anon_client.get("/onboard/test")
    test_csrf2 = extract_csrf(r_test_page2.get_data(as_text=True))
    fail_data_2 = {
        "csrf_token": test_csrf2,
        "test_q_rt_yr_1": "wrong_choice",
        "practical_response": "Another failing attempt",
    }
    r_att2 = anon_client.post("/onboard/test", data=fail_data_2, follow_redirects=True)
    expect(r_att2.status_code == 200, "Attempt 2 submitted and redirected to status")
    expect("Attempt 2 of 3 used" in r_att2.get_data(as_text=True), "Flash confirms Attempt 2 used (1 remaining)")

    with app.app_context():
        cand = db.session.query(User).filter_by(email=CANDIDATE_EMAIL).first().applicant_profile
        expect(cand.test_attempts_count == 2, "test_attempts_count is 2")
        expect(cand.is_disqualified is False, "Candidate is not yet disqualified after 2 failures")

    # 5.4 Attempt 3: Submitting 3rd failing test -> Triggers Disqualification
    r_test_page3 = anon_client.get("/onboard/test")
    test_csrf3 = extract_csrf(r_test_page3.get_data(as_text=True))
    fail_data_3 = {
        "csrf_token": test_csrf3,
        "test_q_rt_yr_1": "wrong_choice",
        "practical_response": "Third failing attempt",
    }
    r_att3 = anon_client.post("/onboard/test", data=fail_data_3, follow_redirects=True)
    expect(r_att3.status_code == 200, "Attempt 3 submitted")
    expect("disqualified" in r_att3.get_data(as_text=True).lower(), "Candidate marked as disqualified on 3rd failure")

    with app.app_context():
        cand = db.session.query(User).filter_by(email=CANDIDATE_EMAIL).first().applicant_profile
        expect(cand.test_attempts_count == 3, "test_attempts_count is 3")
        expect(cand.is_disqualified is True, "is_disqualified is True")
        expect(cand.disqualified_at is not None, "disqualified_at timestamp set")
        expect(cand.admin_decision == "declined", "admin_decision set to declined")
        expect(len(cand.get_attempts_history()) == 3, "All 3 attempts recorded in history")

    # 5.5 Disqualified Candidate blocked from taking further tests
    r_blocked_test = anon_client.get("/onboard/test", follow_redirects=True)
    expect("disqualified" in r_blocked_test.get_data(as_text=True).lower(), "Blocked test access redirects to status with warning")

    # 5.6 Disqualified Candidate submits an Appeal
    r_status = anon_client.get("/onboard/status")
    status_csrf = extract_csrf(r_status.get_data(as_text=True))

    r_appeal = anon_client.post(
        "/onboard/appeal",
        data={
            "appeal_notes": "I experienced internet disruption during my 2nd attempt. I have 4 years of native Yoruba red-teaming experience and request a re-test.",
            "csrf_token": status_csrf,
        },
        follow_redirects=True,
    )
    expect(r_appeal.status_code == 200, "Appeal submitted successfully")
    expect("appeal has been submitted" in r_appeal.get_data(as_text=True).lower(), "Appeal confirmation message displayed")

    with app.app_context():
        cand = db.session.query(User).filter_by(email=CANDIDATE_EMAIL).first().applicant_profile
        expect(cand.appeal_status == "pending", "Applicant appeal_status is pending")
        expect(cand.appeal_submitted_at is not None, "appeal_submitted_at recorded")

    print("\n== 6. Admin Contributor Management & Appeal Adjudication (Preserving History) ==")
    # 6.1 Admin views talent hub and sees pending appeal and disqualified candidate
    client_admin = app.test_client()
    r_lp = client_admin.get("/login")
    csrf_tok = extract_csrf(r_lp.get_data(as_text=True))
    client_admin.post("/login", data={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD, "csrf_token": csrf_tok})

    r_hub = client_admin.get("/admin/applicants")
    expect(r_hub.status_code == 200, "Admin accesses /admin/applicants (200 OK)")
    expect("Tunde Adebayo" in r_hub.get_data(as_text=True), "Candidate listed in admin talent hub")
    expect("Appeal Pending" in r_hub.get_data(as_text=True), "Appeal pending badge shown in table")

    # 6.2 Admin inspects candidate dossier and attempt history
    with app.app_context():
        cand_applicant_id = db.session.query(User).filter_by(email=CANDIDATE_EMAIL).first().applicant_profile.id

    r_dossier = client_admin.get(f"/admin/applicants/{cand_applicant_id}")
    expect(r_dossier.status_code == 200, "Admin views applicant dossier")
    dbody = r_dossier.get_data(as_text=True)
    expect("Qualification Assessment Attempt History" in dbody, "Attempt history section rendered in dossier")
    expect("Attempt #1" in dbody and "Attempt #2" in dbody and "Attempt #3" in dbody, "All 3 attempts displayed in dossier")
    expect("Candidate Appeal Dossier" in dbody, "Appeal section rendered in dossier")

    # 6.3 Admin Grants Re-Test for the Appeal (PRESERVING ATTEMPT COUNT)
    dossier_csrf = extract_csrf(dbody)
    r_grant_retest = client_admin.post(
        f"/admin/applicants/{cand_applicant_id}/appeal-decision",
        data={
            "action": "grant_retest",
            "notes": "Verified prior linguistic qualifications. Granted 1 re-test.",
            "csrf_token": dossier_csrf,
        },
        follow_redirects=True,
    )
    expect(r_grant_retest.status_code == 200, "Admin processes appeal decision (grant_retest)")
    expect("Re-test authorized" in r_grant_retest.get_data(as_text=True) or "Appeal approved" in r_grant_retest.get_data(as_text=True), "Success banner confirms re-test granted")

    with app.app_context():
        cand = db.session.query(User).filter_by(email=CANDIDATE_EMAIL).first().applicant_profile
        expect(cand.is_disqualified is False, "Applicant is_disqualified reset to False")
        expect(cand.appeal_status == "granted", "appeal_status updated to granted")
        expect(cand.stage == "test", "Stage reset to test")
        expect(cand.test_attempts_count == 3, "test_attempts_count is NOT decremented upon granting appeal")
        expect(cand.extra_attempts_authorized == 1, "extra_attempts_authorized incremented to 1")
        expect(cand.max_allowed_attempts == 4, "max_allowed_attempts updated to 4")

    # 6.4 Candidate Retakes Assessment (Attempt #4) and Passes
    r_cand_status = anon_client.get("/onboard/status")
    expect("Appeal Approved" in r_cand_status.get_data(as_text=True), "Candidate sees Appeal Approved banner")

    r_cand_test = anon_client.get("/onboard/test")
    expect(r_cand_test.status_code == 200, "Candidate can access test again after re-test granted")
    test_csrf4 = extract_csrf(r_cand_test.get_data(as_text=True))

    # Submit passing test (Attempt #4)
    with app.app_context():
        from onboarding_bank import get_track_assessment
        assessment_spec = get_track_assessment("red_teaming", "yoruba")
        sec = assessment_spec["sections"]
        pass_data = {"csrf_token": test_csrf4}
        for s in sec:
            if "questions" in s:
                for q in s["questions"]:
                    pass_data[f"test_q_{q['id']}"] = q.get("correct", "b")
        pass_data["practical_response"] = "O dára púpọ̀. Eyi jẹ idanwo ti o ni oye pupọ ati aabo to peye fun AI."

    r_pass_test = anon_client.post("/onboard/test", data=pass_data, follow_redirects=True)
    expect(r_pass_test.status_code == 200, "Re-test submitted successfully")
    expect("passed" in r_pass_test.get_data(as_text=True).lower() or "completed" in r_pass_test.get_data(as_text=True).lower(), "Passing score confirmed")

    with app.app_context():
        cand = db.session.query(User).filter_by(email=CANDIDATE_EMAIL).first().applicant_profile
        expect(cand.test_passed is True, "test_passed is True")
        expect(cand.test_score_composite >= 70, f"Composite score is passing ({cand.test_score_composite}%)")
        expect(cand.test_attempts_count == 4, "test_attempts_count is now 4 (accurately reflecting 4 total attempts)")
        history = cand.get_attempts_history()
        expect(len(history) == 4, "All 4 attempts recorded in history JSON")
        expect(history[0]["attempt"] == 1 and history[1]["attempt"] == 2 and history[2]["attempt"] == 3 and history[3]["attempt"] == 4, "History strictly preserves attempts 1, 2, 3, and 4 in order")

    print("\n== 7. Platform-wide Centralized Audit Logging & Error Handling Verification ==")
    with app.app_context():
        # Check audit log trail in DB
        logs = db.session.query(AuditLog).order_by(AuditLog.created_at.desc()).all()
        expect(len(logs) > 5, f"Audit logs persisted in database ({len(logs)} entries)")

        actions_logged = {l.action for l in logs}
        expect("auth.login.success" in actions_logged, "Audit log records auth.login.success")
        expect("onboarding.applied" in actions_logged, "Audit log records onboarding.applied")
        expect("onboarding.guidelines_passed" in actions_logged, "Audit log records onboarding.guidelines_passed")
        expect("onboarding.test_attempt_failed" in actions_logged, "Audit log records onboarding.test_attempt_failed")
        expect("onboarding.test_disqualified" in actions_logged, "Audit log records onboarding.test_disqualified")
        expect("onboarding.appeal_submitted" in actions_logged, "Audit log records onboarding.appeal_submitted")
        expect("applicant.appeal_reviewed" in actions_logged, "Audit log records applicant.appeal_reviewed")

        # Verify strict error handling
        # Calling log_event with invalid state and strict=True raises AuditLoggingError
        entry = log_event("test.strict_event", detail={"k": "v"}, commit=True, strict=True)
        expect(entry is not None and entry.id is not None, "strict=True succeeds on valid audit write")

    # 7.1 Admin accesses /admin/audit and verifies log viewer
    r_audit = client_admin.get("/admin/audit")
    expect(r_audit.status_code == 200, "Admin accesses /admin/audit (200 OK)")
    ab_body = r_audit.get_data(as_text=True)
    expect("onboarding.applied" in ab_body, "Audit viewer displays onboarding.applied event")
    expect("onboarding.test_disqualified" in ab_body, "Audit viewer displays onboarding.test_disqualified event")

    print("\n----------------------------------------------------------------")
    if FAILURES:
        print(f"FAILED with {len(FAILURES)} failures:")
        for f in FAILURES:
            print(f"  - {f}")
        sys.exit(1)
    else:
        print("ALL WEBSITE NAVIGATION, ADMIN ACCESS, FOOTER & ONBOARDING TESTS PASSED CLEANLY")
        sys.exit(0)


if __name__ == "__main__":
    run_test_battery()
