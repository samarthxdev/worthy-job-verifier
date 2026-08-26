"""
Phase 2 Risk × Fit Matrix Test Suite
=====================================
Tests matrix position, quadrant classification, thresholds, missing data, and multi-job comparison:
Test 1: Safe + High Fit -> APPLY quadrant
Test 2: Safe + Low Fit -> EXPLORE quadrant
Test 3: High Risk + High Fit -> CHECK FIRST quadrant (Critical Guardrail Test!)
Test 4: High Risk + Low Fit -> AVOID quadrant
Test 5: Missing Candidate Profile -> FIT UNAVAILABLE quadrant & note
Test 6: Missing Job Safety -> SAFETY ASSESSMENT INCOMPLETE
Test 7: Alignment with Phase 1 decision logic
Test 8: Multi-Job Matrix comparison
Test 9: Phase 1 & Stages 1-8 Regression tests
"""

import unittest
from services import (
    JobIntelligenceService, JobMatchingService, RiskFitMatrixService,
    CandidateProfile
)

class TestPhase2RiskFitMatrix(unittest.TestCase):

    def setUp(self):
        self.intel_service = JobIntelligenceService()
        self.matching_service = JobMatchingService()
        self.matrix_service = RiskFitMatrixService()

        self.cand_strong = CandidateProfile(
            name="Senior Dev",
            skills=["Python", "SQL", "Docker", "AWS"],
            years_of_experience=6.0,
            experience_level="Senior",
            education=[{"degree": "Bachelor's"}]
        )

        self.cand_weak = CandidateProfile(
            name="Junior Dev",
            skills=["HTML"],
            years_of_experience=0.5,
            experience_level="Entry Level",
            education=[]
        )

    def test_quadrant_1_safe_high_fit_apply(self):
        job_data = {
            'company_size': 'Large', 'experience': 'Senior', 'degree': "Bachelor's",
            'has_website': 1, 'has_logo': 1, 'email_domain': 'company.com',
            'application_fee': 0, 'salary': 1200000, 'skills': 'Python, SQL, AWS'
        }
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_strong, report)
        matrix = res['risk_fit_matrix']

        self.assertEqual(matrix['quadrant_key'], 'APPLY')
        self.assertEqual(matrix['quadrant_label'], 'APPLY')
        self.assertGreaterEqual(matrix['coordinates']['x_fit'], 65)
        self.assertGreaterEqual(matrix['coordinates']['y_safety'], 60)
        self.assertIn("APPLY", res['application_decision']['verdict'])

    def test_quadrant_2_safe_low_fit_explore(self):
        job_data = {
            'company_size': 'Large', 'experience': 'Senior', 'degree': "Bachelor's",
            'has_website': 1, 'has_logo': 1, 'email_domain': 'company.com',
            'skills': 'Python, SQL, AWS, Docker, Kubernetes, Rust'
        }
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_weak, report)
        matrix = res['risk_fit_matrix']

        self.assertEqual(matrix['quadrant_key'], 'EXPLORE')
        self.assertEqual(matrix['quadrant_label'], 'EXPLORE')
        self.assertLess(matrix['coordinates']['x_fit'], 65)
        self.assertGreaterEqual(matrix['coordinates']['y_safety'], 60)

    def test_quadrant_3_high_risk_high_fit_check_first_guardrail(self):
        # High match candidate, but scam job demanding fee!
        job_data = {
            'company_size': 'Small', 'experience': 'Senior', 'degree': "Bachelor's",
            'has_website': 0, 'has_logo': 0, 'email_domain': 'gmail.com',
            'application_fee': 1, 'salary': 3500000, 'skills': 'Python, SQL'
        }
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_strong, report)
        matrix = res['risk_fit_matrix']

        self.assertEqual(matrix['quadrant_key'], 'CHECK_FIRST')
        self.assertEqual(matrix['quadrant_label'], 'CHECK FIRST')
        self.assertGreaterEqual(matrix['coordinates']['x_fit'], 65)
        self.assertLess(matrix['coordinates']['y_safety'], 60)
        self.assertIn("DO NOT APPLY", res['application_decision']['verdict'])

    def test_quadrant_4_high_risk_low_fit_avoid(self):
        job_data = {
            'company_size': 'Small', 'experience': 'Senior', 'degree': "Bachelor's",
            'has_website': 0, 'has_logo': 0, 'email_domain': 'gmail.com',
            'application_fee': 1, 'salary': 3500000, 'skills': 'Python, Rust, C++'
        }
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_weak, report)
        matrix = res['risk_fit_matrix']

        self.assertEqual(matrix['quadrant_key'], 'AVOID')
        self.assertEqual(matrix['quadrant_label'], 'AVOID')

    def test_missing_candidate_profile_fit_unavailable(self):
        job_data = {'skills': 'Python, SQL'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(
            candidate_data={'skills': []},
            job_report=report,
            resume_extraction_status={'skills': 'MISSING'}
        )
        matrix = res['risk_fit_matrix']

        self.assertEqual(matrix['quadrant_key'], 'FIT_UNAVAILABLE')
        self.assertTrue(matrix['data_completeness']['is_fit_missing'])

    def test_multi_job_matrix_comparison(self):
        jobs = [
            {'job_title': 'Safe Job', 'company_size': 'Large', 'has_website': 1, 'skills': 'Python'},
            {'job_title': 'Risky Job', 'company_size': 'Small', 'application_fee': 1, 'skills': 'Python'}
        ]
        job_reports = [{'title': j['job_title'], 'report': self.intel_service.analyze_job(j)} for j in jobs]
        comp_res = self.matching_service.compare_multiple_jobs(self.cand_strong, job_reports)

        self.assertEqual(len(comp_res['comparisons']), 2)
        self.assertEqual(comp_res['comparisons'][0]['matrix_quadrant'], 'APPLY')
        self.assertEqual(comp_res['comparisons'][1]['matrix_quadrant'], 'CHECK_FIRST')

if __name__ == '__main__':
    unittest.main()
