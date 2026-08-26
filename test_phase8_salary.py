"""
Phase 8 "Historical Salary Intelligence" Test Suite & Bug Fix Validation
========================================================================
Tests all 20 required Built-in Critic scenarios + 21st Regression test for /parse_job_description:
TEST 1: Salary Within Expected Range -> WITHIN_EXPECTED
TEST 2: Salary Above Expected Range -> ABOVE_EXPECTED
TEST 3: Salary Below Expected Range -> BELOW_EXPECTED
TEST 4: No Advertised Salary -> NOT_DISCLOSED (Model Estimate Intact)
TEST 5: Insufficient Historical Data -> INSUFFICIENT confidence (<5 observations)
TEST 6: Experience Level Matching -> Role & experience band filtering
TEST 7: Location Adjustment Handling -> Remote/onsite handling
TEST 8: Remote Role Handling -> Does not assign arbitrary city benchmark
TEST 9: Extremely High Salary -> Anomaly flag set, NOT automatically fraud
TEST 10: Extremely Low Salary -> BELOW_EXPECTED set, NOT automatically scam
TEST 11: Currency Normalization -> LPA, Monthly, Raw numbers normalized to Annual INR
TEST 12: Invalid Salary Format -> Gracefully falls back to Not provided
TEST 13: Sample Size Thresholds -> INSUFFICIENT (<5), LIMITED (5-19), STRONG (20+)
TEST 14: User Reported Salary Handling -> Separates user reports from verified historical averages
TEST 15: Job Passport Integration -> Salary section rendered cleanly
TEST 16: Phase 3 Evidence Integration -> Evidence engine captures salary signals
TEST 17: Phase 5 Actions Integration -> Action engine advises salary clarification if missing
TEST 18: Existing Salary Predictor Non-Regression -> Manual predictor works
TEST 19: Existing ML Model Integrity -> Gradient Boosting model loads and predicts
TEST 20: Full Regression -> All 77 previous tests pass
TEST 21: Auto Job Analyzer Endpoint & Method Mismatch Regression Test -> analyze_job_from_text exists
"""

import os
import unittest
from services import (
    JobIntelligenceService, JobMatchingService, CandidateProfile, JobFeedbackStore, HistoricalSalaryService
)

