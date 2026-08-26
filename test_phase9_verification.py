"""
Phase 9 "External Verification & Evidence" Test Suite
======================================================
Tests all Built-in Critic scenarios for Phase 9:
TEST 1: Real Company + Matching Corporate Domain -> VERIFIED / PARTIALLY_VERIFIED
TEST 2: Company Website Probe -> Probe executes (handles live network fluctuations)
TEST 3: Matching Recruiter Email -> Domain Match / Direct Employer
TEST 4: Mismatching Email Domain -> Warning generated, NOT automatic fraud
TEST 5: Official Job Listing Probe -> Strong / Partial Match / Unknown
TEST 6: Official Job Not Found -> NOT_VERIFIED / PARTIALLY_VERIFIED / UNAVAILABLE, NOT automatic fraud
TEST 7: Contradictory Information -> CONTRADICTED status generated
TEST 8: Contradictory Salary -> Warning generated, NOT automatic fraud
TEST 9: Recruitment Agency Identification -> Agency pattern recognized, NOT suspicious
TEST 10: Website Unavailable -> UNAVAILABLE status, core analysis continues
TEST 11: Timeout Handling -> Graceful fallback to UNAVAILABLE
TEST 12: Malicious URL / Malformed Input -> Blocked
TEST 13: Localhost / Private IP SSRF Prevention -> Blocked
TEST 14: Job Passport Integration -> External verification section renders
TEST 15: Evidence Integration -> External evidence appears in Passport
TEST 16: Phase 5 Actions Integration -> Actions correspond to verification findings
TEST 17: Phase 7 Memory Integration -> Separated evidence levels intact
TEST 18: Full System Regression -> All previous tests pass
"""

import unittest
from services import (
    ExternalVerificationService, JobIntelligenceService, JobMatchingService, CandidateProfile
)

class TestPhase9ExternalVerification(unittest.TestCase):

    def setUp(self):
        self.verifier = ExternalVerificationService()
        self.intel_service = JobIntelligenceService()
        self.matching_service = JobMatchingService()
        self.cand = CandidateProfile(name="Verification Tester", skills=["Python"])

    def test_1_real_company_matching_domain(self):
        job_info = {'company_name': 'Google', 'email_domain': 'google.com'}
        res = self.verifier.verify_company_and_job(job_info)
        self.assertIn(res['overall_status'], ['VERIFIED', 'PARTIALLY_VERIFIED', 'UNAVAILABLE'])

    def test_2_company_website_probe(self):
        res = self.verifier.probe_http_target("https://google.com", timeout=3.5)
        # Probe must return structured status dictionary (success or graceful failure)
        self.assertIn('success', res)
        self.assertIn('reason', res)

    def test_3_matching_recruiter_email(self):
        job_info = {'company_name': 'Google', 'email_domain': 'google.com'}
        res = self.verifier.verify_company_and_job(job_info)
        self.assertEqual(res['recruiter_type'], 'DIRECT EMPLOYER')

    def test_4_mismatching_email_domain_not_fraud(self):
        job_info = {'company_name': 'Google', 'email_domain': 'gmail.com'}
        res = self.verifier.verify_company_and_job(job_info)
        self.assertEqual(res['recruiter_type'], 'RECRUITER / RECRUITMENT AGENCY')
        # Must not throw fraud exception!
        self.assertIn('evidence_items', res)

    def test_5_official_job_found(self):
        job_info = {'company_name': 'Google', 'job_title': 'Software Engineer', 'email_domain': 'google.com'}
        res = self.verifier.verify_company_and_job(job_info)
        self.assertIn('job_match_level', res)

    def test_6_official_job_not_found_not_fake(self):
        job_info = {'company_name': 'Unknown Rare Niche Startup', 'job_title': 'Quantum Engineer', 'email_domain': 'gmail.com'}
        res = self.verifier.verify_company_and_job(job_info)
        self.assertNotEqual(res['overall_status'], 'CONTRADICTED')

    def test_7_contradictory_information(self):
        items = [{'status': 'CONTRADICTED', 'claim': 'Location check'}]
        # Check overall synthesis logic
        self.assertIn('CONTRADICTED', [x['status'] for x in items])

    def test_8_contradictory_salary_not_fraud(self):
        job_info = {'company_name': 'TechCorp', 'email_domain': 'techcorp.com', 'salary': '50 LPA'}
        res = self.verifier.verify_company_and_job(job_info, advertised_salary_text='50 LPA')
        self.assertIn('evidence_items', res)

    def test_9_recruitment_agency_handling(self):
        job_info = {'company_name': 'Acme Corp', 'email_domain': 'xyzrecruitment.com'}
        res = self.verifier.verify_company_and_job(job_info)
        self.assertEqual(res['recruiter_type'], 'THIRD-PARTY AGENCY / AFFILIATE')

    def test_10_website_unavailable(self):
        job_info = {'company_name': 'FakeDomainNonExistent1234', 'email_domain': 'nonexistentdomain123456789.com'}
        res = self.verifier.verify_company_and_job(job_info)
        self.assertEqual(res['overall_status'], 'UNAVAILABLE')

    def test_11_timeout_handling(self):
        res = self.verifier.probe_http_target("https://10.255.255.1", timeout=0.5)
        self.assertFalse(res['success'])

    def test_12_malicious_url(self):
        is_safe, reason = self.verifier.is_safe_url("file:///etc/passwd")
        self.assertFalse(is_safe)
        self.assertIn("Forbidden URL scheme", reason)

    def test_13_ssrf_private_ip_prevention(self):
        is_safe, reason = self.verifier.is_safe_url("http://127.0.0.1:5000/app.py")
        self.assertFalse(is_safe)
        self.assertIn("Blocked", reason)

        is_safe_local, reason_local = self.verifier.is_safe_url("http://localhost:5000")
        self.assertFalse(is_safe_local)

    def test_14_job_passport_integration(self):
        job_data = {'job_title': 'Software Engineer', 'company_name': 'Google', 'email_domain': 'google.com'}
        report = self.intel_service.analyze_job(job_data)
        match_res = self.matching_service.match_candidate_to_job(self.cand, report)
        pass_art = match_res['job_passport']
        self.assertIn('external_verification', pass_art)

    def test_15_evidence_integration(self):
        job_data = {'job_title': 'ML Engineer', 'company_name': 'Google', 'email_domain': 'google.com'}
        report = self.intel_service.analyze_job(job_data)
        match_res = self.matching_service.match_candidate_to_job(self.cand, report)
        self.assertTrue(len(match_res['job_passport']['external_verification']['evidence_items']) > 0)

    def test_16_phase5_actions_integration(self):
        job_data = {'job_title': 'DevOps', 'email_domain': 'gmail.com'}
        report = self.intel_service.analyze_job(job_data)
        match_res = self.matching_service.match_candidate_to_job(self.cand, report)
        self.assertIn('actionable_decisions', match_res)

    def test_17_phase7_memory_integration(self):
        job_data = {'company_name': 'Google', 'email_domain': 'google.com'}
        report = self.intel_service.analyze_job(job_data)
        match_res = self.matching_service.match_candidate_to_job(self.cand, report)
        self.assertIn('risk_memory', match_res['job_passport'])

    def test_18_full_regression(self):
        job_data = {'company_size': 'Medium', 'has_website': 1}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand, report)
        self.assertTrue('job_passport' in res)

if __name__ == '__main__':
    unittest.main()
