# Changelog

All notable changes to the **Brydl AI Platform** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [14.1.0] - 2026-12-07

### Added
- **Outbound Email Subsystem & Live Diagnostic Tester:**
  - Added live diagnostic probe tester `mailer.test_smtp_connection(test_recipient)` supporting both SSL (port 465) and STARTTLS (port 587) with detailed handshake, authentication, and connection error reporting.
  - Added Admin Live SMTP Diagnostic Test interface and endpoint (`POST /admin/settings/smtp-test`) in `routes/admin.py` and `templates/admin/settings.html`.
  - Added canonical `SITE_URL` domain resolution in `routes/auth.py` ensuring password reset links resolve to the exact configured production domain (e.g. `https://brydldata.com.ng`).
  - Added development mode notification flash containing the direct reset URL when SMTP is disabled so local testers and developers are never blocked.
- **Executive Staff & Contributor In-App Communications Hub:**
  - Expanded `models.FeedbackThread` with Migration 27 (`d1e2f3a4b5c6`): added `recipient_id`, `target_role`, `priority`, foreign key constraint, and composite query indexes.
  - Enabled Executive Staff (Admin, Project Manager, HR, QA Reviewer, Auditor) to compose direct 1-on-1 messages to any contributor or staff member with priority levels (`urgent`, `normal`, `low`).
  - Implemented role-targeted announcement broadcasts (`target_role` in `all`, `annotator`, `staff`, `pm`, `hr`, `qa`, `auditor`).
  - Redesigned Communications Hub UI (`templates/staff/feedback.html`) with category tabs (All, Direct Messages, Support Desk, Announcements), priority tags, participant metadata, and adaptive role-based composers.
  - Upgraded Thread View (`templates/staff/feedback_thread.html`) with interactive message timeline, conversation participant badges, reply composer, and thread resolution / reopening controls.
  - Integrated in-app notification routing for direct messages (`message.direct`), conversation replies (`message.reply`), announcements (`broadcast.new`), and status transitions (`feedback.resolved`, `feedback.reopened`).
- **Comprehensive Verification & Test Suite:**
  - Added `tests/test_communications_hub.py` validating SMTP probes, reset link resolution, direct messaging, role filtering, conversation threads, and audit event logs.
  - All 61 test suites in the Brydl test battery passing cleanly (`bash tests/run_all.sh`).

---

## [14.0.0] - 2026-12-07

### Added
- **Corporate Entity Incorporation:** Formally registered and incorporated under **Gretek Technologies Limited (RC: 10048591)** pursuant to the Companies and Allied Matters Act (CAMA) 2020, Federal Republic of Nigeria.
- **RedLab AI Red-Teaming Subsystem (Phases 1–9):**
  - High-concurrency async **FastAPI** sub-application mounted at `/redlab` via `asgi:app` and `a2wsgi`.
  - Non-blocking async client connector (`redlab/connector.py`) with exponential backoff and secret header masking.
  - SSRF & DNS rebinding guard (`redlab/ssrf.py`) blocking RFC 1918 private IPs, loopback, and Cloud Metadata with IP socket pinning.
  - Dedicated AES-128-CBC / HMAC-SHA256 MultiFernet cryptographic engine for client model API keys (`redlab/crypto.py`).
  - Adversarial multi-turn dialogue turn API (`/redlab/v1/sessions/{sid}/turn`), breach flagging (`/messages/{mid}/flag`), and QA handoff (`/sessions/{sid}/conclude`).
  - Native OpenAI and ShareGPT JSONL fine-tuning dataset export pipelines (`redlab/exports.py`).
  - Adversarial attack seed bank for Hausa, Yoruba, Igbo, and Nigerian Pidgin dialects (`redlab/seeds.py`).
- **9-Stage Workforce Recruitment & Screening Funnel:**
  - Track-specific screening assessments across 5 African AI specializations.
  - 3-attempt assessment policy with attempt tracking, automated disqualification, and HR appeal arbitration workflow.
  - Two-tier workforce quarantine (Stage B provisional sandbox with 20 task/day limit vs Stage C verified cutover).
  - Atomic verification cutover engine transitioning provisional history, QA scores, and earnings to official accounts.
- **Career Progression & Specialist Pathways:**
  - Language Squad Pod Lead status and domain specialist badges (`models.CareerPromotionRequest`).
  - Contributor portfolio hub (`/annotator/portfolio`) tracking milestones, average QA ratings, and promotion requests.
- **Quality Standards & Multi-Dimensional Rubrics (RLHF Phase 5):**
  - Project rubric builder supporting up to 6 custom dimensions on 1–5 Likert scales.
  - Granular defect taxonomy tagging (Translation, Hallucination, Cultural Nuance, Format, Safety).
  - Fleiss' Kappa multi-annotator consensus engine with Auditor binding arbitration.
- **NDPA 2023 Multi-Version Legal & Consent Registry:**
  - Versioned legal pack: Contributor Terms & Conditions (v2.1), Privacy Notice (v1.1), Contributor Policies (v1.0).
  - Immutable `contributor_consents` table capturing timestamped SHA-256 document content hashes and IP addresses.
  - Automated transcript data retention runner (`redlab/retention.py`).
- **Transactional Communications & Email Layer:**
  - Branded transactional emails for password reset, enterprise scoping inquiries, workforce activation, and notification mirroring.
  - Standardized email signatures with `Gretek Technologies Limited (RC: 10048591)`.

### Changed
- Refactored server entry point to `asgi:app` (Gunicorn + UvicornWorker).
- Upgraded financial ledger to exact `Decimal` arithmetic with parallel USD/NGN real-time currency conversion.
- Hardened reverse-proxy client IP handling via `ProxyFix(x_for=1, x_proto=1)`.

### Security
- Verified zero plaintext secrets in database models (`scripts/check_no_plaintext_keys.py`).
- Verified zero blocking calls in async coroutines (`scripts/check_no_async_blocking.py`).
- Enforced strict architectural boundary contracts (`import-linter`).
- 60/60 passing automated test suites (1,412 verified assertions).

---

## [13.1.0] - 2026-11-20

### Added
- Parallel NGN currency display across all contributor and administrative financial ledgers (`USD_TO_NGN_RATE`).
- Project Manager qualification quiz designer with preview simulator and qualified roster allocation.
- Consensus Auditor binding arbitration console for contested QA reviews.
- CSV/JSONL batch task import with dry-run cost estimation and syntax validation.
- Opt-in SMTP notification mirror of in-app bell feed (`models.User.email_notifications_opt_in`).
- Hausa special-character helper toolbar (ɓ, ɗ, ƙ, ƴ, ʼR) on contributor annotation workspace.

---

## [13.0.0] - 2026-11-10

### Added
- Project Manager (PM) staff role and command center.
- Dynamic site settings and maintenance mode controls.
- Internal feedback and messaging thread system (`models.FeedbackThread`, `models.FeedbackReply`).
- Compound performance indexes for high-volume task and submission tables.
- Database snapshot backup and verification CLI (`backup.py`).
