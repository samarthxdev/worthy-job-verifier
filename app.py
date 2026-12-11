"""
app.py
======
Production-Hardened Flask Server for JobGuard Job Verification & Decision Support Platform.
Enforces:
1. Environment Variable Configuration & Production Secrets
2. Strict Security Headers (CSP, Frame Options, X-Content-Type, Referrer-Policy, HSTS)
3. CORS Restrictions & Allowed Origins
4. Secure File Upload Ingestion with werkzeug secure_filename & sanitization
5. Structured Error Handling & Sanitized Exception Responses (No Stack Trace Leaks)
6. Simple In-Memory Rate Limiting
7. Public SEO Routes (robots.txt, sitemap.xml, Schema.org metadata)
"""

import os
import time
import uuid
import hmac
import secrets
import shutil
import tempfile
import urllib.parse
from functools import wraps

def _load_dotenv_file():
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env')
    if not os.path.exists(env_path):
        return
    try:
        with open(env_path, 'r', encoding='utf-8') as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                k, v = line.split('=', 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k and k not in os.environ:
                    os.environ[k] = v
    except Exception:
        pass

_load_dotenv_file()
from flask import Flask, render_template, request, jsonify, send_from_directory, make_response, session, Response
from werkzeug.utils import secure_filename
from werkzeug.middleware.proxy_fix import ProxyFix

from services.db import get_db_backend_info
from services.adaptive_learning_service import AdaptiveLearningService
from services import (
    JobIntelligenceService, ResumeIntelligenceService, JobMatchingService,
    ApplicationDecisionEngine, RiskFitMatrixService, ExplanationEngineService,
    JobPassportService, JobFeedbackStore, UniversalInputRouter, NormalizedJob, AuthService,
    ATSCheckerService, ResumeBuilderService, RoadmapService, AIAgentService,
    COMPANY_SIZES, EXPERIENCE_LEVELS, DEGREES, JOB_TYPES, INDUSTRIES, EMAIL_DOMAINS
)

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

# Production Configuration
_env_secret = os.environ.get('SECRET_KEY', '').strip()
if not _env_secret or _env_secret.startswith('jobguard_change_this'):
    if os.environ.get('FLASK_ENV') == 'production':
        app.logger.warning("SECRET_KEY is not set in production; generating an ephemeral per-process key.")
    _env_secret = secrets.token_hex(32)
app.config['SECRET_KEY'] = _env_secret
app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024  # 10 MB Limit
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
_is_prod_https = (
    os.environ.get('FORCE_HTTPS', '').lower() == 'true'
    or os.environ.get('RENDER', '').lower() == 'true'
    or os.environ.get('FLASK_ENV', '').lower() == 'production'
)
app.config['SESSION_COOKIE_SECURE'] = _is_prod_https
ALLOWED_EXTENSIONS = {'pdf', 'docx', 'txt', 'png', 'jpg', 'jpeg', 'webp'}

# Rate Limiting Tracker (bounded to prevent unbounded memory growth)
REQUEST_HISTORY = {}
MAX_TRACKED_IPS = 2000

def rate_limit(max_per_minute=30):
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            if app.config.get('TESTING'):
                return f(*args, **kwargs)
            ip = request.remote_addr or '127.0.0.1'
            key = f"{ip}:{f.__name__}"
            now = time.time()
            if len(REQUEST_HISTORY) > MAX_TRACKED_IPS:
                stale_keys = [k for k, v in REQUEST_HISTORY.items() if not v or (now - v[-1]) >= 60]
                for k in stale_keys:
                    del REQUEST_HISTORY[k]
            history = [t for t in REQUEST_HISTORY.get(key, []) if now - t < 60]
            if len(history) >= max_per_minute:
                return jsonify({
                    'error': {
                        'code': 'RATE_LIMIT_EXCEEDED',
                        'message': 'Too many requests. Please slow down and try again shortly.'
                    }
                }), 429
            history.append(now)
            REQUEST_HISTORY[key] = history
            return f(*args, **kwargs)
        return wrapped
    return decorator

def _get_csrf_token() -> str:
    token = session.get('_csrf_token')
    if not token:
        token = secrets.token_urlsafe(32)
        session['_csrf_token'] = token
    return token

def login_required(f):
    @wraps(f)
    def wrapped(*args, **kwargs):
        if not session.get('user_id'):
            return jsonify({'success': False, 'error': {'code': 'UNAUTHORIZED', 'message': 'Please sign in to continue.'}}), 401
        return f(*args, **kwargs)
    return wrapped

def csrf_required(f):
    @wraps(f)
    def wrapped(*args, **kwargs):
        expected = session.get('_csrf_token')
        provided = request.headers.get('X-CSRF-Token') or (request.json.get('csrf_token') if request.is_json and request.json else None)
        if not expected or not provided or not hmac.compare_digest(str(expected), str(provided)):
            return jsonify({'success': False, 'error': {'code': 'INVALID_CSRF', 'message': 'Invalid or missing CSRF token. Please refresh and try again.'}}), 403
        return f(*args, **kwargs)
    return wrapped

# Service Initialization
intelligence_service = JobIntelligenceService()
resume_service = ResumeIntelligenceService()
matching_service = JobMatchingService()
feedback_store = matching_service.passport_service.feedback_store
adaptive_learning_service = AdaptiveLearningService()
universal_router = UniversalInputRouter()
auth_service = AuthService()
ats_service = ATSCheckerService()
resume_builder_service = ResumeBuilderService()
roadmap_service = RoadmapService()
agent_service = AIAgentService(
    intelligence_service=intelligence_service,
    roadmap_service=roadmap_service,
    auth_service=auth_service,
    feedback_store=feedback_store
)

# Security Headers & CORS Middleware
@app.after_request
def apply_security_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    response.headers['Permissions-Policy'] = 'geolocation=(), microphone=(), camera=()'
    if request.is_secure or os.environ.get('FORCE_HTTPS', 'False').lower() == 'true':
        response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    response.headers['Content-Security-Policy'] = (
        "default-src 'self'; "
        "script-src 'self' https://cdnjs.cloudflare.com; "
        "style-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com; "
        "font-src 'self' https://cdnjs.cloudflare.com; "
        "img-src 'self' data: https:; "
        "connect-src 'self'; "
        "frame-ancestors 'none'; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "form-action 'self';"
    )
    # CORS Headers
    allowed_origins = os.environ.get('ALLOWED_ORIGINS', 'http://127.0.0.1:5000,http://localhost:5000').split(',')
    origin = request.headers.get('Origin')
    if origin in allowed_origins:
        response.headers['Access-Control-Allow-Origin'] = origin
        response.headers['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
        response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization'

    if request.path.startswith(('/ingest_universal_job', '/upload_resume', '/evaluate_should_i_apply')):
        response.headers['X-Robots-Tag'] = 'noindex, nofollow, noarchive'

    return response

# Error Handlers
@app.errorhandler(404)
def not_found_error(error):
    if request.path.startswith(('/ingest_', '/upload_', '/evaluate_', '/parse_', '/predict_', '/detect_')):
        return jsonify({'error': {'code': 'NOT_FOUND', 'message': 'Endpoint not found.'}}), 404
    return render_template('index.html', error_title="Page Not Found", error_msg="The page you requested does not exist."), 404

@app.errorhandler(500)
def internal_error(error):
    app.logger.error(f"Internal Server Error: {str(error)}", exc_info=True)
    return jsonify({'error': {'code': 'INTERNAL_ERROR', 'message': 'An unexpected server error occurred. Please try again.'}}), 500

@app.errorhandler(413)
def request_entity_too_large(error):
    return jsonify({'error': {'code': 'FILE_TOO_LARGE', 'message': 'Uploaded file exceeds the maximum 10 MB limit.'}}), 413

@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'ok'}), 200

