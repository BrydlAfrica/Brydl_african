# Brydl AI — African-Language AI Evaluation, Safety & Red-Teaming Platform

**Developed and Operated by Gretek Technologies Limited, Nigeria (RC: 10048591)**  
**Official Domain:** [https://brydldata.com.ng](https://brydldata.com.ng)  
**Current Release:** `v14.0.0-sealed`  
**Stack:** Python 3.11+ · Dual-Stack ASGI (FastAPI 0.115 + Flask 3 via `a2wsgi`) · SQLAlchemy 2 · PostgreSQL (Supabase) / SQLite · Gunicorn + UvicornWorker · Alembic Migrations

---

## Overview

**Brydl AI** is an enterprise-grade African-language artificial intelligence evaluation, safety testing, and reinforcement learning platform. Developed by **Gretek Technologies Limited**, Brydl bridges the critical cross-lingual safety gap for frontier foundation models, conversational agents, and speech systems across major African languages including **Hausa, Yoruba, Igbo, and Nigerian Pidgin**.

Brydl provides end-to-end infrastructure for:
1. **Adversarial Red-Teaming & Safety Probing (RedLab):** Dynamic, multi-turn red-teaming against client LLM targets to uncover jailbreaks, harmful regional socio-political content, and dialectal vulnerabilities.
2. **Supervised Fine-Tuning (SFT) & Gold Pairs:** High-accuracy translation, cultural idiomatic rewriting, and domain-specialized dataset generation.
3. **Reinforcement Learning from Human Feedback (RLHF):** Pairwise preference ranking, multi-dimensional rubric scoring, and Fleiss' Kappa consensus arbitration.
4. **9-Stage Workforce Funnel:** Two-tier workforce isolation (Stage B provisional sandbox vs Stage C verified cutover) with HR screening and 3-attempt assessment policies.
5. **Exact Decimal Financial Ledgers:** Automated Paystack disbursements in Nigerian Naira (NGN) with parallel USD base tracking and database-level idempotency.

---

## Architectural Stack & Topology

```
+--------------------------------------------------------------------------------------------------+
|                                    CLIENT BROWSER / API CONSUMER                                 |
+--------------------------------------------------------------------------------------------------+
                                                 │
                                                 ▼
+--------------------------------------------------------------------------------------------------+
|                      Gunicorn (1 Worker) + UvicornWorker (ASGI Entrypoint: asgi.py)              |
+--------------------------------------------------------------------------------------------------+
                        │                                                   │
     HTTP /* (HTML UI / REST API / Admin)                 HTTP /redlab/* (Async AI Safety Turns)
                        │                                                   │
                        ▼                                                   ▼
+-----------------------------------------------+   +----------------------------------------------+
|             FLASK 3.1.3 (WSGI)                |   |             FASTAPI 0.115.12 (ASGI)          |
|  Wrapped via a2wsgi.WSGIMiddleware            |   |  Mounted under /redlab                       |
|                                               |   |                                              |
|  • 11 Modular Blueprints (161 Routes)         |   |  • Session Turn API (/redlab/v1/sessions/..) |
|  • Flask-Login Auth + CSRF Protection         |   |  • Adversarial Breach Flagging (/messages/..)|
|  • Jinja2 Dark Theme UI + Vanilla JS          |   |  • Session Conclude & QA Queue Handoff       |
|  • Audit Logging (Atomic, Tamper-Evident)     |   |  • SSRF-Hardened Client Connector            |
|  • Background Job Runner (jobs.py)            |   |  • Healthz Probes & JSON Error Boundaries    |
+-----------------------------------------------+   +----------------------------------------------+
                        │                                                   │
                        └───────────────────────┬───────────────────────────┘
                                                │
                                                ▼
+--------------------------------------------------------------------------------------------------+
|                      SHARED PERSISTENCE LAYER & DOMAIN MODELS                                    |
|   • SQLAlchemy 2.0 ORM (28 Tables: 24 Core Flask Models + 4 RedLab Models)                       |
|   • MultiFernet Encryption: Bank Accounts (security_crypto.py) & LLM API Keys (redlab/crypto.py) |
|   • Alembic Migration Engine: 29 Ordered, Linear Migrations                                      |
+--------------------------------------------------------------------------------------------------+
                                                │
                                                ▼
+--------------------------------------------------------------------------------------------------+
|                 DATABASE: SQLite (Local Dev) / PostgreSQL on Supabase (Production)               |
+--------------------------------------------------------------------------------------------------+
```

---

## Key Platform Features

- **RedLab Dynamic AI Red-Teaming (FastAPI):** High-concurrency async chat interface connecting to external client LLM endpoints with RFC 1918 / Cloud Metadata SSRF IP blocking and socket pinning.
- **Two-Tier Workforce System:** Stage B provisional annotators are quarantined to a provisional workspace with a 20 task/day limit until cleared by the HR desk for Stage C atomic cutover.
- **3-Attempt Assessment Policy & Appeals:** Onboarding candidates receive up to 3 assessment attempts; disqualified applicants can submit formal appeals to the HR review desk.
- **AES-128-CBC MultiFernet Encryption:** Zero plaintext sensitive credentials. 10-digit NUBAN bank accounts and client LLM API keys are encrypted at rest with key rotation capabilities.
- **Exact Decimal Financial Ledgers:** All currency amounts, balances, and Paystack disbursements use Python's `decimal.Decimal` to eliminate binary floating-point drift.
- **Multi-Dimensional Rubrics (RLHF Phase 5):** Projects support up to 6 custom rubric dimensions on 1–5 Likert scales with granular defect taxonomy tagging.
- **Multi-Annotator Consensus Engine:** Fleiss' Kappa inter-annotator agreement scoring with automatic approval and PM/Auditor arbitration.
- **NDPA 2023 Multi-Version Legal Registry:** Versioned legal packs (Terms 2.1, Privacy Notice 1.1, Contributor Policies 1.0) with immutable consent logging and automated transcript retention runners.
- **Hausa Character Helper Toolbar:** Virtual on-screen toolbar for authentic Latin Hausa orthography (`ɓ`, `ɗ`, `ƙ`, `ƴ`, `ʼR`).
- **Comprehensive Test Battery:** 60 standalone automated test suites (1,412 assertions) passing at 100%.

---

## Quick-Start & Development Setup

### 1. Clone & Setup Virtual Environment
```bash
git clone https://github.com/BrydlAfrica/Brydl_african.git
cd Brydl_african/brydl-dashboard
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Initialize Database & Seed Development Users
```bash
python3 seed.py
```

*Default Development Credentials:*
- **Administrator:** `admin@brydl.com` / `admin123`
- **HR Specialist:** `hr@brydl.com` / `hr123`
- **Project Manager:** `pm@brydl.com` / `pm123`
- **QA Reviewer:** `qa@brydl.com` / `qa123`
- **Consensus Auditor:** `auditor@brydl.com` / `auditor123`
- **Annotators:** `annotator1@brydl.com` … `annotator5@brydl.com` / `annotator123`

### 3. Run the Complete Test Battery (60 Suites)
```bash
bash tests/run_all.sh
```

### 4. Start the Application Server
```bash
# Production ASGI Server (Gunicorn + UvicornWorker):
gunicorn -k uvicorn.workers.UvicornWorker --workers 1 asgi:app

# Or Local Development:
flask --app app run --port 5000
```

---

## Production Deployment & Sealing

Brydl is configured for single-click deployment to **Render** backed by **Supabase PostgreSQL**:

- **Blueprint:** `render.yaml` automatically executes database migrations (`flask --app app db upgrade`) on every build.
- **Worker Configuration:** Production strictly uses `--workers 1` to enforce client LLM sliding-window rate limiting in-process.
- **Health Check Probe:** `/redlab/healthz` returns static JSON (`200 OK`) independently of database state.

---

## Corporate Attribution & Legal

**Brydl AI** is developed and operated by **Gretek Technologies Limited**, a private limited liability company incorporated under the Companies and Allied Matters Act (CAMA) 2020, Federal Republic of Nigeria (**RC: 10048591**).

- **General & Enterprise Inquiries:** `inquiry@brydldata.com.ng`
- **Data Protection Officer / Privacy Desk:** `privacy@brydldata.com.ng`
- **Corporate Registry:** Corporate Affairs Commission (CAC), Nigeria (RC: 10048591)

*Brydl AI © 2026 Gretek Technologies Limited. All rights reserved.*
