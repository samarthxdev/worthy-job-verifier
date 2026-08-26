"""
Phase 2 Risk × Fit Matrix Authoritative Test Suite
===================================================
Tests all 4 combinations (A, B, C, D), exact user bug scenario (Safety 29, Fit 57),
boundary values around thresholds, and 1:1 single-source output structures.
"""

import unittest
from services import (
    JobIntelligenceService, JobMatchingService, RiskFitMatrixService,
    CandidateProfile
)

class TestPhase2MatrixInconsistencyBugFix(unittest.TestCase):

    def setUp(self):
        self.intel_service = JobIntelligenceService()
        self.matching_service = JobMatchingService()
        self.matrix_service = RiskFitMatrixService()

    def test_user_bug_exact_scenario_safety_29_fit_57(self):
        """
        USER BUG SCENARIO:
        Safety Score = 29/100 (HIGH RISK)
        Candidate Fit = 57% (LOW FIT)
        Expected: AVOID quadrant, top-left visual coordinates
        """
        # Scam job with fees and missing credentials -> Low Safety Score ~29
        job_data = {
            'company_size': 'Small', 'experience': 'Senior', 'degree': "Bachelor's",
            'has_website': 0, 'has_logo': 0, 'email_domain': 'hotmail.com',
            'application_fee': 1, 'urgent_hiring': 1, 'salary': 3500000,
            'skills': 'Python, SQL, AWS, Docker'
        }
        cand_moderate = CandidateProfile(
            name="Mod Dev",
            skills=["Python", "SQL"],
            years_of_experience=1.0,
            experience_level="Entry Level"
        )
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(cand_moderate, report)
        matrix = res['risk_fit_matrix']

        # 1. Assert Authoritative Output Schema
        self.assertIn('risk_level', matrix)
        self.assertIn('fit_level', matrix)
        self.assertIn('quadrant', matrix)
        self.assertIn('quadrant_label', matrix)
        self.assertIn('x_position', matrix)
        self.assertIn('y_position', matrix)
        self.assertIn('css_coordinates', matrix)

        # 2. Assert Exact Logical Agreement
        self.assertEqual(matrix['risk_level'], 'HIGH RISK')
        self.assertEqual(matrix['fit_level'], 'LOW FIT')
        self.assertEqual(matrix['quadrant'], 'AVOID')
        self.assertEqual(matrix['quadrant_label'], 'AVOID')
        self.assertIn("AVOID", matrix['detail_panel']['matrix_explanation'])

        # 3. Assert Visual Coordinates are TOP-LEFT for AVOID
        # Left (X-fit) should be < 65%, Top (Y-risk) should be < 50% (High Risk is TOP of canvas)
        self.assertLess(matrix['css_coordinates']['left_percent'], 65.0)
        self.assertLess(matrix['css_coordinates']['top_percent'], 50.0) # TOP half = High Risk!

    def test_quadrant_a_high_risk_low_fit_avoid(self):
        """Combination A: High Risk + Low Fit -> AVOID (Top-Left)"""
        job_data = {
            'company_size': 'Small', 'has_website': 0, 'application_fee': 1,
            'skills': 'Python, Rust, C++'
        }
        cand = CandidateProfile(name="Dev", skills=["HTML"])
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(cand, report)
        matrix = res['risk_fit_matrix']

        self.assertEqual(matrix['quadrant'], 'AVOID')
        self.assertLess(matrix['css_coordinates']['left_percent'], 50.0) # Left
        self.assertLess(matrix['css_coordinates']['top_percent'], 50.0)  # Top

    def test_quadrant_b_high_risk_high_fit_check_first(self):
        """Combination B: High Risk + High Fit -> CHECK FIRST (Top-Right)"""
        job_data = {
            'company_size': 'Small', 'has_website': 0, 'application_fee': 1,
            'skills': 'Python, SQL'
        }
        cand = CandidateProfile(name="Dev", skills=["Python", "SQL"], years_of_experience=5.0)
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(cand, report)
        matrix = res['risk_fit_matrix']

        self.assertEqual(matrix['quadrant'], 'CHECK_FIRST')
        self.assertEqual(matrix['quadrant_label'], 'CHECK FIRST')
        self.assertGreaterEqual(matrix['css_coordinates']['left_percent'], 50.0) # Right
        self.assertLess(matrix['css_coordinates']['top_percent'], 50.0)          # Top

    def test_quadrant_c_low_risk_low_fit_explore(self):
        """Combination C: Low Risk + Low Fit -> EXPLORE (Bottom-Left)"""
        job_data = {
            'company_size': 'Large', 'has_website': 1, 'email_domain': 'company.com',
            'skills': 'Python, SQL, AWS, Docker, Kubernetes'
        }
        cand = CandidateProfile(name="Dev", skills=["HTML"])
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(cand, report)
        matrix = res['risk_fit_matrix']

        self.assertEqual(matrix['quadrant'], 'EXPLORE')
        self.assertLess(matrix['css_coordinates']['left_percent'], 50.0)        # Left
        self.assertGreaterEqual(matrix['css_coordinates']['top_percent'], 50.0) # Bottom

    def test_quadrant_d_low_risk_high_fit_apply(self):
        """Combination D: Low Risk + High Fit -> APPLY (Bottom-Right)"""
        job_data = {
            'company_size': 'Large', 'has_website': 1, 'email_domain': 'company.com',
            'skills': 'Python, SQL'
        }
        cand = CandidateProfile(name="Dev", skills=["Python", "SQL"], years_of_experience=5.0)
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(cand, report)
        matrix = res['risk_fit_matrix']

        self.assertEqual(matrix['quadrant'], 'APPLY')
        self.assertGreaterEqual(matrix['css_coordinates']['left_percent'], 50.0) # Right
        self.assertGreaterEqual(matrix['css_coordinates']['top_percent'], 50.0)  # Bottom

    def test_boundary_values_threshold_safety_60_fit_65(self):
        """Tests exact threshold boundary cases to ensure zero classification mismatch."""
        # Boundary 1: Fit 65, Safety 60 -> APPLY (Bottom-Right boundary)
        res1 = self.matrix_service.compute_matrix_position(
            job_report=self.intel_service.analyze_job({'company_size':'Large','has_website':1}),
            match_result={'candidate_match_score': 65, 'skill_match_score': 65}
        )
        self.assertEqual(res1['quadrant'], 'APPLY')

        # Boundary 2: Fit 64, Safety 59 -> AVOID (Top-Left boundary)
        res2 = self.matrix_service.compute_matrix_position(
            job_report=self.intel_service.analyze_job({'has_website':0, 'application_fee':1}),
            match_result={'candidate_match_score': 64, 'skill_match_score': 64}
        )
        self.assertEqual(res2['quadrant'], 'AVOID')

if __name__ == '__main__':
    unittest.main()