# Public SEO Routes
@app.route('/')
def home():
    """Render main web dashboard."""
    return render_template('index.html',
                           csrf_token=_get_csrf_token(),
                           is_authenticated=bool(session.get('user_id')),
                           company_sizes=list(COMPANY_SIZES.keys()),
                           experiences=list(EXPERIENCE_LEVELS.keys()),
                           degrees=list(DEGREES.keys()),
                           job_types=list(JOB_TYPES.keys()),
                           industries=list(INDUSTRIES.keys()),
                           email_domains=list(EMAIL_DOMAINS.keys()))


# Authentication & Persistent User Profile APIs
@app.route('/api/auth/register', methods=['POST'])
@rate_limit(max_per_minute=15)
def auth_register():
    data = request.json or {}
    res = auth_service.register_user(
        name=data.get('name', ''),
        email=data.get('email', ''),
        password=data.get('password', '')
    )
    if not res.get('success'):
        status_code = 409 if res.get('code') == 'EMAIL_EXISTS' else 400
        return jsonify({'success': False, 'error': {'code': res.get('code'), 'message': res.get('error')}}), status_code

    user = res['user']
    session['user_id'] = user['id']
    csrf_tok = _get_csrf_token()
    return jsonify({'success': True, 'user': user, 'active_resume': None, 'csrf_token': csrf_tok}), 201


@app.route('/api/auth/login', methods=['POST'])
@rate_limit(max_per_minute=20)
def auth_login():
    data = request.json or {}
    res = auth_service.authenticate_user(
        email=data.get('email', ''),
        password=data.get('password', '')
    )
    if not res.get('success'):
        return jsonify({'success': False, 'error': {'code': res.get('code'), 'message': res.get('error')}}), 401

    user = res['user']
    session['user_id'] = user['id']
    csrf_tok = _get_csrf_token()
    active_resume = auth_service.get_active_resume(user['id'])
    return jsonify({'success': True, 'user': user, 'active_resume': active_resume, 'csrf_token': csrf_tok})


