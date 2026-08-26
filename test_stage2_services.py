"""
Stage 2 Services Unit & Integration Tests
=========================================
Verifies that individual services and JobIntelligenceService orchestrator
produce consistent predictions matching Stage 1 validated models.
"""

import unittest
import numpy as np
from services import (
    NormalizedJob, JobIntelligenceService, SalaryPredictionService,
    FraudDetectionService, RuleEngineService, CompanyTrustService
)

class TestStage2Services(unittest.TestCase):

    def setUp(self):
        self.intel_service = JobIntelligenceService()
        self.sample_genuine = {
            'company_size': 'Medium',
            'experience': 'Entry Level',
            'degree': "Bachelor's",
            'job_type': 'Full-Time',
            'industry': 'Information Technology',
            'remote': 0,
            'has_website': 1,
            'has_logo': 1,
            'email_domain': 'company.com',
            'application_fee': 0,
            'urgent_hiring': 0,
            'salary': 500000,
            'skills': 'Python, SQL'
        }

        self.sample_fake = {
            'company_size': 'Small',
            'experience': 'Entry Level',
            'degree': "High School",
            'job_type': 'Part-Time',
            'industry': 'Information Technology',
            'remote': 1,
            'has_website': 0,
            'has_logo': 0,
            'email_domain': 'jobs-apply.com',
            'application_fee': 1,
            'urgent_hiring': 1,
            'salary': 3500000, # Extreme salary anomaly
            'skills': 'Typing'
        }

    def test_job_schema_normalization(self):
        job = NormalizedJob.from_dict(self.sample_genuine)
        vec = job.to_feature_vector()
        self.assertEqual(vec.shape, (1, 11))
        self.assertEqual(job.company_size, 'Medium')
        self.assertEqual(job.remote, 0)

    def test_salary_prediction_service(self):
        job = NormalizedJob.from_dict(self.sample_genuine)
        res = self.intel_service.salary_service.predict_salary(job)
        self.assertTrue(res['success'])
        self.assertIn('Rs.', res['predicted_salary'])
        self.assertGreater(res['raw_salary'], 0)
        self.assertFalse(res['is_anomaly'])

    def test_fraud_detection_service(self):
        job_gen = NormalizedJob.from_dict(self.sample_genuine)
        res_gen = self.intel_service.fraud_service.detect_fraud(job_gen)
        self.assertTrue(res_gen['success'])
        self.assertFalse(res_gen['is_fake'])

        job_fake = NormalizedJob.from_dict(self.sample_fake)
        res_fake = self.intel_service.fraud_service.detect_fraud(job_fake)
        self.assertTrue(res_fake['success'])
        self.assertTrue(res_fake['is_fake'])

    def test_rule_engine(self):
        job_fake = NormalizedJob.from_dict(self.sample_fake)
        rule_res = self.intel_service.rule_engine.evaluate_rules(job_fake)
        self.assertEqual(rule_res['risk_level'], 'HIGH RISK')
        self.assertTrue(rule_res['has_critical_flag'])
        self.assertGreater(rule_res['deductions'], 50)

    def test_company_trust_service(self):
        job_gen = NormalizedJob.from_dict(self.sample_genuine)
        trust_gen = self.intel_service.trust_service.calculate_trust_score(job_gen)
        self.assertEqual(trust_gen['trust_score'], 100)

        job_fake = NormalizedJob.from_dict(self.sample_fake)
        trust_fake = self.intel_service.trust_service.calculate_trust_score(job_fake)
        self.assertEqual(trust_fake['trust_score'], 0)

    def test_unified_job_intelligence_orchestrator(self):
        report = self.intel_service.analyze_job(self.sample_fake)
        self.assertTrue(report.success)
        self.assertTrue(report.safety_analysis['is_fake'])
        self.assertEqual(report.safety_analysis['risk_level'], 'HIGH RISK')
        self.assertEqual(report.trust_analysis['trust_score'], 0)
        self.assertTrue(report.salary_analysis['is_anomaly'])

if __name__ == '__main__':
    unittest.main()
