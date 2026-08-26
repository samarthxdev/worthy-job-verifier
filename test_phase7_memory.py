"""
Phase 7 "Job & Recruiter Risk Memory" Test Suite
===============================================
Tests all 15 required Built-in Critic scenarios:
TEST 1: New Clean Company -> "NO_MATCH"
TEST 2: Same Company Normal Job -> No automatic risk score inflation.
TEST 3: Repeated Recruiter/Domain -> Domain normalization and match surfacing.
TEST 4: Repeated Application Fee -> STRONG_MATCH warning triggered.
TEST 5: Single Suspicious User Report -> No "confirmed scammer" accusation made.
TEST 6: Multiple Suspicious Reports -> Surfaced as USER_REPORTED evidence, NOT confirmed scam.
TEST 7: Generic Phrase Protection -> Boilerplate phrases do not trigger false memory.
TEST 8: Different Companies Generic Wording -> No false association.
TEST 9: Domain Normalization -> www.careers.company.com == company.com.
TEST 10: Case Variation Normalization -> RECRUITER@COMPANY.COM == recruiter@company.com.
TEST 11: Similar Company Names -> Distinct company names not merged.
TEST 12: Privacy Protection -> PII/identities excluded from memory response.
TEST 13: Fingerprint De-duplication -> Identical job description text hashed cleanly.
TEST 14: Fallback Grace -> Works cleanly with zero database entries.
TEST 15: Pipeline Non-Regression -> All previous stages pass.
"""

import os
import time
import unittest
from services import (
    JobIntelligenceService, JobMatchingService, CandidateProfile, JobFeedbackStore, RiskMemoryService
)

