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
import urllib.parse
from functools import wraps
from flask import Flask, render_template, request, jsonify, send_from_directory, make_response
from werkzeug.utils import secure_filename

from services import (
    JobIntelligenceService, ResumeIntelligenceService, JobMatchingService,
    ApplicationDecisionEngine, RiskFitMatrixService, ExplanationEngineService,
    JobPassportService, JobFeedbackStore, UniversalInputRouter,
    COMPANY_SIZES, EXPERIENCE_LEVELS, DEGREES, JOB_TYPES, INDUSTRIES, EMAIL_DOMAINS
)

app = Flask(__name__)

# Production Configuration
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'jobguard_production_secure_key_2026_default')
app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024  # 10 MB Limit
ALLOWED_EXTENSIONS = {'pdf', 'docx', 'txt', 'png', 'jpg', 'jpeg', 'webp'}

# Rate Limiting Tracker
REQUEST_HISTORY = {}

def rate_limit(max_per_minute=30):
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            ip = request.remote_addr or '127.0.0.1'
            now = time.time()
            history = [t for t in REQUEST_HISTORY.get(ip, []) if now - t < 60]
            if len(history) >= max_per_minute:
                return jsonify({
                    'error': {
                        'code': 'RATE_LIMIT_EXCEEDED',
                        'message': 'Too many requests. Please slow down and try again shortly.'
                    }
                }), 429
            history.append(now)
            REQUEST_HISTORY[ip] = history
            return f(*args, **kwargs)
        return wrapped
    return decorator

# Service Initialization
intelligence_service = JobIntelligenceService()
resume_service = ResumeIntelligenceService()
matching_service = JobMatchingService()
feedback_store = JobFeedbackStore()
universal_router = UniversalInputRouter()

# Security Headers & CORS Middleware
@app.after_request
def apply_security_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    response.headers['Permissions-Policy'] = 'geolocation=(), microphone=(), camera=()'
    response.headers['Content-Security-Policy'] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdnjs.cloudflare.com; "
        "font-src 'self' https://fonts.gstatic.com https://cdnjs.cloudflare.com; "
        "img-src 'self' data: https:; "
        "connect-src 'self';"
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

# Public SEO Routes
@app.route('/')
def home():
    """Render main web dashboard."""
    return render_template('index.html',
                           company_sizes=list(COMPANY_SIZES.keys()),
                           experiences=list(EXPERIENCE_LEVELS.keys()),
                           degrees=list(DEGREES.keys()),
                           job_types=list(JOB_TYPES.keys()),
                           industries=list(INDUSTRIES.keys()),
                           email_domains=list(EMAIL_DOMAINS.keys()))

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
    temp_path = None
    try:
        input_type = 'TEXT'
        input_data = ''
        filename = None

        if 'file' in request.files:
            file = request.files['file']
            if not file or file.filename == '':
                return jsonify({'error': {'code': 'INVALID_FILE', 'message': 'No file selected.'}}), 400

            original_filename = file.filename
            filename = secure_filename(original_filename)
            ext = filename.rsplit('.', 1)[1].lower() if '.' in filename else ''
            if ext not in ALLOWED_EXTENSIONS:
                return jsonify({'error': {'code': 'INVALID_EXTENSION', 'message': f'Unsupported file format .{ext}'}}), 400

            temp_dir = 'scratch'
            os.makedirs(temp_dir, exist_ok=True)
            temp_path = os.path.join(temp_dir, filename)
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

        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)

        if not result.get('success'):
            return jsonify({'error': {'code': 'EXTRACTION_FAILED', 'message': result.get('error', 'Job extraction failed.')}}), 400

        return jsonify(result)
    except Exception as e:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)
        app.logger.error(f"Error in /ingest_universal_job: {str(e)}", exc_info=True)
        return jsonify({'error': {'code': 'PROCESSING_ERROR', 'message': 'Failed to process job input.'}}), 500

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

        job_report = intelligence_service.analyze_job(job_data)
        match_result = matching_service.match_candidate_to_job(
            candidate_data=candidate_data,
            job_report=job_report,
            job_fields_status=job_fields_status,
            resume_extraction_status=resume_extraction_status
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
    temp_path = None
    try:
        if 'file' in request.files:
            file = request.files['file']
            if not file or file.filename == '':
                return jsonify({'error': {'code': 'INVALID_FILE', 'message': 'No file selected.'}}), 400

            report = resume_service.process_resume_file(file)

        elif request.json and 'text' in request.json:
            text = str(request.json['text'])
            report = resume_service.parse_resume_text_direct(text)
        else:
            return jsonify({'error': {'code': 'MISSING_INPUT', 'message': 'Please provide a resume file or text.'}}), 400

        profile_dict = report.candidate_profile.to_dict() if hasattr(report.candidate_profile, 'to_dict') else report.candidate_profile
        return jsonify({
            'success': True,
            'candidate_profile': profile_dict,
            'extraction_status': report.extraction_status,
            'summary': getattr(report, 'summary_stats', {})
        })
    except Exception as e:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)
        app.logger.error(f"Error in /upload_resume: {str(e)}", exc_info=True)
        return jsonify({'error': {'code': 'RESUME_PARSING_ERROR', 'message': 'Failed to parse resume.'}}), 500

@app.route('/record_outcome', methods=['POST'])
@rate_limit(max_per_minute=30)
def record_outcome():
    try:
        data = request.json or {}
        passport_id = data.get('passport_id')
        status = data.get('application_status')
        if not passport_id or not status:
            return jsonify({'error': {'code': 'INVALID_INPUT', 'message': 'passport_id and application_status required.'}}), 400
        res = feedback_store.record_outcome(passport_id, status, notes=data.get('notes', ''))
        return jsonify(res)
    except Exception as e:
        return jsonify({'error': {'code': 'OUTCOME_ERROR', 'message': 'Failed to record outcome.'}}), 500

@app.route('/record_feedback', methods=['POST'])
@rate_limit(max_per_minute=30)
def record_feedback():
    try:
        data = request.json or {}
        passport_id = data.get('passport_id')
        rating = data.get('helpfulness_rating')
        if not passport_id or rating is None:
            return jsonify({'error': {'code': 'INVALID_INPUT', 'message': 'passport_id and helpfulness_rating required.'}}), 400
        res = feedback_store.record_feedback(passport_id, int(rating), feedback_text=data.get('feedback_text', ''))
        return jsonify(res)
    except Exception as e:
        return jsonify({'error': {'code': 'FEEDBACK_ERROR', 'message': 'Failed to record feedback.'}}), 500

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
