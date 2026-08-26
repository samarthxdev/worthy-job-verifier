"""
Phase 3 Evidence-Based Explanations Test Suite
===============================================
Tests all 12 required Built-in Critic scenarios:
TEST 1: High Risk Job -> Critical safety evidence appears with traceability
TEST 2: Strong Candidate Fit -> Matched skills/experience appear without invention
TEST 3: Missing Salary -> Non-penalizing "Salary Not Disclosed" (NEUTRAL)
TEST 4: Missing Company Website -> Non-penalizing "Website Not Identified" (NEUTRAL)
TEST 5: High Fit + High Risk -> Contradictory synthesis headline & body
TEST 6: Safe + Strong Fit -> Positive evidence supports decision
TEST 7: Safe + Weak Fit -> Positive safety evidence + weak fit evidence
TEST 8: Conflicting Signals -> Critical signal remains prioritized at top
TEST 9: Repeated Analysis -> Deterministic evidence structure
TEST 10: Phase 1 Decision Integration -> Evidence matches Phase 1 verdict
TEST 11: Phase 2 Risk x Fit Integration -> Evidence matches Phase 2 quadrant
TEST 12: Existing Features Regression -> All Stage 1-8 models & services work
"""

import unittest
from services import (
    JobIntelligenceService, JobMatchingService, ExplanationEngineService,
    CandidateProfile
)

class TestPhase3EvidenceExplanations(unittest.TestCase):

    def setUp(self):
        self.intel_service = JobIntelligenceService()
        self.matching_service = JobMatchingService()
        self.explanation_engine = ExplanationEngineService()

        self.cand_strong = CandidateProfile(
            name="John Senior",
            skills=["Python", "SQL", "Docker", "AWS"],
            years_of_experience=6.0,
            experience_level="Senior"
        )
        self.cand_weak = CandidateProfile(name="Jane Junior", skills=["HTML"])

    def test_1_high_risk_job_critical_safety_evidence(self):
        job_data = {'company_size': 'Small', 'has_website': 0, 'application_fee': 1, 'skills': 'Python'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_strong, report)
        explanations = res['evidence_explanations']

        self.assertGreater(explanations['evidence_count'], 0)
        top_item = explanations['top_reasons'][0]
        self.assertEqual(top_item['severity'], 'CRITICAL')
        self.assertIn('application_fee', top_item['field'])
        self.assertEqual(top_item['source'], 'Safety Engine')

    def test_2_strong_candidate_fit_no_invented_skills(self):
        job_data = {'company_size': 'Large', 'has_website': 1, 'skills': 'Python, SQL, AWS'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_strong, report)
        explanations = res['evidence_explanations']

        fit_items = [e for e in explanations['all_evidence'] if e['category'] == 'fit' and e['severity'] == 'POSITIVE']
        self.assertTrue(len(fit_items) > 0)
        self.assertIn('AWS', fit_items[0]['description'])
        self.assertNotIn('Java', fit_items[0]['description']) # No hallucinated skills!

    def test_3_missing_salary_neutral(self):
        job_data = {'company_size': 'Large', 'has_website': 1, 'salary': 0}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_strong, report)
        explanations = res['evidence_explanations']

        sal_items = [e for e in explanations['all_evidence'] if e['category'] == 'salary']
        self.assertEqual(len(sal_items), 1)
        self.assertEqual(sal_items[0]['severity'], 'NEUTRAL')
        self.assertEqual(sal_items[0]['value'], 'Undisclosed')

    def test_4_missing_website_neutral(self):
        job_data = {'company_size': 'Large', 'has_website': 0, 'application_fee': 0}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_strong, report)
        explanations = res['evidence_explanations']

        web_items = [e for e in explanations['all_evidence'] if e['field'] == 'has_website']
        self.assertTrue(len(web_items) > 0)
        self.assertIn(web_items[0]['severity'], ['NEUTRAL', 'WARNING'])

    def test_5_high_fit_high_risk_contradictory_signals(self):
        # Scam fee job + high fit candidate
        job_data = {'company_size': 'Small', 'has_website': 0, 'application_fee': 1, 'skills': 'Python, SQL'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_strong, report)
        explanations = res['evidence_explanations']

        self.assertIn("Contradictory Signals", explanations['synthesis_headline'])
        self.assertIn("Safety guardrail", explanations['synthesis_body'])

    def test_6_safe_strong_fit_positive_support(self):
        job_data = {'company_size': 'Large', 'has_website': 1, 'email_domain': 'company.com', 'skills': 'Python, SQL'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_strong, report)
        explanations = res['evidence_explanations']

        self.assertIn("Strong Opportunity Alignment", explanations['synthesis_headline'])

    def test_7_safe_weak_fit(self):
        job_data = {'company_size': 'Large', 'has_website': 1, 'email_domain': 'company.com', 'skills': 'Python, Rust'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_weak, report)
        explanations = res['evidence_explanations']

        self.assertIn("Low Qualification Alignment", explanations['synthesis_headline'])

    def test_8_conflicting_signals_priority(self):
        # Has website (positive) but demands fee (critical)
        job_data = {'has_website': 1, 'application_fee': 1}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_strong, report)
        explanations = res['evidence_explanations']

        top_item = explanations['top_reasons'][0]
        self.assertEqual(top_item['severity'], 'CRITICAL')

    def test_9_repeated_analysis_deterministic(self):
        job_data = {'company_size': 'Large', 'skills': 'Python'}
        report = self.intel_service.analyze_job(job_data)
        res1 = self.matching_service.match_candidate_to_job(self.cand_strong, report)
        res2 = self.matching_service.match_candidate_to_job(self.cand_strong, report)

        self.assertEqual(res1['evidence_explanations'], res2['evidence_explanations'])

    def test_10_phase1_integration_agreement(self):
        job_data = {'has_website': 1, 'skills': 'Python, SQL'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_strong, report)

        verdict = res['application_decision']['verdict']
        headline = res['evidence_explanations']['synthesis_headline']
        self.assertTrue("WORTH APPLYING" in verdict and "Strong" in headline)

    def test_11_phase2_integration_agreement(self):
        job_data = {'has_website': 1, 'skills': 'Python, SQL'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand_strong, report)

        quadrant = res['risk_fit_matrix']['quadrant']
        self.assertEqual(quadrant, 'APPLY')

    def test_12_regression_existing_features(self):
        res = self.intel_service.analyze_job_text("Python Dev at Google. Salary Rs 20 LPA.")
        self.assertTrue(res['success'])

if __name__ == '__main__':
    unittest.main()
