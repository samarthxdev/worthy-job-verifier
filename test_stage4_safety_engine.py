"""
Stage 4 Unified Safety Engine Unit & Integration Test Suite
============================================================
Tests 7 distinct risk scenarios:
1. Normal legitimate job
2. Job with application fee (CRITICAL)
3. Job with suspicious email domain
4. Job with unrealistic salary (Anomaly)
5. Job with multiple red flags
6. Job with missing company information
7. Job with incomplete extracted data
"""

import unittest
from services import JobIntelligenceService, NormalizedJob

class TestStage4SafetyEngine(unittest.TestCase):

    def setUp(self):
        self.intel_service = JobIntelligenceService()

    def test_case_1_normal_legitimate_job(self):
        data = {
            'company_size': 'Large',
            'experience': 'Senior',
            'degree': "Bachelor's",
            'job_type': 'Full-Time',
            'industry': 'Information Technology',
            'remote': 0,
            'has_website': 1,
            'has_logo': 1,
            'email_domain': 'company.com',
            'application_fee': 0,
            'urgent_hiring': 0,
            'salary': 1200000
        }
        report = self.intel_service.analyze_job(data)
        safety = report.safety_analysis
        self.assertEqual(safety['risk_level'], 'LOW RISK')
        self.assertLess(safety['risk_score'], 30)

    def test_case_2_job_with_application_fee(self):
        data = {
            'has_website': 1, 'has_logo': 1, 'email_domain': 'company.com',
            'application_fee': 1, 'urgent_hiring': 0, 'salary': 500000
        }
        report = self.intel_service.analyze_job(data)
        safety = report.safety_analysis
        self.assertEqual(safety['risk_level'], 'HIGH RISK')
        self.assertTrue(report.rule_analysis['has_critical_flag'])

    def test_case_3_job_with_suspicious_email(self):
        data = {
            'has_website': 1, 'has_logo': 1, 'email_domain': 'jobs-apply.com',
            'application_fee': 0, 'urgent_hiring': 0, 'salary': 500000
        }
        report = self.intel_service.analyze_job(data)
        safety = report.safety_analysis
        self.assertIn("jobs-apply.com", str(safety['red_flags']))

    def test_case_4_unrealistic_salary_anomaly(self):
        data = {
            'company_size': 'Small', 'experience': 'Entry Level', 'degree': 'High School',
            'has_website': 1, 'has_logo': 1, 'email_domain': 'company.com',
            'application_fee': 0, 'urgent_hiring': 0, 'salary': 3500000 # Advertised 35 Lakhs vs ~3 Lakhs market
        }
        report = self.intel_service.analyze_job(data)
        sal = report.salary_analysis
        self.assertTrue(sal['is_anomaly'])
        self.assertIsNotNone(sal['anomaly_reason'])

    def test_case_5_multiple_red_flags(self):
        data = {
            'has_website': 0, 'has_logo': 0, 'email_domain': 'hotmail.com',
            'application_fee': 1, 'urgent_hiring': 1, 'salary': 4000000
        }
        report = self.intel_service.analyze_job(data)
        safety = report.safety_analysis
        trust = report.trust_analysis
        self.assertEqual(safety['risk_level'], 'HIGH RISK')
        self.assertEqual(trust['trust_score'], 0)
        self.assertGreater(len(safety['red_flags']), 3)

    def test_case_6_missing_company_info(self):
        data = {
            'has_website': 0, 'has_logo': 0, 'email_domain': 'gmail.com'
        }
        report = self.intel_service.analyze_job(data)
        trust = report.trust_analysis
        self.assertEqual(trust['verification_status'], 'UNABLE TO VERIFY')

    def test_case_7_incomplete_extracted_data(self):
        data = {'job_title': 'Typist'}
        report = self.intel_service.analyze_job(data)
        self.assertTrue(report.success)
        self.assertIsNotNone(report.safety_analysis['risk_level'])

if __name__ == '__main__':
    unittest.main()