@app.route('/api/auth/logout', methods=['POST'])
@login_required
@csrf_required
def auth_logout():
    session.pop('user_id', None)
    return jsonify({'success': True})


@app.route('/api/auth/me', methods=['GET'])
def auth_me():
    user_id = session.get('user_id')
    csrf_tok = _get_csrf_token()
    if not user_id:
        return jsonify({'authenticated': False, 'user': None, 'active_resume': None, 'csrf_token': csrf_tok})
    user = auth_service.get_user_by_id(user_id)
    if not user:
        session.pop('user_id', None)
        return jsonify({'authenticated': False, 'user': None, 'active_resume': None, 'csrf_token': csrf_tok})
    active_resume = auth_service.get_active_resume(user_id)
    return jsonify({'authenticated': True, 'user': user, 'active_resume': active_resume, 'csrf_token': csrf_tok})


@app.route('/api/profile/resume', methods=['POST'])
@login_required
@csrf_required
@rate_limit(max_per_minute=20)
def save_profile_resume():
    """Parses and persists the logged-in user's resume so they never have to re-upload."""
    user_id = session['user_id']
    title = 'Primary Resume'
    if 'file' in request.files:
        file = request.files['file']
        if not file or file.filename == '':
            return jsonify({'success': False, 'error': {'code': 'INVALID_FILE', 'message': 'No file selected.'}}), 400
        if not file.filename.lower().endswith('.pdf'):
            return jsonify({
                'success': False,
                'error': {'code': 'PDF_REQUIRED', 'message': 'Profile resume upload only accepts PDF files (.pdf).'}
            }), 400
        title = secure_filename(file.filename) or 'Uploaded Resume'
        report = resume_service.process_resume_file(file)
    elif request.json and 'text' in request.json:
        text = str(request.json['text'])
        title = str(request.json.get('title') or 'Primary Resume')
        report = resume_service.parse_resume_text_direct(text)
    else:
        return jsonify({'success': False, 'error': {'code': 'MISSING_INPUT', 'message': 'Please provide resume text or a file.'}}), 400

    if not getattr(report, 'success', False):
        return jsonify({'success': False, 'error': {'code': 'RESUME_PARSE_FAILED', 'message': getattr(report, 'error', 'Failed to parse resume.')}}), 400

    profile_dict = report.candidate_profile.to_dict() if hasattr(report.candidate_profile, 'to_dict') else report.candidate_profile
    raw_text = getattr(report, 'raw_text', None) or (request.json.get('text') if request.is_json and request.json else '') or ''
    saved = auth_service.save_user_resume(
        user_id=user_id,
        raw_text=raw_text,
        parsed_profile=profile_dict,
        extraction_status=report.extraction_status,
        title=title
    )
    return jsonify({'success': True, 'resume': saved})


@app.route('/api/profile/history', methods=['GET'])
@login_required
def get_profile_history():
    user_id = session['user_id']
    history = feedback_store.get_user_passports(user_id=user_id, limit=25)
    return jsonify({'success': True, 'history': history})


# Phase C: ATS Checker, ATS Resume Maker & Career Roadmaps
@app.route('/api/ats/score', methods=['POST'])
@rate_limit(max_per_minute=30)
def api_ats_score():
    """PDF-only ATS Score Checker."""
    if 'file' not in request.files:
        return jsonify({
            'success': False,
            'error': {'code': 'PDF_REQUIRED', 'message': 'ATS Score Checker only accepts PDF resumes (.pdf). Please upload a PDF file.'}
        }), 400
    file = request.files['file']
    job_desc = str(request.form.get('job_description') or '').strip()
    result = ats_service.score_resume_pdf(file, job_description=job_desc)
    if not result.get('success'):
        return jsonify({'success': False, 'error': {'code': 'ATS_INVALID_INPUT', 'message': result.get('error', 'Invalid PDF resume.')}}), 400
    return jsonify(result)


@app.route('/api/resume/build', methods=['POST'])
@rate_limit(max_per_minute=30)
def api_resume_build():
    data = request.json or {}
    target_jd = str(data.get('target_jd') or '')
    result = resume_builder_service.build_and_score(data, target_jd=target_jd)
    return jsonify(result)


