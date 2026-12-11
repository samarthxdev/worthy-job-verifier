"""
test_phase_a_fixes.py
=====================
Integration & regression tests for Phase A fixes:
1. Screenshot / image OCR ingestion (standard, dark-mode, non-ASCII filename)
2. Resume parser error handling (/upload_resume)
3. Standalone ML salary prediction (/predict_salary)
4. Standalone fake job safety audit (/detect_fake)
5. Outcome & feedback endpoints (/record_outcome, /record_feedback)
6. Residual 500000.0 salary collision fix in HistoricalSalaryService
"""

import io
import unittest
from PIL import Image, ImageDraw

from app import app, feedback_store
from services.historical_salary_service import HistoricalSalaryService
from services.external_verification_service import ExternalVerificationService


class TestPhaseAFixes(unittest.TestCase):

    def setUp(self):
        self.client = app.test_client()
        app.config['TESTING'] = True

    def test_1_screenshot_ocr_standard_and_non_ascii_filename(self):
        img = Image.new('RGB', (500, 120), color='white')
        d = ImageDraw.Draw(img)
        d.text((15, 30), 'Senior Python Developer at Acme Corp\nSalary 14 LPA', fill='black')
        buf = io.BytesIO()
        img.save(buf, format='PNG')
        buf.seek(0)

        resp = self.client.post(
            '/ingest_universal_job',
            data={'file': (buf, '스크린샷.png')},
            content_type='multipart/form-data'
        )
        data = resp.get_json()
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(data['success'])
        self.assertEqual(data['extraction_method'], 'IMAGE_OCR_SUCCESS')
        self.assertEqual(data['extracted_fields']['salary'], 1400000.0)

    def test_2_screenshot_ocr_dark_mode_fallback(self):
        img = Image.new('RGB', (500, 120), color=(15, 18, 25))
        d = ImageDraw.Draw(img)
        d.text((15, 30), 'Backend Engineer at TechCorp Salary 10 LPA', fill=(240, 240, 240))
        buf = io.BytesIO()
        img.save(buf, format='PNG')
        buf.seek(0)

        resp = self.client.post(
            '/ingest_universal_job',
            data={'file': (buf, 'dark_screenshot.png')},
            content_type='multipart/form-data'
        )
        data = resp.get_json()
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(data['success'])
        self.assertEqual(data['extraction_method'], 'IMAGE_OCR_SUCCESS')

    def test_3_upload_resume_short_text_returns_400_not_200(self):
        resp = self.client.post('/upload_resume', json={'text': 'too short'})
        data = resp.get_json()
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(data['success'])
        self.assertIn('error', data)

    def test_4_upload_resume_valid_text_returns_profile(self):
        resp = self.client.post(
            '/upload_resume',
            json={'text': 'Senior Python Developer with 4 years of experience in Flask, SQL, Docker, and AWS.'}
        )
        data = resp.get_json()
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(data['success'])
        self.assertIn('Python', data['candidate_profile']['skills'])

    def test_5_predict_salary_uses_ml_model(self):
        resp = self.client.post('/predict_salary', json={'years_of_experience': 4})
        data = resp.get_json()
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(data['success'])
        self.assertEqual(data['experience_level'], 'Mid Level')
        self.assertIn('expected_range_lpa', data['salary_analysis'])
        self.assertIn('monthly_estimated', data['salary_analysis'])

        bad_resp = self.client.post('/predict_salary', json={'years_of_experience': -2})
        self.assertEqual(bad_resp.status_code, 400)

    def test_6_detect_fake_returns_real_risk_not_hardcoded_verified(self):
        resp = self.client.post('/detect_fake', json={
            'job_title': 'Data Entry Clerk',
            'company_name': 'QuickCash',
            'email_domain': 'jobs-apply.com',
            'application_fee': 1,
            'urgent_hiring': 1,
            'has_website': 0
        })
        data = resp.get_json()
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(data['success'])
        self.assertEqual(data['safety_analysis']['risk_level'], 'HIGH RISK')
        self.assertNotEqual(data['trust_analysis']['verification_status'], 'VERIFIED')

    def test_7_record_outcome_and_feedback_no_server_crash(self):
        pid = 'TEST-PHASE-A-PASSPORT'
        feedback_store.save_prediction_snapshot(
            passport_id=pid,
            job_identity={'job_title': 'Engineer', 'company_name': 'Acme'},
            decision_report={'verdict': 'APPLY', 'application_score': 85},
            matrix_data={'quadrant': 'APPLY'},
            safety_info={'risk_level': 'LOW RISK', 'job_safety_score': 92},
            salary_info={'advertised_salary_lpa': 'Rs. 12.0 LPA'},
            match_result={'candidate_match_score': 88}
        )

        r_out = self.client.post('/record_outcome', json={
            'passport_id': pid,
            'application_status': 'APPLIED',
            'notes': 'Submitted online'
        })
        self.assertEqual(r_out.status_code, 200)
        self.assertTrue(r_out.get_json()['success'])

        r_fb = self.client.post('/record_feedback', json={
            'passport_id': pid,
            'helpfulness_rating': 5,
            'feedback_text': 'Accurate check'
        })
        self.assertEqual(r_fb.status_code, 200)
        self.assertTrue(r_fb.get_json()['success'])

    def test_8_historical_salary_preserves_5_lpa(self):
        svc = HistoricalSalaryService()
        min_v, max_v, display = svc.normalize_salary_text(500000.0)
        self.assertEqual(min_v, 500000.0)
        self.assertEqual(max_v, 500000.0)
        self.assertEqual(display, 'Rs. 5.0 LPA')

    def test_9_ssrf_url_validation(self):
        verifier = ExternalVerificationService()
        safe, _ = verifier.is_safe_url('http://127.0.0.1:5000/admin')
        self.assertFalse(safe)
        safe_file, _ = verifier.is_safe_url('file:///etc/passwd')
        self.assertFalse(safe_file)

    def test_10_evaluate_requires_resume_profile(self):
        resp = self.client.post('/evaluate_should_i_apply', json={
            'job_data': {'job_title': 'Software Engineer', 'company_name': 'Acme'},
            'candidate_profile': {'skills': [], 'years_of_experience': 0}
        })
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.get_json()['error']['code'], 'RESUME_REQUIRED')

        ok_resp = self.client.post('/evaluate_should_i_apply', json={
            'job_data': {'job_title': 'Software Engineer', 'company_name': 'Acme', 'skills': 'Python, SQL'},
            'candidate_profile': {'skills': ['Python', 'SQL'], 'years_of_experience': 3.0, 'experience_level': 'Mid Level'}
        })
        self.assertEqual(ok_resp.status_code, 200)
        self.assertTrue(ok_resp.get_json()['success'])


if __name__ == '__main__':
    unittest.main()
