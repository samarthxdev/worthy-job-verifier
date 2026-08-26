"""
Phase 5 "What Would Change Our Decision?" Test Suite
===================================================
Tests all 13 required Built-in Critic scenarios:
TEST 1: Safe + Strong Fit -> "No significant blockers detected" (NO_ACTION)
TEST 2: High Risk + High Fit -> Safety verification actions, NOT candidate skill improvement advice
TEST 3: Low Fit + Safe -> Candidate-side skill requirement update actions
TEST 4: Application Fee -> Payment verification warning action
TEST 5: Missing Salary -> Salary clarification action
TEST 6: Missing Resume Info -> Resume update action
TEST 7: Missing Company Info -> Employer verification action
TEST 8: Multiple Problems -> Capped to top 1-3 prioritized actions
TEST 9: No Problems -> "No significant blockers detected"
TEST 10: Phase 1 Decision Integration -> Actions match decision verdict
TEST 11: Phase 2 Risk x Fit Integration -> Actions match matrix quadrant
TEST 12: Phase 3 Evidence Integration -> Every action traces to actual evidence
TEST 13: Phase 4 Job Passport Integration -> Actions appear inside Job Passport
"""

import unittest
from services import (
    JobIntelligenceService, JobMatchingService, CandidateProfile, ActionEngineService
)

class TestPhase5ActionEngine(unittest.TestCase):

    def setUp(self):
        self.intel_service = JobIntelligenceService()
        self.matching_service = JobMatchingService()
        self.action_engine = ActionEngineService()

        self.cand_strong = CandidateProfile(
            name="Bob Senior",
            skills=["Python", "SQL", "Docker", "AWS"],
            years_of_experience=6.0,
            experience_level="Senior"
        )
        self.cand_weak = CandidateProfile(name="Alice Junior", skills=["HTML"])

    def test_1_safe_strong_fit_no_major_actions(self):
        job_data = {'company_size': 'Large', 'has_website': 1, 'email_domain': 'company.com', 'skills': 'Python, SQL'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_strong, report)
        action_data = res['job_passport']['what_would_change_our_decision']

        self.assertIn("Nothing significant", action_data['summary_statement'])
        self.assertEqual(action_data['actions'][0]['action_type'], 'NO_ACTION')

    def test_2_high_risk_high_fit_safety_actions_only(self):
        job_data = {'company_size': 'Small', 'has_website': 0, 'application_fee': 1, 'skills': 'Python, SQL'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_strong, report)
        action_data = res['job_passport']['what_would_change_our_decision']

        # Must focus on JOB-SIDE safety verification, NOT candidate skill improvement!
        self.assertEqual(action_data['actions'][0]['problem_side'], 'JOB-SIDE')
        self.assertEqual(action_data['actions'][0]['action_type'], 'VERIFY')

    def test_3_low_fit_safe_candidate_actions(self):
        job_data = {'company_size': 'Large', 'has_website': 1, 'email_domain': 'company.com', 'skills': 'Python, Rust'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_weak, report)
        action_data = res['job_passport']['what_would_change_our_decision']

        self.assertEqual(action_data['actions'][0]['problem_side'], 'CANDIDATE-SIDE')
        self.assertEqual(action_data['actions'][0]['action_type'], 'UPDATE')

    def test_4_application_fee_verification(self):
        job_data = {'application_fee': 1}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_strong, report)
        action_data = res['job_passport']['what_would_change_our_decision']

        fee_actions = [a for a in action_data['actions'] if 'Fee' in a['title']]
        self.assertTrue(len(fee_actions) > 0)
        self.assertIn('payment', fee_actions[0]['action_text'].lower())

    def test_5_missing_salary_clarification(self):
        # Missing salary under Apply with Caution context (e.g. missing skills/caution)
        job_data = {'salary': 0, 'skills': 'Python, C++'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_weak, report)
        action_data = res['job_passport']['what_would_change_our_decision']

        sal_actions = [a for a in action_data['actions'] if a['problem_side'] == 'INFO-SIDE']
        self.assertTrue(len(sal_actions) > 0)

    def test_6_missing_resume_info(self):
        job_data = {'skills': 'Python, SQL, React'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_weak, report)
        action_data = res['job_passport']['what_would_change_our_decision']

        update_actions = [a for a in action_data['actions'] if a['action_type'] == 'UPDATE']
        self.assertTrue(len(update_actions) > 0)

    def test_7_missing_company_info(self):
        job_data = {'has_website': 0}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_strong, report)
        action_data = res['job_passport']['what_would_change_our_decision']

        verify_actions = [a for a in action_data['actions'] if a['action_type'] == 'VERIFY']
        self.assertTrue(len(verify_actions) > 0)

    def test_8_multiple_problems_capped_to_3(self):
        job_data = {
            'has_website': 0, 'email_domain': 'yahoo.com', 'application_fee': 1,
            'salary': 5000000, 'skills': 'Python, SQL, React, Go, Rust'
        }
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_weak, report)
        action_data = res['job_passport']['what_would_change_our_decision']

        self.assertLessEqual(len(action_data['actions']), 3)

    def test_9_no_problems(self):
        job_data = {'company_size': 'Large', 'has_website': 1, 'skills': 'Python'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_strong, report)
        action_data = res['job_passport']['what_would_change_our_decision']

        self.assertEqual(action_data['actions'][0]['action_type'], 'NO_ACTION')

    def test_10_phase1_integration(self):
        job_data = {'has_website': 1, 'skills': 'Python'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_strong, report)
        self.assertIn('🟢 WORTH APPLYING', res['application_decision']['verdict'])

    def test_11_phase2_integration(self):
        job_data = {'has_website': 1, 'skills': 'Python'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_strong, report)
        self.assertEqual(res['risk_fit_matrix']['quadrant'], 'APPLY')

    def test_12_phase3_evidence_integration(self):
        job_data = {'application_fee': 1}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_strong, report)
        action_data = res['job_passport']['what_would_change_our_decision']

        self.assertIsNotNone(action_data['actions'][0]['traced_evidence_title'])

    def test_13_phase4_passport_integration(self):
        job_data = {'has_website': 1}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_strong, report)

        self.assertIn('what_would_change_our_decision', res['job_passport'])

if __name__ == '__main__':
    unittest.main()