@app.route('/api/resume/export', methods=['POST'])
@rate_limit(max_per_minute=20)
def api_resume_export():
    data = request.json or {}
    fmt = str(data.get('format') or 'pdf').lower()
    if fmt == 'docx':
        content = resume_builder_service.export_docx_bytes(data)
        return Response(
            content,
            mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            headers={'Content-Disposition': 'attachment; filename="worthy_ats_resume.docx"'}
        )
    elif fmt == 'txt':
        text_out = resume_builder_service.build_resume_text(data)
        return Response(
            text_out,
            mimetype='text/plain; charset=utf-8',
            headers={'Content-Disposition': 'attachment; filename="worthy_ats_resume.txt"'}
        )
    else:
        content = resume_builder_service.export_pdf_bytes(data)
        return Response(
            content,
            mimetype='application/pdf',
            headers={'Content-Disposition': 'attachment; filename="worthy_ats_resume.pdf"'}
        )


@app.route('/api/roadmaps', methods=['GET'])
def api_list_roadmaps():
    return jsonify({'success': True, 'roadmaps': roadmap_service.list_roadmaps()})


@app.route('/api/roadmaps/<slug>', methods=['GET', 'POST'])
def api_get_roadmap(slug):
    user_skills = []
    level = request.args.get('level', 'beginner')
    user_id = session.get('user_id')
    if request.method == 'POST' and request.is_json and request.json:
        user_skills = request.json.get('skills') or []
        level = request.json.get('level') or level
    if not user_skills and user_id:
        active = auth_service.get_active_resume(user_id)
        if active and active.get('candidate_profile'):
            user_skills = active['candidate_profile'].get('skills', [])

    res = roadmap_service.get_roadmap(slug, user_skills=user_skills, user_id=user_id, level=level)
    if not res.get('success'):
        return jsonify({'success': False, 'error': {'code': 'NOT_FOUND', 'message': res.get('error')}}), 404
    return jsonify(res)


# New Useful Quick Tools APIs
@app.route('/api/tools/offer-audit', methods=['POST'])
@rate_limit(max_per_minute=30)
def api_tool_offer_audit():
    data = request.json or {}
    text = str(data.get('text') or '').strip()
    if len(text) < 25:
        return jsonify({'success': False, 'error': {'code': 'INVALID_INPUT', 'message': 'Please paste at least 25 characters of the offer letter or message.'}}), 400

    intel = intelligence_service.analyze_job_text(text)
    report = intel['report']
    lower = text.lower()

    expected_clauses = {
        'Compensation / CTC': any(k in lower for k in ['ctc', 'salary', 'lpa', 'stipend', 'compensation', 'per month']),
        'Joining Date / Timeline': any(k in lower for k in ['joining', 'start date', 'commence', 'onboard']),
        'Role & Reporting': any(k in lower for k in ['role', 'designation', 'position', 'reporting']),
        'Work Location / Mode': any(k in lower for k in ['location', 'remote', 'hybrid', 'onsite', 'office']),
        'Notice / Probation Terms': any(k in lower for k in ['probation', 'notice period', 'termination']),
    }
    missing_clauses = [k for k, present in expected_clauses.items() if not present]

    return jsonify({
        'success': True,
        'safety_score': report.safety_analysis.get('job_safety_score', 0),
        'risk_level': report.safety_analysis.get('risk_level', 'MEDIUM RISK'),
        'trust_status': report.trust_analysis.get('verification_status', 'UNVERIFIED'),
        'red_flags': report.safety_analysis.get('red_flags', []),
        'missing_clauses': missing_clauses,
        'recommendation': report.safety_analysis.get('recommendation', '')
    })


@app.route('/api/tools/ctc-breakdown', methods=['POST'])
@rate_limit(max_per_minute=40)
def api_tool_ctc_breakdown():
    data = request.json or {}
    try:
        ctc_lpa = float(data.get('ctc_lpa', 0))
        variable_pct = float(data.get('variable_pct', 10))
    except (TypeError, ValueError):
        return jsonify({'success': False, 'error': {'code': 'INVALID_INPUT', 'message': 'CTC and variable percentage must be numbers.'}}), 400

    if ctc_lpa <= 0 or ctc_lpa > 500:
        return jsonify({'success': False, 'error': {'code': 'INVALID_INPUT', 'message': 'Enter a valid Annual CTC in LPA (between 0.5 and 500).'}}), 400
    variable_pct = max(0.0, min(50.0, variable_pct))

    annual_ctc = ctc_lpa * 100000.0
    fixed_annual = annual_ctc * (1.0 - variable_pct / 100.0)
    employer_pf = min(21600.0, fixed_annual * 0.048)
    employee_pf = employer_pf
    taxable = max(0.0, fixed_annual - 75000.0)  # Standard deduction

    # Approximate New Tax Regime slabs (FY25-26)
    tax = 0.0
    if taxable > 1200000:
        slabs = [(400000, 0.0), (400000, 0.05), (400000, 0.10), (400000, 0.15), (400000, 0.20), (400000, 0.25)]
        rem = taxable
        for width, rate in slabs:
            chunk = min(rem, width)
            tax += chunk * rate
            rem -= chunk
            if rem <= 0:
                break
        if rem > 0:
            tax += rem * 0.30
        tax *= 1.04  # 4% cess

    annual_in_hand = max(0.0, fixed_annual - employer_pf - employee_pf - tax)
    monthly_in_hand = round(annual_in_hand / 12.0)
    monthly_gross = round(fixed_annual / 12.0)

    return jsonify({
        'success': True,
        'ctc_lpa': round(ctc_lpa, 2),
        'fixed_lpa': round(fixed_annual / 100000.0, 2),
        'monthly_gross': monthly_gross,
        'monthly_in_hand': monthly_in_hand,
        'estimated_annual_tax': round(tax),
        'annual_pf_total': round(employer_pf + employee_pf)
    })


