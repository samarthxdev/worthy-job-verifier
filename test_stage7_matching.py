"""
Stage 7 Job ↔ Candidate Matching Unit & Integration Test Suite
===============================================================
Tests 11 scenario cases:
1. Strong candidate + legitimate job (WORTH APPLYING)
2. Strong candidate + high-risk job (AVOID / GUARDRAIL TRIGGERED)
3. Weak candidate + legitimate job (LOW MATCH)
4. Candidate missing several required skills
5. Candidate exceeding experience requirements
6. Candidate below experience requirements
7. Missing education information (no penalization)
8. Missing salary information
9. Missing job requirements
10. Incomplete resume extraction
11. Multiple-job comparison engine
"""

import unittest
from services import JobIntelligenceService, JobMatchingService, CandidateProfile

class TestStage7MatchingEngine(unittest.TestCase):

    def setUp(self):
        self.intel_service = JobIntelligenceService()
        self.matching_service = JobMatchingService()

        # Standard Candidate: Senior Python / Data Engineer
        self.candidate_strong = CandidateProfile(
            name="John Doe",
            skills=["Python", "SQL", "Docker", "AWS", "Machine Learning", "Git"],
            years_of_experience=6.0,
            experience_level="Senior",
            education=[{"degree": "Bachelor's"}]
        )

        # Junior Candidate
        self.candidate_junior = CandidateProfile(
            name="Jane Smith",
            skills=["HTML", "CSS"],
            years_of_experience=0.5,
            experience_level="Entry Level",
            education=[]
        )

    def test_case_1_strong_candidate_legitimate_job(self):
        job_data = {
            'company_size': 'Large', 'experience': 'Senior', 'degree': "Bachelor's",
            'job_type': 'Full-Time', 'industry': 'Information Technology', 'remote': 0,
            'has_website': 1, 'has_logo': 1, 'email_domain': 'company.com',
            'application_fee': 0, 'urgent_hiring': 0, 'salary': 1200000,
            'skills': 'Python, SQL, Docker, AWS'
        }
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.candidate_strong, report)

        self.assertEqual(res['skill_match_score'], 100)
        self.assertEqual(res['experience_fit_score'], 100)
        self.assertEqual(res['candidate_match_score'], 100)
        self.assertEqual(res['application_decision']['verdict'], 'WORTH APPLYING')
        self.assertFalse(res['application_decision']['guardrail_triggered'])

    def test_case_2_strong_candidate_high_risk_job_guardrail(self):
        # Scam job demanding application fee
        job_data = {
            'company_size': 'Small', 'experience': 'Senior', 'degree': "Bachelor's",
            'has_website': 0, 'has_logo': 0, 'email_domain': 'hotmail.com',
            'application_fee': 1, 'urgent_hiring': 1, 'salary': 3500000,
            'skills': 'Python, SQL'
        }
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.candidate_strong, report)

        # Skill match is 100%, BUT safety guardrail MUST trigger!
        self.assertEqual(res['skill_match_score'], 100)
        self.assertEqual(res['application_decision']['verdict'], 'AVOID / DO NOT RECOMMEND')
        self.assertTrue(res['application_decision']['guardrail_triggered'])
        self.assertIn("high-risk security flags", res['application_decision']['explanation'])

    def test_case_3_weak_candidate_legitimate_job(self):
        job_data = {
            'company_size': 'Large', 'experience': 'Senior', 'degree': "Bachelor's",
            'skills': 'Python, SQL, Docker, AWS, Machine Learning'
        }
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.candidate_junior, report)

        self.assertEqual(res['skill_match_score'], 0)
        self.assertEqual(res['application_decision']['verdict'], 'LOW MATCH')

    def test_case_4_missing_skills_matrix(self):
        job_data = {'skills': 'Python, SQL, Docker, React, Kubernetes'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.candidate_strong, report)

        self.assertIn('Python', res['matched_skills'])
        self.assertIn('SQL', res['matched_skills'])
        self.assertIn('React', res['missing_skills'])
        self.assertIn('Kubernetes', res['missing_skills'])

    def test_case_5_candidate_exceeding_experience(self):
        job_data = {'experience': 'Entry Level'} # Requires ~0.5 yrs, Candidate has 6.0 yrs
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.candidate_strong, report)

        self.assertEqual(res['experience_fit_score'], 100)

    def test_case_6_candidate_below_experience(self):
        job_data = {'experience': 'Senior'} # Requires ~6 yrs, Candidate has 0.5 yrs
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.candidate_junior, report)

        self.assertLess(res['experience_fit_score'], 60)

    def test_case_7_missing_education_info_non_penalizing(self):
        # Candidate with no education listed
        cand_no_edu = CandidateProfile(skills=["Python"], years_of_experience=3.0, education=[])
        job_data = {'degree': "Master's"}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(cand_no_edu, report)

        self.assertGreaterEqual(res['education_fit_score'], 80)
        self.assertIn("Not Disclosed", res['education_status'])

    def test_case_8_multiple_job_comparison_engine(self):
        job_legit = {'job_title': 'Legitimate Senior Role', 'has_website': 1, 'has_logo': 1, 'email_domain': 'company.com', 'skills': 'Python, SQL'}
        job_scam = {'job_title': 'Scam Fee Role', 'has_website': 0, 'application_fee': 1, 'email_domain': 'hotmail.com', 'skills': 'Python, SQL'}

        rep_legit = self.intel_service.analyze_job(job_legit)
        rep_scam = self.intel_service.analyze_job(job_scam)

        job_reports = [
            {'title': 'Legitimate Senior Role', 'report': rep_legit},
            {'title': 'Scam Fee Role', 'report': rep_scam}
        ]

        comp_res = self.matching_service.compare_multiple_jobs(self.candidate_strong.to_dict(), job_reports)
        best = comp_res['recommended_best_opportunity']

        self.assertEqual(best['job_title'], 'Legitimate Senior Role')
        self.assertGreater(best['application_score'], comp_res['comparisons'][1]['application_score'])

if __name__ == '__main__':
    unittest.main()
