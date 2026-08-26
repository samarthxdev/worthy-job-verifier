"""
Stage 5 Salary Intelligence Test Suite
======================================
Verifies:
1. Normal salary range
2. Unusually high salary anomaly
3. Unusually low salary anomaly
4. No disclosed salary
5. Salary range formatting (LPA & exact)
6. Monthly & annual representations
7. Manual salary prediction compatibility
8. Integration with Stage 4 Safety Engine & Risk Engine
"""

import unittest
from services import JobIntelligenceService, NormalizedJob, SalaryPredictionService

class TestStage5SalaryIntelligence(unittest.TestCase):

    def setUp(self):
        self.salary_service = SalaryPredictionService()
        self.intel_service = JobIntelligenceService()

    def test_case_1_normal_salary_within_range(self):
        # 12 LPA advertised for Senior IT role
        data = {
            'company_size': 'Large', 'experience': 'Senior', 'degree': "Bachelor's",
            'job_type': 'Full-Time', 'industry': 'Information Technology', 'remote': 0,
            'salary': 1200000
        }
        job = NormalizedJob.from_dict(data)
        res = self.salary_service.predict_salary(job)

        self.assertTrue(res['success'])
        self.assertTrue(res['salary_disclosed'])
        self.assertEqual(res['currency'], 'INR')
        self.assertIn('LPA', res['point_estimate_lpa'])
        self.assertIn('LPA', res['expected_range_lpa'])
        self.assertFalse(res['is_anomaly'])
        self.assertIn('within the expected market range', res['positioning_statement'])

    def test_case_2_unusually_high_salary_anomaly(self):
        # 35 LPA advertised for Entry Level High School role
        data = {
            'company_size': 'Small', 'experience': 'Entry Level', 'degree': 'High School',
            'job_type': 'Part-Time', 'industry': 'Information Technology', 'remote': 1,
            'salary': 3500000
        }
        job = NormalizedJob.from_dict(data)
        res = self.salary_service.predict_salary(job)

        self.assertTrue(res['is_anomaly'])
        self.assertEqual(res['deviation_tier'], 'SIGNIFICANT_ANOMALY')
        self.assertIn('unrealistically high', res['anomaly_reason'])

    def test_case_3_unusually_low_salary(self):
        # Rs 50,000 annual for Executive role (market ~18 LPA)
        data = {
            'company_size': 'Enterprise', 'experience': 'Executive', 'degree': 'PhD',
            'job_type': 'Full-Time', 'industry': 'Finance', 'remote': 0,
            'salary': 50000
        }
        job = NormalizedJob.from_dict(data)
        res = self.salary_service.predict_salary(job)

        self.assertEqual(res['deviation_tier'], 'BELOW_EXPECTED')
        self.assertIn('below', res['positioning_statement'])

    def test_case_4_no_disclosed_salary(self):
        # Salary not provided / default fallback
        data = {
            'company_size': 'Medium', 'experience': 'Mid Level', 'degree': "Bachelor's",
            'salary': 0
        }
        job = NormalizedJob.from_dict(data)
        res = self.salary_service.predict_salary(job)

        self.assertFalse(res['salary_disclosed'])
        self.assertIsNone(res['advertised_salary_lpa'])
        self.assertIn('Model-estimated; employer salary not disclosed', res['positioning_statement'])

    def test_case_5_monthly_and_annual_representation(self):
        data = {'salary': 1200000}
        job = NormalizedJob.from_dict(data)
        res = self.salary_service.predict_salary(job)

        self.assertIn('/ month', res['monthly_estimated'])
        self.assertEqual(res['monthly_advertised'], 'Rs. 100,000 / month')

    def test_case_6_stage4_safety_engine_integration(self):
        # Verify that Salary Intelligence anomaly triggers Stage 4 Risk Engine flag
        data = {
            'company_size': 'Small', 'experience': 'Entry Level', 'degree': 'High School',
            'has_website': 1, 'has_logo': 1, 'email_domain': 'company.com',
            'application_fee': 0, 'urgent_hiring': 0, 'salary': 3500000
        }
        report = self.intel_service.analyze_job(data)
        sal = report.salary_analysis
        safety = report.safety_analysis

        self.assertTrue(sal['is_anomaly'])
        # Risk engine should register the anomaly red flag
        self.assertTrue(any("salary" in flag.lower() for flag in safety['red_flags']))

if __name__ == '__main__':
    unittest.main()