@app.route('/api/tools/interview-prep', methods=['POST'])
@rate_limit(max_per_minute=30)
def api_tool_interview_prep():
    data = request.json or {}
    slug = str(data.get('role_slug') or 'backend-python').strip()
    level = str(data.get('level') or 'intermediate').strip().lower()
    skills = data.get('skills') or []
    if isinstance(skills, str):
        skills = [s.strip() for s in skills.split(',') if s.strip()]
    if not skills and session.get('user_id'):
        active = auth_service.get_active_resume(session['user_id'])
        if active and active.get('candidate_profile'):
            skills = active['candidate_profile'].get('skills', [])

    rm_res = roadmap_service.get_roadmap(slug, user_skills=skills, level=level)
    if not rm_res.get('success'):
        return jsonify({'success': False, 'error': {'code': 'NOT_FOUND', 'message': rm_res.get('error')}}), 404

    rm = rm_res['roadmap']
    missing = rm.get('missing_skills', [])[:5]
    questions = [
        f"Explain a production issue you debugged involving {rm['completed_skills'][0] if rm.get('completed_skills') else rm['title']}.",
        f"How would you design a scalable service using {missing[0] if missing else 'core architecture patterns'}?",
        "How do you handle authentication, rate limiting, and database indexing under high load?"
    ]
    if level == 'beginner':
        questions = [
            f"Walk through a project you built with {rm['completed_skills'][0] if rm.get('completed_skills') else 'your primary language'}.",
            f"What are the core concepts you need to learn next for {missing[0] if missing else rm['title']}?",
            "Explain REST API status codes (200, 201, 400, 401, 404, 500) and basic SQL joins."
        ]

    return jsonify({
        'success': True,
        'role_title': rm['title'],
        'level': rm['level'],
        'readiness_pct': rm['readiness_pct'],
        'focus_missing_skills': missing,
        'questions': questions
    })


# Phase D: Worthy AI Career Agent
@app.route('/api/agent/status', methods=['GET'])
def api_agent_status():
    return jsonify({'success': True, **agent_service.get_status()})


@app.route('/api/agent/chat', methods=['POST'])
@csrf_required
@rate_limit(max_per_minute=25)
def api_agent_chat():
    data = request.json or {}
    message = str(data.get('message') or '').strip()
    history = data.get('history') if isinstance(data.get('history'), list) else []
    roadmap_slug = str(data.get('roadmap_slug') or 'backend-python').strip()
    roadmap_level = str(data.get('roadmap_level') or 'beginner').strip()

    res = agent_service.chat(
        message=message,
        history=history,
        user_id=session.get('user_id'),
        roadmap_slug=roadmap_slug,
        roadmap_level=roadmap_level,
    )
    if not res.get('success'):
        code = res.get('code', 'AGENT_ERROR')
        status_code = 400 if code == 'AGENT_INVALID_INPUT' else 503
        return jsonify({'success': False, 'error': {'code': code, 'message': res.get('error', 'Assistant unavailable.')}}), status_code
    return jsonify(res)


@app.route('/api/roadmaps/<slug>/progress', methods=['POST'])
@login_required
@csrf_required
@rate_limit(max_per_minute=60)
def api_save_roadmap_progress(slug):
    data = request.json or {}
    node_id = str(data.get('node_id') or '').strip()
    status = str(data.get('status') or '').strip()
    if not node_id or not status:
        return jsonify({'success': False, 'error': {'code': 'INVALID_INPUT', 'message': 'node_id and status are required.'}}), 400
    res = roadmap_service.save_node_progress(
        user_id=session['user_id'],
        slug=slug,
        node_id=node_id,
        status=status
    )
    if not res.get('success'):
        return jsonify({'success': False, 'error': {'code': 'INVALID_PROGRESS', 'message': res.get('error')}}), 400
    return jsonify(res)

@app.route('/robots.txt')
def robots_txt():
    return send_from_directory(app.static_folder, 'robots.txt')

@app.route('/sitemap.xml')
def sitemap_xml():
    return send_from_directory(app.static_folder, 'sitemap.xml', mimetype='application/xml')

