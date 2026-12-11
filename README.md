# Worthy — AI Job Intelligence & Career Platform

Worthy is an AI-powered job verification and career intelligence platform that helps candidates evaluate whether a job opportunity is safe, fairly paid, and aligned with their profile before applying.

## Key Capabilities

- **Verify Any Job**: Supports pasted text, job URLs (JSON-LD `@graph`, OpenGraph, SSRF-protected scraping), PDF/DOCX/TXT documents, and job screenshots (RapidOCR + image preprocessing).
- **Fraud, Trust & Salary Intelligence**: Combines Scikit-learn models (`fake_detector.pkl`, `salary_model.pkl`), rule-based red-flag detection, email domain trust classification, and Risk × Fit decision matrices.
- **Adaptive User-Behavior Learning**: Learns continuously from real user outcomes and 1-click feedback (`accurate`, `scam`, `legit`, `actual_salary_lpa`) stored in SQLite (`adaptive_weights`) to calibrate fraud probabilities and salary estimates over time.
- **PDF-Only ATS Checker & Multi-Template Resume Maker**: Scores uploaded PDF resumes (0–100) and builds strict single-column ATS resumes across three templates (**Classic ATS**, **Modern Tech ATS**, **Executive Minimal ATS**) with live preview and `< 10 MB` PDF/DOCX export.
- **Interactive Career Roadmaps**: `roadmap.sh`-style skill trees with Beginner, Intermediate, and Experienced tracks, curated resources, and resume skill-gap matching.
- **Aria — Worthy Career Guide**: API-backed AI assistant (`LLM_API_KEY`) grounded in the user's saved resume, Job Passports, and active roadmap.
- **Production Security**: OWASP Top 10 security headers (CSP, HSTS, `X-Frame-Options: DENY`, `nosniff`), `HttpOnly`/`SameSite` sessions, CSRF protection, rate limiting, and XSS escaping.

## Project Structure

```text
worthy/
├── app.py                         # Flask application & API routes
├── requirements.txt               # Python dependencies
├── render.yaml                    # Render deployment configuration
├── security_headers.nginx.conf    # Nginx security headers template
├── .env.example                   # Environment variable template
├── fake_detector.pkl              # Trained Random Forest fraud classifier
├── salary_model.pkl               # Trained Gradient Boosting salary regressor
├── label_encoders.pkl             # Categorical encoders
├── services/                      # Modular backend services
│   ├── adaptive_learning_service.py
│   ├── agent_service.py
│   ├── ats_service.py
│   ├── auth_service.py
│   ├── db.py
│   ├── decision_engine.py
│   ├── fraud_service.py
│   ├── intelligence_service.py
│   ├── job_schema.py
│   ├── matching_service.py
│   ├── ocr_engine.py
│   ├── passport_service.py
│   ├── resume_builder_service.py
│   ├── roadmap_service.py
│   ├── salary_service.py
│   └── universal_input_service.py
├── templates/
│   └── index.html                 # Apple Liquid Glass SPA frontend
├── static/
│   ├── css/worthy.css
│   └── js/main.js
├── scripts/
│   └── ml_training/               # Offline dataset generation & training scripts
└── tests/                         # Organized unit & integration test suites
    ├── conftest.py
    ├── test_adaptive_learning.py
    ├── test_aria_agent.py
    ├── test_ats_resume_and_roadmaps.py
    ├── test_auth_and_db.py
    ├── test_core_fixes.py
    ├── test_schema_and_domain.py
    └── test_security_and_seo.py
```

## Quick Start

1. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```
2. **Configure environment**
   ```bash
   cp .env.example .env
   # Set SECRET_KEY and LLM_API_KEY in .env
   ```
3. **Run the server**
   ```bash
   python app.py
   ```
   Open `http://127.0.0.1:5000`.

## Running Tests

```bash
pytest tests/ -v
```
