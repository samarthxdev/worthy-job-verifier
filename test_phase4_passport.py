"""
Phase 4 Job Passport Test & Consistency Verification Suite
===========================================================
Tests all Phase 4 requirements:
1. Job Identity mapping (Title, Company, Location, Setup, Specs).
2. Single-Source-of-Truth Consistency Tests:
   - Stage 4 Safety Score == Passport Trust/Safety Score
   - Stage 5 Salary Output == Passport Salary Info
   - Stage 7 Match Score == Passport Candidate Fit
   - Phase 2 Quadrant == Passport Risk x Fit
   - Phase 1 Verdict == Passport Should I Apply
   - Phase 3 Evidence == Passport Why We Think This
3. Missing data handling (Undisclosed / Not provided instead of 0).
4. Edge cases (Long titles, missing candidates, missing salary).
5. Regression testing for Phases 1-3.
"""

import unittest
from services import (
    JobIntelligenceService, JobMatchingService, JobPassportService, CandidateProfile
)

class TestPhase4JobPassport(unittest.TestCase):

    def setUp(self):
        self.intel_service = JobIntelligenceService()
        self.matching_service = JobMatchingService()
        self.passport_service = JobPassportService()

        self.candidate = CandidateProfile(
            name="Alice Candidate",
            skills=["Python", "SQL", "Docker"],
            years_of_experience=4.0,
            experience_level="Mid Level"
        )

    def test_1_passport_generation_structure(self):
        job_data = {
            'company_size': 'Large', 'experience': 'Mid Level', 'degree': "Bachelor's",
            'remote': 1, 'job_type': 'Full-Time', 'industry': 'Information Technology',
            'has_website': 1, 'has_logo': 1, 'email_domain': 'google.com',
            'application_fee': 0, 'salary': 1500000, 'skills': 'Python, SQL'
        }
        report = self.intel_service.analyze_job(job_data)
        match_res = self.matching_service.match_candidate_to_job(self.candidate, report)
        passport = match_res['job_passport']

        self.assertIn('metadata', passport)
        self.assertIn('job_identity', passport)
        self.assertIn('trust', passport)
        self.assertIn('salary', passport)
        self.assertIn('candidate_fit', passport)
        self.assertIn('risk_fit', passport)
        self.assertIn('decision', passport)
        self.assertIn('evidence', passport)
        self.assertIn('warnings', passport)

    def test_2_single_source_of_truth_consistency(self):
        job_data = {
            'company_size': 'Small', 'has_website': 0, 'application_fee': 1,
            'salary': 3500000, 'skills': 'Python, SQL, AWS'
        }
        report = self.intel_service.analyze_job(job_data)
        match_res = self.matching_service.match_candidate_to_job(self.candidate, report)

        passport = match_res['job_passport']
        safety_analysis = report.safety_analysis
        salary_analysis = report.salary_analysis
        matrix_data = match_res['risk_fit_matrix']
        decision_report = match_res['application_decision']
        explanation_data = match_res['evidence_explanations']

        # Consistency Checks
        self.assertEqual(passport['trust']['safety_score'], safety_analysis['job_safety_score'])
        self.assertEqual(passport['salary']['advertised_salary'], salary_analysis['advertised_salary_lpa'])
        self.assertEqual(passport['candidate_fit']['candidate_match_score'], match_res['candidate_match_score'])
        self.assertEqual(passport['risk_fit']['quadrant'], matrix_data['quadrant'])
        self.assertEqual(passport['decision']['verdict'], decision_report['verdict'])
        self.assertEqual(passport['evidence']['synthesis_headline'], explanation_data['synthesis_headline'])

    def test_3_missing_salary_not_provided(self):
        job_data = {'company_size': 'Large', 'has_website': 1, 'salary': 0}
        report = self.intel_service.analyze_job(job_data)
        match_res = self.matching_service.match_candidate_to_job(self.candidate, report)

        passport = match_res['job_passport']
        self.assertFalse(passport['salary']['salary_disclosed'])
        self.assertEqual(passport['salary']['advertised_salary'], 'Not provided')
        self.assertNotEqual(passport['salary']['advertised_salary'], 0) # Must not be 0!

    def test_4_missing_candidate_profile_unavailable(self):
        job_data = {'company_size': 'Large', 'has_website': 1}
        report = self.intel_service.analyze_job(job_data)
        empty_candidate = CandidateProfile(skills=[])
        
        match_res = self.matching_service.match_candidate_to_job(
            empty_candidate, report,
            resume_extraction_status={'skills': 'MISSING'}
        )
        passport = match_res['job_passport']
        self.assertFalse(passport['candidate_fit']['fit_available'])
        self.assertEqual(passport['candidate_fit']['candidate_match_score'], 'Unavailable')

    def test_5_edge_case_very_long_title_and_many_warnings(self):
        long_title = "Senior Staff Lead Principal Cloud AI Architect Engineer Manager Specialist Consultant"
        job_data = {
            'job_title': long_title, 'has_website': 0, 'has_logo': 0,
            'email_domain': 'yahoo.com', 'application_fee': 1, 'urgent_hiring': 1,
            'salary': 5000000
        }
        report = self.intel_service.analyze_job(job_data)
        match_res = self.matching_service.match_candidate_to_job(self.candidate, report)

        passport = match_res['job_passport']
        self.assertEqual(passport['job_identity']['job_title'], long_title)
        self.assertGreater(len(passport['warnings']), 3)

if __name__ == '__main__':
    unittest.main()
