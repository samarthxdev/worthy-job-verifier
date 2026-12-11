"""
test_phase_b_auth_db.py
=======================
Tests for Phase B:
1. SQLite schema & thread-safe JobFeedbackStore persistence
2. User registration, duplicate email rejection, login, wrong password, logout
3. Persistent resume saving & auto-loading via /api/auth/me and /api/profile/resume
4. Job verification history linked to user_id via /evaluate_should_i_apply & /api/profile/history
5. Security: 401 unauthorized access, 403 CSRF validation, /health endpoint
"""

import os
import tempfile
import unittest

from services.db import reset_db_cache_for_tests
from services.auth_service import AuthService
from services.feedback_store import JobFeedbackStore
from app import app, auth_service, feedback_store, matching_service


class TestPhaseBAuthAndDB(unittest.TestCase):

    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmp_dir, 'test_worthy.db')
        os.environ['WORTHY_DB_PATH'] = self.db_path
        reset_db_cache_for_tests()

        # Point app services to isolated test DB
        auth_service.db_path = self.db_path
        feedback_store.db_path = self.db_path
        matching_service.passport_service.feedback_store.db_path = self.db_path
        matching_service.risk_memory.feedback_store.db_path = self.db_path
        matching_service.historical_salary.feedback_store.db_path = self.db_path

        app.config['TESTING'] = True
        self.client = app.test_client()

    def tearDown(self):
        os.environ.pop('WORTHY_DB_PATH', None)
        reset_db_cache_for_tests()

    def test_1_health_endpoint(self):
        resp = self.client.get('/health')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()['status'], 'ok')

    def test_2_register_login_and_duplicate_email(self):
        r1 = self.client.post('/api/auth/register', json={
            'name': 'Samarth',
            'email': 'samarth@example.com',
            'password': 'StrongPassword123'
        })
        self.assertEqual(r1.status_code, 201)
        d1 = r1.get_json()
        self.assertTrue(d1['success'])
        self.assertEqual(d1['user']['email'], 'samarth@example.com')
        self.assertIn('csrf_token', d1)

        # Duplicate email rejected
        r_dup = self.client.post('/api/auth/register', json={
            'name': 'Other',
            'email': 'samarth@example.com',
            'password': 'StrongPassword123'
        })
        self.assertEqual(r_dup.status_code, 409)

        # Wrong password rejected
        r_bad = self.client.post('/api/auth/login', json={
            'email': 'samarth@example.com',
            'password': 'WrongPassword'
        })
        self.assertEqual(r_bad.status_code, 401)

        # Correct login succeeds
        r_ok = self.client.post('/api/auth/login', json={
            'email': 'samarth@example.com',
            'password': 'StrongPassword123'
        })
        self.assertEqual(r_ok.status_code, 200)
        self.assertTrue(r_ok.get_json()['success'])

    def test_3_persistent_resume_and_csrf_protection(self):
        # Unauthenticated access blocked
        r_unauth = self.client.post('/api/profile/resume', json={'text': 'Python developer with 4 years experience in Flask and SQL.'})
        self.assertEqual(r_unauth.status_code, 401)

        # Register & get CSRF token
        reg = self.client.post('/api/auth/register', json={
            'name': 'Alex',
            'email': 'alex@example.com',
            'password': 'Password1234'
        }).get_json()
        csrf = reg['csrf_token']

        # Missing CSRF blocked
        r_nocsrf = self.client.post('/api/profile/resume', json={
            'text': 'Senior Python Developer with 5 years experience in Django, SQL, Docker, AWS.'
        })
        self.assertEqual(r_nocsrf.status_code, 403)

        # Valid save with CSRF succeeds
        r_save = self.client.post(
            '/api/profile/resume',
            headers={'X-CSRF-Token': csrf},
            json={'text': 'Senior Python Developer with 5 years experience in Django, SQL, Docker, AWS.'}
        )
        self.assertEqual(r_save.status_code, 200)
        saved = r_save.get_json()['resume']
        self.assertIn('Python', saved['candidate_profile']['skills'])

        # Logout, then log back in -> resume persists automatically via /api/auth/me!
        r_out = self.client.post('/api/auth/logout', headers={'X-CSRF-Token': csrf})
        self.assertEqual(r_out.status_code, 200)

        r_me_guest = self.client.get('/api/auth/me').get_json()
        self.assertFalse(r_me_guest['authenticated'])

        r_login = self.client.post('/api/auth/login', json={
            'email': 'alex@example.com',
            'password': 'Password1234'
        }).get_json()
        self.assertIsNotNone(r_login['active_resume'])
        self.assertIn('Python', r_login['active_resume']['candidate_profile']['skills'])

    def test_4_job_evaluation_saved_to_user_history(self):
        self.client.post('/api/auth/register', json={
            'name': 'Priya',
            'email': 'priya@example.com',
            'password': 'Password1234'
        })

        eval_resp = self.client.post('/evaluate_should_i_apply', json={
            'job_data': {
                'job_title': 'Backend Python Engineer',
                'company_name': 'Acme Corp',
                'email_domain': 'company.com',
                'has_website': 1,
                'skills': 'Python, SQL'
            },
            'candidate_profile': {
                'skills': ['Python', 'SQL'],
                'years_of_experience': 4.0,
                'experience_level': 'Mid Level'
            }
        })
        self.assertEqual(eval_resp.status_code, 200)

        hist_resp = self.client.get('/api/profile/history')
        self.assertEqual(hist_resp.status_code, 200)
        history = hist_resp.get_json()['history']
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]['job_identity']['job_title'], 'Backend Python Engineer')

    def test_5_owasp_security_headers_and_passport_ownership(self):
        # Verify tightened CSP & security headers
        resp = self.client.get('/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers.get('X-Frame-Options'), 'DENY')
        self.assertEqual(resp.headers.get('X-Content-Type-Options'), 'nosniff')
        self.assertEqual(resp.headers.get('Referrer-Policy'), 'strict-origin-when-cross-origin')
        csp = resp.headers.get('Content-Security-Policy', '')
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertIn("object-src 'none'", csp)
        self.assertIn(b'integrity="sha512-', resp.data)

        # User A creates a passport
        self.client.post('/api/auth/register', json={
            'name': 'UserA', 'email': 'usera@example.com', 'password': 'Password1234'
        })
        ev = self.client.post('/evaluate_should_i_apply', json={
            'job_data': {'job_title': 'Python Dev', 'company_name': 'Acme', 'skills': 'Python'},
            'candidate_profile': {'skills': ['Python'], 'years_of_experience': 2.0}
        }).get_json()
        pid = ev['job_passport']['metadata']['passport_id']

        # User B tries to mutate User A's passport -> 403 Forbidden
        self.client.post('/api/auth/register', json={
            'name': 'UserB', 'email': 'userb@example.com', 'password': 'Password1234'
        })
        r_forbid = self.client.post('/record_outcome', json={
            'passport_id': pid,
            'application_status': 'APPLIED'
        })
        self.assertEqual(r_forbid.status_code, 403)


if __name__ == '__main__':
    unittest.main()
