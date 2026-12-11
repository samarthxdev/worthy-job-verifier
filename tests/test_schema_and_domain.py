"""
test_loop2_regression.py
========================
Worthy Phase 1, Loop 2 Regression Test Suite.
Validates:
1. Exact categorical transformations matching label_encoders.pkl (COMPANY_SIZES, EXPERIENCE_LEVELS, DEGREES, JOB_TYPES, INDUSTRIES, EMAIL_DOMAINS).
2. Elimination of inverted/scrambled categorical encodings and safe handling of unseen values.
3. Proper Email Domain classification (KNOWN_SUSPICIOUS, FREE_PROVIDER, VERIFIED_CORPORATE, UNKNOWN_UNVERIFIED, MISSING).
4. Prevention of silent mutation of unknown/suspicious domains into company.com.
5. Explicit salary disclosure handling distinguishing ₹5 LPA, ₹3 LPA, ₹12 LPA, and undisclosed/missing/invalid salaries.
"""

import os
import pickle
import unittest
import numpy as np
from services.job_schema import (
    NormalizedJob,
    COMPANY_SIZES, EXPERIENCE_LEVELS, DEGREES, JOB_TYPES, INDUSTRIES, EMAIL_DOMAINS,
    FREE_EMAILS, KNOWN_SUSPICIOUS_DOMAINS, KNOWN_CORPORATE_DOMAINS, classify_email_domain,
    FEATURE_COLUMNS
)
from services.intelligence_service import JobIntelligenceService
from services.salary_service import SalaryPredictionService
from services.rule_engine import RuleEngineService
from services.trust_service import CompanyTrustService