# Core API Routes with Rate Limiting & Input Sanitization
@app.route('/ingest_universal_job', methods=['POST'])
@rate_limit(max_per_minute=20)
def ingest_universal_job():
    """Ingests Job Text, URL, PDF, DOCX, TXT, or Image/Poster safely."""
    temp_dir = None
    try:
        input_type = 'TEXT'
        input_data = ''
        filename = None

        if 'file' in request.files:
            file = request.files['file']
            if not file or file.filename == '':
                return jsonify({'error': {'code': 'INVALID_FILE', 'message': 'No file selected.'}}), 400

            original_filename = file.filename
            ext = original_filename.rsplit('.', 1)[1].lower() if '.' in original_filename else ''
            if ext not in ALLOWED_EXTENSIONS:
                return jsonify({'error': {'code': 'INVALID_EXTENSION', 'message': f'Unsupported file format .{ext}'}}), 400

            safe_name = secure_filename(original_filename)
            if not safe_name or '.' not in safe_name:
                safe_name = f"upload.{ext}"
            filename = safe_name

            temp_dir = tempfile.mkdtemp()
            temp_path = os.path.join(temp_dir, f"{uuid.uuid4().hex}_{safe_name}")
            file.save(temp_path)

            input_type = universal_router.detect_input_type(None, filename=filename)
            input_data = temp_path

        elif request.json and 'url' in request.json and str(request.json['url']).strip():
            input_type = 'URL'
            input_data = str(request.json['url']).strip()

        elif request.json and 'text' in request.json:
            input_type = 'TEXT'
            input_data = str(request.json['text'])

        elif request.form and 'text' in request.form:
            input_type = 'TEXT'
            input_data = str(request.form['text'])

        else:
            return jsonify({'error': {'code': 'MISSING_INPUT', 'message': 'Please provide text, URL, or upload a job document/image.'}}), 400

        result = universal_router.process_universal_input(
            input_type=input_type,
            input_data=input_data,
            filename=filename
        )

        if not result.get('success'):
            return jsonify({'error': {'code': 'EXTRACTION_FAILED', 'message': result.get('error', 'Job extraction failed.')}}), 400

        return jsonify(result)
    except Exception as e:
        app.logger.error(f"Error in /ingest_universal_job: {str(e)}", exc_info=True)
        return jsonify({'error': {'code': 'PROCESSING_ERROR', 'message': 'Failed to process job input.'}}), 500
    finally:
        if temp_dir and os.path.exists(temp_dir):
            shutil.rmtree(temp_dir, ignore_errors=True)

@app.route('/evaluate_should_i_apply', methods=['POST'])
@rate_limit(max_per_minute=30)
def evaluate_should_i_apply():
    """API Endpoint for Decision, Matrix, Evidence Explanations, Actions & Job Passport."""
    try:
        data = request.json or {}
        candidate_data = data.get('candidate_profile', {})
        job_data = data.get('job_data', {})
        job_fields_status = data.get('job_fields_status', None)
        resume_extraction_status = data.get('resume_extraction_status', None)

        if not candidate_data or not job_data:
            return jsonify({'error': {'code': 'INVALID_INPUT', 'message': 'Please provide candidate_profile and job_data.'}}), 400

        has_resume_content = bool(
            (isinstance(candidate_data.get('raw_text'), str) and len(candidate_data['raw_text'].strip()) >= 30) or
            (isinstance(candidate_data.get('skills'), list) and len(candidate_data['skills']) > 0) or
            (isinstance(candidate_data.get('job_titles'), list) and len(candidate_data['job_titles']) > 0) or
            float(candidate_data.get('years_of_experience') or 0) > 0
        )
        if not has_resume_content:
            return jsonify({'error': {'code': 'RESUME_REQUIRED', 'message': 'Please paste your resume or profile before verifying a job.'}}), 400

        job_report = intelligence_service.analyze_job(job_data, fields_status=job_fields_status)
        match_result = matching_service.match_candidate_to_job(
            candidate_data=candidate_data,
            job_report=job_report,
            job_fields_status=job_fields_status,
            resume_extraction_status=resume_extraction_status,
            user_id=session.get('user_id')
        )

        return jsonify({
            'success': True,
            'job_passport': match_result['job_passport'],
            'decision_report': match_result.get('application_decision') or match_result.get('decision_report', {}),
            'risk_fit_matrix': match_result['risk_fit_matrix'],
            'evidence_explanations': match_result['evidence_explanations'],
            'actionable_decisions': match_result['actionable_decisions']
        })
    except Exception as e:
        app.logger.error(f"Error in /evaluate_should_i_apply: {str(e)}", exc_info=True)
        return jsonify({'error': {'code': 'EVALUATION_ERROR', 'message': 'Failed to evaluate decision.'}}), 500