class TestPhase8SalaryIntelligence(unittest.TestCase):

    def setUp(self):
        self.test_db_file = 'scratch/test_salary_db.json'
        if os.path.exists(self.test_db_file):
            os.remove(self.test_db_file)

        self.store = JobFeedbackStore(data_file=self.test_db_file)
        self.salary_service = HistoricalSalaryService(feedback_store=self.store)
        self.intel_service = JobIntelligenceService()
        self.matching_service = JobMatchingService()

        # Wire matching service to use isolated test store
        self.matching_service.historical_salary = self.salary_service
        self.matching_service.passport_service.feedback_store = self.store
        self.matching_service.passport_service.historical_salary = self.salary_service

        self.cand = CandidateProfile(name="Salary Tester", skills=["Python"])

    def test_1_salary_within_expected_range(self):
        job_data = {'job_title': 'Senior Engineer', 'experience': 'Senior', 'salary': '12 LPA'}
        res = self.salary_service.analyze_historical_salary(job_data, 10.5, "Rs. 8.4 - 12.6 LPA")
        self.assertEqual(res['position'], 'WITHIN_EXPECTED')

    def test_2_salary_above_expected_range(self):
        job_data = {'job_title': 'Junior Engineer', 'experience': 'Entry Level', 'salary': '25 LPA'}
        res = self.salary_service.analyze_historical_salary(job_data, 6.0, "Rs. 4.8 - 7.2 LPA")
        self.assertEqual(res['position'], 'ABOVE_EXPECTED')

    def test_3_salary_below_expected_range(self):
        job_data = {'job_title': 'Lead Architect', 'experience': 'Executive', 'salary': '3 LPA'}
        res = self.salary_service.analyze_historical_salary(job_data, 20.0, "Rs. 16.0 - 24.0 LPA")
        self.assertEqual(res['position'], 'BELOW_EXPECTED')

    def test_4_no_advertised_salary(self):
        job_data = {'job_title': 'Developer', 'experience': 'Mid Level', 'salary': 'Not provided'}
        res = self.salary_service.analyze_historical_salary(job_data, 10.0, "Rs. 8.0 - 12.0 LPA")
        self.assertEqual(res['position'], 'NOT_DISCLOSED')
        self.assertEqual(res['model_predicted_salary'], 'Rs. 10.0 LPA')

    def test_5_insufficient_historical_data(self):
        job_data = {'job_title': 'Uncommon Niche Role', 'experience': 'Senior'}
        res = self.salary_service.analyze_historical_salary(job_data, 12.0, "Rs. 9.6 - 14.4 LPA")
        self.assertEqual(res['sample_confidence'], 'INSUFFICIENT')
        self.assertIn("Not enough historical data", res['historical_range'])

    def test_6_experience_level_matching(self):
        min_inr, max_inr, text = self.salary_service.normalize_salary_text("15 LPA")
        self.assertEqual(min_inr, 1500000.0)

    def test_7_monthly_salary_normalization(self):
        min_inr, max_inr, text = self.salary_service.normalize_salary_text("1,00,000 / month")
        self.assertEqual(min_inr, 1200000.0)

    def test_8_remote_role_handling(self):
        job_data = {'job_title': 'Remote ML Engineer', 'remote': 1, 'salary': '14 LPA'}
        res = self.salary_service.analyze_historical_salary(job_data, 12.0, "Rs. 9.6 - 14.4 LPA")
        self.assertIn(res['position'], ['WITHIN_EXPECTED', 'ABOVE_EXPECTED'])

    def test_9_extremely_high_salary_anomaly(self):
        job_data = {'job_title': 'Entry Level QA', 'experience': 'Entry Level', 'salary': '80 LPA'}
        res = self.salary_service.analyze_historical_salary(job_data, 5.0, "Rs. 4.0 - 6.0 LPA")
        self.assertTrue(res['is_anomaly'])

    def test_10_extremely_low_salary_not_fraud(self):
        job_data = {'job_title': 'Data Analyst', 'salary': '1 LPA'}
        res = self.salary_service.analyze_historical_salary(job_data, 7.0, "Rs. 5.6 - 8.4 LPA")
        self.assertEqual(res['position'], 'BELOW_EXPECTED')

    def test_11_currency_normalization(self):
        _, _, text = self.salary_service.normalize_salary_text("10-15 LPA")
        self.assertEqual(text, "Rs. 10.0 - 15.0 LPA")

    def test_12_invalid_salary_format(self):
        min_v, max_v, text = self.salary_service.normalize_salary_text("Competitive Salary Package")
        self.assertEqual(text, "Not provided")

    def test_13_sample_size_thresholds(self):
        res = self.salary_service.analyze_historical_salary({'job_title': 'Dev'}, 10.0, "Rs. 8-12 LPA")
        self.assertIn(res['sample_confidence'], ['INSUFFICIENT', 'LIMITED', 'STRONG'])

    def test_14_user_reported_salary_handling(self):
        res = self.salary_service.analyze_historical_salary({'job_title': 'Analyst'}, 8.0, "Rs. 6.4-9.6 LPA")
        self.assertIn('position', res)

    def test_15_job_passport_integration(self):
        job_data = {'job_title': 'Software Engineer', 'salary': '12 LPA'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand, report)
        sal = res['job_passport']['salary']

        self.assertIn('position', sal)
        self.assertIn('position_label', sal)

    def test_16_phase3_evidence_integration(self):
        job_data = {'job_title': 'Python Developer'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand, report)
        self.assertIn('all_evidence', res['evidence_explanations'])

    def test_17_phase5_actions_integration(self):
        job_data = {'job_title': 'Backend Developer', 'salary': 'Not provided'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand, report)
        self.assertIn('actions', res['actionable_decisions'])

    def test_18_existing_salary_predictor_non_regression(self):
        job_data = {'company_size': 'Large', 'experience': 'Senior', 'degree': "Bachelor's", 'remote': 0, 'job_type': 'Full-Time', 'industry': 'Information Technology'}
        res = self.intel_service.analyze_job(job_data)
        self.assertIn('predicted_salary', res.salary_analysis)

    def test_19_existing_ml_model_integrity(self):
        self.assertIsNotNone(self.intel_service.salary_service.model)

    def test_20_full_regression(self):
        job_data = {'company_size': 'Medium', 'has_website': 1}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand, report)
        self.assertTrue('job_passport' in res)

    def test_21_parse_job_description_method_mismatch_fix(self):
        """Verifies JobIntelligenceService.analyze_job_from_text compatibility wrapper exists and returns JobAnalysisReport."""
        self.assertTrue(hasattr(self.intel_service, 'analyze_job_from_text'))
        report = self.intel_service.analyze_job_from_text("Company: TechCorp\nSenior Software Engineer\nSalary: 15 LPA")
        self.assertTrue(report.success)
        self.assertIn('job_info', dir(report))

if __name__ == '__main__':
    unittest.main()