class TestLoop2Regression(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        with open("label_encoders.pkl", "rb") as f:
            cls.encoders = pickle.load(f)
        cls.intel = JobIntelligenceService()
        cls.salary_svc = SalaryPredictionService()
        cls.rule_svc = RuleEngineService()
        cls.trust_svc = CompanyTrustService()

    # ==========================================================================
    # TASK 1: CATEGORICAL ENCODING REPAIR
    # ==========================================================================

    def test_task1_company_size_exact_match(self):
        le = self.encoders['Company_Size']
        expected = {cls: idx for idx, cls in enumerate(le.classes_)}
        self.assertEqual(COMPANY_SIZES, expected)
        # Verify specific classes
        self.assertEqual(COMPANY_SIZES['Enterprise'], 0)
        self.assertEqual(COMPANY_SIZES['Large'], 1)
        self.assertEqual(COMPANY_SIZES['Medium'], 2)
        self.assertEqual(COMPANY_SIZES['Small'], 3)

    def test_task1_experience_levels_exact_match(self):
        le = self.encoders['Experience']
        expected = {cls: idx for idx, cls in enumerate(le.classes_)}
        self.assertEqual(EXPERIENCE_LEVELS, expected)
        self.assertEqual(EXPERIENCE_LEVELS['Entry Level'], 0)
        self.assertEqual(EXPERIENCE_LEVELS['Executive'], 1)
        self.assertEqual(EXPERIENCE_LEVELS['Internship'], 2)
        self.assertEqual(EXPERIENCE_LEVELS['Mid Level'], 3)
        self.assertEqual(EXPERIENCE_LEVELS['Senior'], 4)

    def test_task1_degrees_exact_match(self):
        le = self.encoders['Degree']
        expected = {cls: idx for idx, cls in enumerate(le.classes_)}
        self.assertEqual(DEGREES, expected)
        self.assertEqual(DEGREES["Bachelor's"], 0)
        self.assertEqual(DEGREES['Diploma'], 1)
        self.assertEqual(DEGREES['High School'], 2)
        self.assertEqual(DEGREES["Master's"], 3)
        self.assertEqual(DEGREES['PhD'], 4)

    def test_task1_job_types_exact_match(self):
        le = self.encoders['Job_Type']
        expected = {cls: idx for idx, cls in enumerate(le.classes_)}
        self.assertEqual(JOB_TYPES, expected)
        self.assertEqual(JOB_TYPES['Contract'], 0)
        self.assertEqual(JOB_TYPES['Freelance'], 1)
        self.assertEqual(JOB_TYPES['Full-Time'], 2)
        self.assertEqual(JOB_TYPES['Internship'], 3)
        self.assertEqual(JOB_TYPES['Part-Time'], 4)

    def test_task1_industries_exact_match(self):
        le = self.encoders['Industry']
        expected = {cls: idx for idx, cls in enumerate(le.classes_)}
        self.assertEqual(INDUSTRIES, expected)
        # All 10 original industries present
        self.assertEqual(len(INDUSTRIES), 10)
        self.assertIn('Automotive', INDUSTRIES)
        self.assertIn('Consulting', INDUSTRIES)
        self.assertIn('Media', INDUSTRIES)
        self.assertIn('Telecommunications', INDUSTRIES)
        self.assertEqual(INDUSTRIES['Information Technology'], 5)

    def test_task1_email_domains_exact_match(self):
        le = self.encoders['Email_Domain']
        expected = {cls: idx for idx, cls in enumerate(le.classes_)}
        self.assertEqual(EMAIL_DOMAINS, expected)
        self.assertEqual(len(EMAIL_DOMAINS), 10)
        self.assertEqual(EMAIL_DOMAINS['company.com'], 0)
        self.assertEqual(EMAIL_DOMAINS['gmail.com'], 1)
        self.assertEqual(EMAIL_DOMAINS['hire-now.net'], 2)
        self.assertEqual(EMAIL_DOMAINS['jobs-apply.com'], 6)
        self.assertEqual(EMAIL_DOMAINS['yahoo.com'], 9)

    def test_task1_unseen_categorical_graceful_handling(self):
        # Create job with unsupported/unseen categories
        job = NormalizedJob(
            company_size="Startup",       # unseen
            experience="Principal",       # unseen
            degree="Associate",           # unseen
            job_type="Gig",               # unseen
            industry="Aerospace",         # unseen
            email_domain="custom-corp.org" # unseen
        )
        # Feature vector generation must succeed and output 11 numeric features
        vec = job.to_feature_vector()
        self.assertEqual(vec.shape, (1, 11))
        self.assertTrue(np.issubdtype(vec.dtype, np.integer) or np.issubdtype(vec.dtype, np.floating))

        # Model prediction must succeed without throwing KeyError or ValueError
        pred_sal = self.salary_svc.predict_salary(job)
        self.assertTrue(pred_sal['success'])

        fraud_rep = self.intel.fraud_service.detect_fraud(job)
        self.assertTrue(fraud_rep['success'])

    def test_task1_alias_normalization(self):
        # Test that aliases map to canonical forms without data loss
        job = NormalizedJob(
            company_size="mid-sized",
            experience="mid-level",
            degree="bachelors",
            job_type="full time",
            industry="finance & banking"
        )
        self.assertEqual(job.company_size, "Medium")
        self.assertEqual(job.experience, "Mid Level")
        self.assertEqual(job.degree, "Bachelor's")
        self.assertEqual(job.job_type, "Full-Time")
        self.assertEqual(job.industry, "Finance")

    # ==========================================================================
    # TASK 2: EMAIL DOMAIN REPAIR
    # ==========================================================================

    def test_task2_jobs_apply_com_not_overwritten(self):
        job = NormalizedJob.from_dict({'email_domain': 'jobs-apply.com'})
        # Must retain original domain
        self.assertEqual(job.email_domain, 'jobs-apply.com')
        self.assertNotEqual(job.email_domain, 'company.com')

        # Must be classified as KNOWN_SUSPICIOUS
        self.assertEqual(classify_email_domain(job.email_domain), 'KNOWN_SUSPICIOUS')

        # Must produce CRITICAL / red flag in rule engine
        rule_res = self.rule_svc.evaluate_rules(job)
        flag_codes = [f['code'] for f in rule_res['risk_flags']]
        self.assertIn('SUSPICIOUS_EMAIL_DOMAIN', flag_codes)
        self.assertIn('jobs-apply.com', str(rule_res['risk_flags']))

    def test_task2_hire_now_net_classified_suspicious(self):
        job = NormalizedJob.from_dict({'email_domain': 'hire-now.net'})
        self.assertEqual(job.email_domain, 'hire-now.net')
        self.assertEqual(classify_email_domain(job.email_domain), 'KNOWN_SUSPICIOUS')

        rule_res = self.rule_svc.evaluate_rules(job)
        self.assertIn('hire-now.net', str(rule_res['risk_flags']))

    def test_task2_gmail_classified_free_provider(self):
        job = NormalizedJob.from_dict({'email_domain': 'gmail.com'})
        self.assertEqual(job.email_domain, 'gmail.com')
        self.assertEqual(classify_email_domain(job.email_domain), 'FREE_PROVIDER')

        rule_res = self.rule_svc.evaluate_rules(job)
        flag_codes = [f['code'] for f in rule_res['risk_flags']]
        self.assertIn('PUBLIC_EMAIL_DOMAIN', flag_codes)

    def test_task2_company_com_verified_corporate(self):
        job = NormalizedJob.from_dict({'email_domain': 'company.com'})
        self.assertEqual(job.email_domain, 'company.com')
        self.assertEqual(classify_email_domain(job.email_domain), 'VERIFIED_CORPORATE')

        rule_res = self.rule_svc.evaluate_rules(job)
        self.assertIn('company.com', str(rule_res['positive_signals']))

    def test_task2_unknown_domain_not_granted_corporate_trust(self):
        job = NormalizedJob.from_dict({'email_domain': 'unknown-startup-xyz.biz'})
        self.assertEqual(job.email_domain, 'unknown-startup-xyz.biz')
        self.assertEqual(classify_email_domain(job.email_domain), 'UNKNOWN_UNVERIFIED')

        # Must NOT appear as verified corporate signal
        rule_res = self.rule_svc.evaluate_rules(job)
        self.assertNotIn('Official corporate email domain confirmed', str(rule_res['positive_signals']))

        # Trust score must be penalized for unverified status
        trust_res = self.trust_svc.calculate_trust_score(job)
        self.assertEqual(trust_res['verification_status'], 'UNVERIFIED')
        self.assertIn('Unverified email domain', str(trust_res['negative_signals']))

    def test_task2_missing_or_empty_domain(self):
        job1 = NormalizedJob.from_dict({'email_domain': ''})
        self.assertEqual(classify_email_domain(job1.email_domain), 'MISSING')

        job2 = NormalizedJob.from_dict({'email_domain': None})
        self.assertEqual(classify_email_domain(job2.email_domain), 'MISSING')

        trust_res = self.trust_svc.calculate_trust_score(job1)
        self.assertIn('No contact email domain provided', str(trust_res['negative_signals']))

    # ==========================================================================
    # TASK 3: SALARY DISCLOSURE REPAIR
    # ==========================================================================

    def test_task3_five_lpa_advertised_salary_preserved(self):
        # Crucial test: 500,000 INR was previously overwritten as undisclosed
        job = NormalizedJob.from_dict({'salary': 500000.0, 'salary_disclosed': True})
        self.assertTrue(job.salary_disclosed)
        self.assertEqual(job.salary, 500000.0)

        res = self.salary_svc.predict_salary(job)
        self.assertTrue(res['salary_disclosed'])
        self.assertEqual(res['advertised_salary_lpa'], 'Rs. 5.0 LPA')
        self.assertEqual(res['advertised_salary_raw'], 500000.0)
        self.assertEqual(res['monthly_advertised'], 'Rs. 41,667 / month')
        self.assertIn('Advertised salary (Rs. 5.0 LPA)', res['positioning_statement'])

    def test_task3_three_lpa_advertised_salary(self):
        job = NormalizedJob.from_dict({'salary': 300000.0})
        self.assertTrue(job.salary_disclosed)
        self.assertEqual(job.salary, 300000.0)

        res = self.salary_svc.predict_salary(job)
        self.assertTrue(res['salary_disclosed'])
        self.assertEqual(res['advertised_salary_lpa'], 'Rs. 3.0 LPA')
        self.assertEqual(res['monthly_advertised'], 'Rs. 25,000 / month')

    def test_task3_twelve_lpa_advertised_salary(self):
        job = NormalizedJob.from_dict({'salary': 1200000.0})
        self.assertTrue(job.salary_disclosed)
        self.assertEqual(job.salary, 1200000.0)

        res = self.salary_svc.predict_salary(job)
        self.assertTrue(res['salary_disclosed'])
        self.assertEqual(res['advertised_salary_lpa'], 'Rs. 12.0 LPA')
        self.assertEqual(res['monthly_advertised'], 'Rs. 100,000 / month')

    def test_task3_missing_salary_does_not_fabricate(self):
        job = NormalizedJob.from_dict({})
        self.assertFalse(job.salary_disclosed)
        self.assertIsNone(job.salary)

        res = self.salary_svc.predict_salary(job)
        self.assertFalse(res['salary_disclosed'])
        self.assertIsNone(res['advertised_salary_lpa'])
        self.assertIsNone(res['advertised_salary_raw'])
        self.assertEqual(res['monthly_advertised'], 'Not Disclosed')
        self.assertIn('employer salary not disclosed', res['positioning_statement'])
        self.assertIn('Rs.', res['predicted_salary'])  # Prediction intact

    def test_task3_zero_or_negative_salary(self):
        job_zero = NormalizedJob.from_dict({'salary': 0})
        self.assertFalse(job_zero.salary_disclosed)
        res_zero = self.salary_svc.predict_salary(job_zero)
        self.assertFalse(res_zero['salary_disclosed'])
        self.assertIsNone(res_zero['advertised_salary_lpa'])

        job_neg = NormalizedJob.from_dict({'salary': -1000})
        self.assertFalse(job_neg.salary_disclosed)
        res_neg = self.salary_svc.predict_salary(job_neg)
        self.assertFalse(res_neg['salary_disclosed'])
        self.assertIsNone(res_neg['advertised_salary_lpa'])

    def test_task3_salary_range_fields(self):
        job = NormalizedJob.from_dict({
            'salary': 1200000,
            'salary_min': 1000000,
            'salary_max': 1400000
        })
        self.assertEqual(job.salary_min, 1000000)
        self.assertEqual(job.salary_max, 1400000)

    def test_task3_monthly_and_annual_consistency(self):
        job = NormalizedJob.from_dict({'salary': 1200000})
        res = self.salary_svc.predict_salary(job)
        self.assertIn('/ month', res['monthly_estimated'])
        self.assertIn('/ month', res['monthly_advertised'])

if __name__ == '__main__':
    unittest.main()