@app.route('/upload_resume', methods=['POST'])
@rate_limit(max_per_minute=15)
def upload_resume():
    """Resume PDF/DOCX/TXT Ingestion & OCR Fallback."""
    try:
        if 'file' in request.files:
            file = request.files['file']
            if not file or file.filename == '':
                return jsonify({'success': False, 'error': {'code': 'INVALID_FILE', 'message': 'No file selected.'}}), 400

            report = resume_service.process_resume_file(file)

        elif request.json and 'text' in request.json:
            text = str(request.json['text'])
            report = resume_service.parse_resume_text_direct(text)
        else:
            return jsonify({'success': False, 'error': {'code': 'MISSING_INPUT', 'message': 'Please provide a resume file or text.'}}), 400

        if not getattr(report, 'success', False):
            return jsonify({
                'success': False,
                'error': {
                    'code': 'RESUME_PARSE_FAILED',
                    'message': getattr(report, 'error', None) or 'Failed to parse resume.'
                }
            }), 400

        profile_dict = report.candidate_profile.to_dict() if hasattr(report.candidate_profile, 'to_dict') else report.candidate_profile
        return jsonify({
            'success': True,
            'candidate_profile': profile_dict,
            'extraction_status': report.extraction_status,
            'summary': getattr(report, 'summary_stats', {})
        })
    except Exception as e:
        app.logger.error(f"Error in /upload_resume: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': {'code': 'RESUME_PARSING_ERROR', 'message': 'Failed to parse resume.'}}), 500


@app.route('/predict_salary', methods=['POST'])
@rate_limit(max_per_minute=30)
def predict_salary():
    """Standalone ML Salary Prediction endpoint."""
    try:
        data = request.json or {}
        exp_level = data.get('experience')
        if not exp_level:
            raw_years = data.get('years_of_experience')
            if raw_years is None or str(raw_years).strip() == '':
                return jsonify({'success': False, 'error': {'code': 'INVALID_INPUT', 'message': 'Please provide years_of_experience or experience.'}}), 400
            try:
                years = float(raw_years)
            except (TypeError, ValueError):
                return jsonify({'success': False, 'error': {'code': 'INVALID_INPUT', 'message': 'years_of_experience must be numeric.'}}), 400

            if years < 0:
                return jsonify({'success': False, 'error': {'code': 'INVALID_INPUT', 'message': 'years_of_experience cannot be negative.'}}), 400
            elif years < 1:
                exp_level = 'Entry Level'
            elif years < 3:
                exp_level = 'Entry Level'
            elif years < 6:
                exp_level = 'Mid Level'
            elif years < 10:
                exp_level = 'Senior'
            else:
                exp_level = 'Executive'

        job_payload = {
            'job_title': data.get('job_title', 'Software Engineer'),
            'industry': data.get('industry', 'Information Technology'),
            'company_size': data.get('company_size', 'Medium'),
            'degree': data.get('degree', "Bachelor's"),
            'job_type': data.get('job_type', 'Full-Time'),
            'remote': data.get('remote', 0),
            'experience': exp_level,
            'salary': data.get('advertised_salary'),
            'salary_disclosed': data.get('advertised_salary') is not None,
        }
        job = NormalizedJob.from_dict(job_payload)
        salary_res = intelligence_service.salary_service.predict_salary(job)
        if not salary_res.get('success', True):
            return jsonify({'success': False, 'error': {'code': 'SALARY_ERROR', 'message': salary_res.get('error', 'Salary prediction failed.')}}), 500

        return jsonify({
            'success': True,
            'experience_level': job.experience,
            'salary_analysis': salary_res
        })
    except Exception as e:
        app.logger.error(f"Error in /predict_salary: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': {'code': 'SALARY_ERROR', 'message': 'Failed to predict salary.'}}), 500


@app.route('/detect_fake', methods=['POST'])
@rate_limit(max_per_minute=30)
def detect_fake():
    """Standalone Fake Job & Employer Trust Audit endpoint."""
    try:
        data = request.json or {}
        raw_text = str(data.get('text', '')).strip()
        if raw_text:
            res = intelligence_service.analyze_job_text(raw_text)
            report = res['report']
        else:
            title = str(data.get('job_title', '')).strip()
            company = str(data.get('company_name', '')).strip()
            if not title and not company:
                return jsonify({'success': False, 'error': {'code': 'INVALID_INPUT', 'message': 'Please provide job_title, company_name, or text.'}}), 400
            job_payload = {
                'job_title': title or 'Software Engineer',
                'company_name': company or 'Unknown Company',
                'email_domain': data.get('email_domain', ''),
                'has_website': data.get('has_website', 0),
                'has_logo': data.get('has_logo', 0),
                'application_fee': data.get('application_fee', 0),
                'urgent_hiring': data.get('urgent_hiring', 0),
                'remote': data.get('remote', 0),
                'description': data.get('description', ''),
            }
            report = intelligence_service.analyze_job(job_payload)

        return jsonify({
            'success': True,
            'job_info': report.job_info,
            'safety_analysis': report.safety_analysis,
            'trust_analysis': report.trust_analysis
        })
    except Exception as e:
        app.logger.error(f"Error in /detect_fake: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': {'code': 'SAFETY_ERROR', 'message': 'Failed to audit job safety.'}}), 500


@app.route('/record_outcome', methods=['POST'])
@rate_limit(max_per_minute=30)
def record_outcome():
    try:
        data = request.json or {}
        passport_id = str(data.get('passport_id') or '').strip()
        status = str(data.get('application_status') or '').strip()
        if not passport_id or not status:
            return jsonify({'error': {'code': 'INVALID_INPUT', 'message': 'passport_id and application_status required.'}}), 400
        existing = feedback_store.get_record(passport_id)
        if existing and existing.get('user_id') is not None and existing.get('user_id') != session.get('user_id'):
            return jsonify({'error': {'code': 'FORBIDDEN', 'message': 'You do not have permission to modify this passport.'}}), 403
        res = feedback_store.record_outcome(
            passport_id,
            application_status=status,
            recruitment_status=data.get('recruitment_status'),
            safety_reported=data.get('safety_reported'),
            user_notes=str(data.get('notes') or '')
        )
        updated_record = feedback_store.get_record(passport_id) or existing
        if updated_record:
            learn_res = adaptive_learning_service.learn_from_passport(
                updated_record,
                actual_salary_lpa=data.get('actual_salary_lpa'),
            )
            res['learning_updated'] = learn_res.get('updated', False)
        return jsonify(res)
    except Exception as e:
        app.logger.error(f"Error in /record_outcome: {str(e)}", exc_info=True)
        return jsonify({'error': {'code': 'OUTCOME_ERROR', 'message': 'Failed to record outcome.'}}), 500


@app.route('/record_feedback', methods=['POST'])
@rate_limit(max_per_minute=30)
def record_feedback():
    try:
        data = request.json or {}
        passport_id = str(data.get('passport_id') or '').strip()
        rating = data.get('helpfulness_rating')
        useful = data.get('useful')
        if not passport_id or (rating is None and useful is None):
            return jsonify({'error': {'code': 'INVALID_INPUT', 'message': 'passport_id and helpfulness_rating or useful required.'}}), 400
        existing = feedback_store.get_record(passport_id)
        if existing and existing.get('user_id') is not None and existing.get('user_id') != session.get('user_id'):
            return jsonify({'error': {'code': 'FORBIDDEN', 'message': 'You do not have permission to modify this passport.'}}), 403
        try:
            is_useful = bool(useful) if useful is not None else (int(rating) >= 3)
        except (TypeError, ValueError):
            return jsonify({'error': {'code': 'INVALID_INPUT', 'message': 'helpfulness_rating must be an integer.'}}), 400
        res = feedback_store.record_analysis_feedback(
            passport_id,
            useful=is_useful,
            inaccurate_areas=data.get('inaccurate_areas') if isinstance(data.get('inaccurate_areas'), list) else None,
            comments=str(data.get('feedback_text') or '')
        )
        updated_record = feedback_store.get_record(passport_id) or existing
        is_scam_override = data.get('is_scam_label')
        if updated_record:
            learn_res = adaptive_learning_service.learn_from_passport(
                updated_record,
                is_scam_label=is_scam_override if isinstance(is_scam_override, bool) else None,
                actual_salary_lpa=data.get('actual_salary_lpa'),
                feedback_accurate=is_useful,
            )
            res['learning_updated'] = learn_res.get('updated', False)
        return jsonify(res)
    except Exception as e:
        app.logger.error(f"Error in /record_feedback: {str(e)}", exc_info=True)
        return jsonify({'error': {'code': 'FEEDBACK_ERROR', 'message': 'Failed to record feedback.'}}), 500


@app.route('/api/learning/stats', methods=['GET'])
def api_learning_stats():
    """Returns adaptive user-behavior learning metrics and DB backend status."""
    stats = adaptive_learning_service.get_learning_stats()
    stats['storage'] = get_db_backend_info()
    return jsonify({'success': True, 'learning': stats})

if __name__ == '__main__':
    debug_flag = os.environ.get('FLASK_ENV') == 'development' or os.environ.get('DEBUG') == 'True'
    host_addr = os.environ.get('HOST', '127.0.0.1')
    port_num = int(os.environ.get('PORT', 5000))

    print("==================================================")
    print("  JobGuard Production-Hardened Decision Platform  ")
    print(f"  Running on: http://{host_addr}:{port_num}        ")
    print(f"  Debug Mode: {debug_flag}                         ")
    print("==================================================")
    app.run(debug=debug_flag, host=host_addr, port=port_num)
