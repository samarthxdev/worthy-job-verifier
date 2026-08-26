"""
Phase 1 "Should I Apply?" Decision Loop Test Suite
===================================================
Tests all 11 required Built-in Critic scenarios:
Test 1: High safety + high match + reasonable salary -> 🟢 WORTH APPLYING
Test 2: High match + critical safety risk -> 🔴 DO NOT APPLY (Safety Guardrail Triggered)
Test 3: Low match + safe legitimate job -> 🔴 DO NOT APPLY / LOW MATCH
Test 4: Strong match + salary anomaly + otherwise safe -> 🟡 APPLY WITH CAUTION
Test 5: Strong match + missing salary -> No penalty for undisclosed salary
Test 6: Incomplete resume -> Limited/Medium confidence rather than fabricated info
Test 7: Incomplete job description -> Limited/Medium confidence
Test 8: Deterministic result (Same input twice -> identical output)
Test 9: Existing manual Salary Predictor regression test
Test 10: Existing manual Fake Job Detector regression test
Test 11: Existing automatic Job Analysis regression test
"""

import unittest
from services import (
    JobIntelligenceService, JobMatchingService, ApplicationDecisionEngine,
    CandidateProfile, NormalizedJob
)

class TestPhase1DecisionLoop(unittest.TestCase):

    def setUp(self):
        self.intel_service = JobIntelligenceService()
        self.matching_service = JobMatchingService()
        self.decision_engine = ApplicationDecisionEngine()

        self.candidate_strong = CandidateProfile(
            name="John Senior",
            skills=["Python", "SQL", "Docker", "AWS", "Machine Learning"],
            years_of_experience=6.0,
            experience_level="Senior",
            education=[{"degree": "Bachelor's"}]
        )

        self.candidate_weak = CandidateProfile(
            name="Jane Junior",
            skills=["HTML", "CSS"],
            years_of_experience=0.5,
            experience_level="Entry Level",
            education=[]
        )

    def test_scenario_1_high_safety_high_match_reasonable_salary(self):
        job_data = {
            'company_size': 'Large', 'experience': 'Senior', 'degree': "Bachelor's",
            'job_type': 'Full-Time', 'industry': 'Information Technology', 'remote': 0,
            'has_website': 1, 'has_logo': 1, 'email_domain': 'company.com',
            'application_fee': 0, 'urgent_hiring': 0, 'salary': 1200000,
            'skills': 'Python, SQL, Docker, AWS'
        }
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.candidate_strong, report)
        decision = res['application_decision']

        self.assertEqual(decision['verdict'], '🟢 WORTH APPLYING')
        self.assertGreaterEqual(decision['application_score'], 75)
        self.assertFalse(decision['guardrail_triggered'])
        self.assertIn("trust", decision['dimensions'])
        self.assertIn("salary", decision['dimensions'])

    def test_scenario_2_high_match_critical_safety_risk_guardrail(self):
        # Scam job demanding fee
        job_data = {
            'company_size': 'Small', 'experience': 'Senior', 'degree': "Bachelor's",
            'has_website': 0, 'has_logo': 0, 'email_domain': 'hotmail.com',
            'application_fee': 1, 'urgent_hiring': 1, 'salary': 3500000,
            'skills': 'Python, SQL, Docker'
        }
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.candidate_strong, report)
        decision = res['application_decision']

        self.assertEqual(decision['verdict'], '🔴 DO NOT APPLY')
        self.assertTrue(decision['guardrail_triggered'])
        self.assertLessEqual(decision['application_score'], 30)

    def test_scenario_3_low_match_safe_legitimate_job(self):
        job_data = {
            'company_size': 'Large', 'experience': 'Senior', 'degree': "Bachelor's",
            'has_website': 1, 'has_logo': 1, 'email_domain': 'company.com',
            'skills': 'Python, SQL, Docker, AWS, Machine Learning'
        }
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.candidate_weak, report)
        decision = res['application_decision']

        self.assertEqual(decision['verdict'], '🔴 DO NOT APPLY')
        self.assertLess(decision['dimensions']['your_fit'], 40)

    def test_scenario_4_strong_match_salary_anomaly(self):
        job_data = {
            'company_size': 'Small', 'experience': 'Entry Level', 'degree': 'High School',
            'has_website': 1, 'has_logo': 1, 'email_domain': 'company.com',
            'application_fee': 0, 'urgent_hiring': 0, 'salary': 3500000, # 35 Lakhs vs ~3 Lakhs market
            'skills': 'Python, SQL'
        }
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.candidate_strong, report)
        decision = res['application_decision']

        self.assertEqual(decision['verdict'], '🟡 APPLY WITH CAUTION')
        self.assertTrue(decision['guardrail_triggered'])

    def test_scenario_5_strong_match_missing_salary(self):
        # Salary undisclosed = 0
        job_data = {
            'company_size': 'Large', 'experience': 'Senior', 'degree': "Bachelor's",
            'has_website': 1, 'has_logo': 1, 'email_domain': 'company.com',
            'salary': 0, 'skills': 'Python, SQL'
        }
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.candidate_strong, report)
        decision = res['application_decision']

        self.assertEqual(decision['verdict'], '🟢 WORTH APPLYING')
        self.assertEqual(decision['dimensions']['salary'], 80) # Neutral score

    def test_scenario_6_incomplete_resume(self):
        cand_sparse = CandidateProfile(name="Sparse", skills=[], years_of_experience=0.0)
        job_data = {'skills': 'Python, SQL'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(
            cand_sparse.to_dict(), report,
            resume_extraction_status={'skills':'MISSING', 'experience':'MISSING'}
        )
        decision = res['application_decision']

        self.assertIn(decision['analysis_confidence'], ['Limited', 'Medium'])

    def test_scenario_7_incomplete_job_description(self):
        job_sparse = {'job_title': 'Developer'}
        report = self.intel_service.analyze_job(job_sparse)
        res = self.matching_service.match_candidate_to_job(
            self.candidate_strong, report,
            job_fields_status={'company_size':'MISSING', 'degree':'MISSING', 'industry':'MISSING', 'job_type':'MISSING'}
        )
        decision = res['application_decision']

        self.assertEqual(decision['analysis_confidence'], 'Limited')

    def test_scenario_8_deterministic_output(self):
        job_data = {'company_size': 'Large', 'skills': 'Python'}
        report = self.intel_service.analyze_job(job_data)
        res1 = self.matching_service.match_candidate_to_job(self.candidate_strong, report)
        res2 = self.matching_service.match_candidate_to_job(self.candidate_strong, report)

        self.assertEqual(res1['application_decision']['application_score'], res2['application_decision']['application_score'])
        self.assertEqual(res1['application_decision']['verdict'], res2['application_decision']['verdict'])

    def test_scenario_9_regression_predict_salary(self):
        job = NormalizedJob.from_dict({'company_size': 'Medium', 'experience': 'Senior'})
        res = self.intel_service.salary_service.predict_salary(job)
        self.assertTrue(res['success'])
        self.assertIn('Rs.', res['predicted_salary'])

    def test_scenario_10_regression_detect_fake(self):
        job = NormalizedJob.from_dict({'has_website': 1, 'application_fee': 0})
        res = self.intel_service.fraud_service.detect_fraud(job)
        self.assertTrue(res['success'])

    def test_scenario_11_regression_automatic_job_analysis(self):
        res = self.intel_service.analyze_job_text("Senior Python Engineer needed at TechCorp. Salary Rs 15 LPA.")
        self.assertTrue(res['success'])
        self.assertIsNotNone(res['report'].safety_analysis['risk_level'])

if __name__ == '__main__':
    unittest.main()