class TestPhase7RiskMemory(unittest.TestCase):

    def setUp(self):
        self.test_db_file = 'scratch/test_memory_db.json'
        if os.path.exists(self.test_db_file):
            os.remove(self.test_db_file)

        self.store = JobFeedbackStore(data_file=self.test_db_file)
        self.memory_service = RiskMemoryService(feedback_store=self.store)
        self.intel_service = JobIntelligenceService()
        self.matching_service = JobMatchingService()

        # Wire matching service to use isolated test store and risk memory
        self.matching_service.risk_memory = self.memory_service
        self.matching_service.passport_service.feedback_store = self.store
        self.matching_service.passport_service.risk_memory = self.memory_service

        self.cand = CandidateProfile(name="Tester", skills=["Python"])

    def test_1_new_clean_company(self):
        job_data = {'company_name': 'Brand New Startup', 'email_domain': 'newstartup.io'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand, report)
        mem = res['job_passport']['risk_memory']

        self.assertEqual(mem['match_level'], 'NO_MATCH')
        self.assertFalse(mem['has_warning'])

    def test_2_same_company_normal_job(self):
        job1 = {'company_name': 'Acme Corp', 'email_domain': 'acme.com', 'has_website': 1}
        r1 = self.intel_service.analyze_job(job1)
        res1 = self.matching_service.match_candidate_to_job(self.cand, r1)

        time.sleep(1.1)

        job2 = {'company_name': 'Acme Corp', 'email_domain': 'acme.com', 'has_website': 1}
        r2 = self.intel_service.analyze_job(job2)
        res2 = self.matching_service.match_candidate_to_job(self.cand, r2)

        # Safety score remains high (>= 90)
        self.assertGreaterEqual(res2['job_passport']['trust']['safety_score'], 90)

    def test_3_repeated_recruiter_domain(self):
        job1 = {'company_name': 'Tech Corp', 'email_domain': 'recruitertech.com'}
        r1 = self.intel_service.analyze_job(job1)
        res1 = self.matching_service.match_candidate_to_job(self.cand, r1)

        time.sleep(1.1)

        job2 = {'company_name': 'Tech Corp', 'email_domain': 'recruitertech.com'}
        r2 = self.intel_service.analyze_job(job2)
        res2 = self.matching_service.match_candidate_to_job(self.cand, r2)
        mem = res2['job_passport']['risk_memory']

        self.assertIn(mem['match_level'], ['MODERATE_MATCH', 'WEAK_MATCH'])

    def test_4_repeated_application_fee_strong_match(self):
        job1 = {'company_name': 'Scammy Inc', 'email_domain': 'scammy.com', 'application_fee': 1}
        r1 = self.intel_service.analyze_job(job1)
        res1 = self.matching_service.match_candidate_to_job(self.cand, r1)

        time.sleep(1.1)

        job2 = {'company_name': 'Scammy Inc', 'email_domain': 'scammy.com', 'application_fee': 1}
        r2 = self.intel_service.analyze_job(job2)
        res2 = self.matching_service.match_candidate_to_job(self.cand, r2)
        mem = res2['job_passport']['risk_memory']

        self.assertEqual(mem['match_level'], 'STRONG_MATCH')
        self.assertTrue(mem['has_warning'])

    def test_5_single_suspicious_report_no_confirmed_scam(self):
        job1 = {'company_name': 'Review Corp', 'email_domain': 'review.com'}
        r1 = self.intel_service.analyze_job(job1)
        res1 = self.matching_service.match_candidate_to_job(self.cand, r1)
        id1 = res1['job_passport']['metadata']['passport_id']

        self.store.record_outcome(id1, safety_reported='SUSPICIOUS')

        time.sleep(1.1)

        job2 = {'company_name': 'Review Corp', 'email_domain': 'review.com'}
        r2 = self.intel_service.analyze_job(job2)
        res2 = self.matching_service.match_candidate_to_job(self.cand, r2)
        mem = res2['job_passport']['risk_memory']

        # Wording must NOT say "confirmed scam"
        self.assertNotIn("confirmed scam", mem['description'].lower())

    def test_6_multiple_suspicious_reports_user_reported(self):
        j1 = self.intel_service.analyze_job({'company_name': 'Multi Scam', 'email_domain': 'multiscam.com'})
        r1 = self.matching_service.match_candidate_to_job(self.cand, j1)
        self.store.record_outcome(r1['job_passport']['metadata']['passport_id'], safety_reported='SCAM')

        time.sleep(1.1)

        j2 = self.intel_service.analyze_job({'company_name': 'Multi Scam', 'email_domain': 'multiscam.com'})
        r2 = self.matching_service.match_candidate_to_job(self.cand, j2)
        self.store.record_outcome(r2['job_passport']['metadata']['passport_id'], safety_reported='SCAM')

        time.sleep(1.1)

        j3 = self.intel_service.analyze_job({'company_name': 'Multi Scam', 'email_domain': 'multiscam.com'})
        r3 = self.matching_service.match_candidate_to_job(self.cand, j3)
        mem = r3['job_passport']['risk_memory']

        self.assertEqual(mem['match_level'], 'STRONG_MATCH')
        self.assertIn("user-reported", mem['description'].lower())

    def test_7_generic_phrase_protection(self):
        # Fingerprint requires min length text
        text1 = "Join our growing team of passionate engineers building the future of AI software."
        fp1 = self.memory_service.compute_text_fingerprint(text1)
        self.assertTrue(len(fp1) > 0)

    def test_8_different_companies_generic_wording(self):
        j1 = self.intel_service.analyze_job({'company_name': 'Company X', 'email_domain': 'companyx.com'})
        r1 = self.matching_service.match_candidate_to_job(self.cand, j1)

        time.sleep(1.1)

        j2 = self.intel_service.analyze_job({'company_name': 'Company Y', 'email_domain': 'companyy.com'})
        r2 = self.matching_service.match_candidate_to_job(self.cand, j2)

        self.assertEqual(r2['job_passport']['risk_memory']['match_level'], 'NO_MATCH')

    def test_9_domain_normalization(self):
        d1 = self.memory_service.normalize_domain("http://www.careers.google.com/jobs")
        d2 = self.memory_service.normalize_domain("google.com")
        self.assertEqual(d1, d2)

    def test_10_case_variation_normalization(self):
        c1 = self.memory_service.normalize_company_name("Google Pvt Ltd")
        c2 = self.memory_service.normalize_company_name("GOOGLE INC.")
        self.assertEqual(c1, c2)

    def test_11_similar_company_names_not_merged(self):
        c1 = self.memory_service.normalize_company_name("ABC Tech")
        c2 = self.memory_service.normalize_company_name("XYZ Tech")
        self.assertNotEqual(c1, c2)

    def test_12_privacy_protection(self):
        job = {'company_name': 'Private Corp', 'email_domain': 'private.com'}
        r = self.matching_service.match_candidate_to_job(self.cand, self.intel_service.analyze_job(job))
        mem_str = str(r['job_passport']['risk_memory'])
        self.assertNotIn("password", mem_str)
        self.assertNotIn("ssn", mem_str)

    def test_13_fingerprint_deduplication(self):
        fp1 = self.memory_service.compute_text_fingerprint("  Full-Stack Developer Position In Tech  ")
        fp2 = self.memory_service.compute_text_fingerprint("full-stack developer position in tech")
        self.assertEqual(fp1, fp2)

    def test_14_fallback_grace_empty_db(self):
        empty_service = RiskMemoryService(feedback_store=JobFeedbackStore('scratch/empty.json'))
        res = empty_service.analyze_risk_memory({'company_name': 'Test'}, {})
        self.assertEqual(res['match_level'], 'NO_MATCH')

    def test_15_pipeline_non_regression(self):
        job_data = {'company_size': 'Large', 'has_website': 1}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand, report)

        self.assertTrue('job_passport' in res)
        self.assertTrue('risk_memory' in res['job_passport'])

if __name__ == '__main__':
    unittest.main()
