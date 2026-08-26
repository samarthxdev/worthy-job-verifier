"""
Phase 6 "Real-World Outcome Feedback" Test Suite
================================================
Tests all 15 required Built-in Critic scenarios:
TEST 1: Prediction Snapshot Persistence -> Snapshot is stored on analysis.
TEST 2: Application Status Recording -> 'APPLIED' status recorded.
TEST 3: Timeline Update -> Applied -> Interview progression recorded.
TEST 4: Timeline Update -> Interview -> Offer progression recorded.
TEST 5: Timeline Update -> Applied -> Rejected progression recorded.
TEST 6: Didn't Apply Recording -> No scam/rejection inference made.
TEST 7: User-Reported Suspicious -> Stored as USER_REPORTED_SUSPICIOUS, NOT confirmed scam.
TEST 8: Analysis Feedback -> Rating/comments stored separately from outcome.
TEST 9: No Feedback -> Absence of feedback produces no negative inference.
TEST 10: Multi-Job Separation -> Outcomes associated strictly with correct passport_id.
TEST 11: Re-Analysis Data Integrity -> Re-analyzing same job preserves existing snapshot.
TEST 12: Disk Persistence -> Persisted records survive store reload.
TEST 13: Non-existent Passport Handling -> Returns clean error response.
TEST 14: Job Passport Compatibility -> Outcome field present in passport.
TEST 15: Existing Pipeline Non-Regression -> All previous stages pass.
"""

import os
import time
import unittest
from services import (
    JobIntelligenceService, JobMatchingService, CandidateProfile, JobFeedbackStore
)

class TestPhase6OutcomeFeedback(unittest.TestCase):

    def setUp(self):
        self.test_db_file = 'scratch/test_outcomes.json'
        if os.path.exists(self.test_db_file):
            os.remove(self.test_db_file)

        self.store = JobFeedbackStore(data_file=self.test_db_file)
        self.intel_service = JobIntelligenceService()
        self.matching_service = JobMatchingService()

        # Wire matching service passport to use test store
        self.matching_service.passport_service.feedback_store = self.store

        self.cand = CandidateProfile(
            name="Bob Senior",
            skills=["Python", "SQL"],
            years_of_experience=5.0,
            experience_level="Senior"
        )

    def test_1_prediction_snapshot_persisted(self):
        job_data = {'job_title': 'AI Engineer', 'company_size': 'Large', 'has_website': 1}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand, report)
        pass_id = res['job_passport']['metadata']['passport_id']

        rec = self.store.get_record(pass_id)
        self.assertIsNotNone(rec)
        self.assertEqual(rec['prediction_snapshot']['verdict'], res['application_decision']['verdict'])

    def test_2_application_status_recording(self):
        job_data = {'job_title': 'Backend Dev'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand, report)
        pass_id = res['job_passport']['metadata']['passport_id']

        out_res = self.store.record_outcome(passport_id=pass_id, application_status='APPLIED')
        self.assertTrue(out_res['success'])
        self.assertEqual(out_res['record']['outcome']['application_status'], 'APPLIED')

    def test_3_timeline_update_applied_to_interview(self):
        job_data = {'job_title': 'Frontend Dev'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand, report)
        pass_id = res['job_passport']['metadata']['passport_id']

        self.store.record_outcome(passport_id=pass_id, application_status='APPLIED')
        self.store.record_outcome(passport_id=pass_id, recruitment_status='INTERVIEW')

        rec = self.store.get_record(pass_id)
        timeline = rec['outcome']['timeline']
        self.assertEqual(len(timeline), 2)
        self.assertEqual(timeline[0]['status'], 'APPLIED')
        self.assertEqual(timeline[1]['status'], 'INTERVIEW')

    def test_4_timeline_update_interview_to_offer(self):
        job_data = {'job_title': 'Lead Data Scientist'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand, report)
        pass_id = res['job_passport']['metadata']['passport_id']

        self.store.record_outcome(passport_id=pass_id, recruitment_status='INTERVIEW')
        self.store.record_outcome(passport_id=pass_id, recruitment_status='OFFER')

        rec = self.store.get_record(pass_id)
        self.assertEqual(rec['outcome']['recruitment_status'], 'OFFER')

    def test_5_timeline_update_applied_to_rejected(self):
        job_data = {'job_title': 'DevOps Engineer'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand, report)
        pass_id = res['job_passport']['metadata']['passport_id']

        self.store.record_outcome(passport_id=pass_id, application_status='APPLIED')
        self.store.record_outcome(passport_id=pass_id, recruitment_status='REJECTED')

        rec = self.store.get_record(pass_id)
        self.assertEqual(rec['outcome']['recruitment_status'], 'REJECTED')

    def test_6_didnt_apply_no_false_inference(self):
        job_data = {'job_title': 'Cloud Architect'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand, report)
        pass_id = res['job_passport']['metadata']['passport_id']

        self.store.record_outcome(passport_id=pass_id, application_status='DIDNT_APPLY')
        rec = self.store.get_record(pass_id)

        self.assertIn('🟢 WORTH APPLYING', rec['prediction_snapshot']['verdict'])

    def test_7_user_reported_suspicious_not_ground_truth(self):
        job_data = {'job_title': 'Junior Analyst'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand, report)
        pass_id = res['job_passport']['metadata']['passport_id']

        self.store.record_outcome(passport_id=pass_id, safety_reported='SUSPICIOUS')
        rec = self.store.get_record(pass_id)

        self.assertEqual(rec['outcome']['safety_reported'], 'USER_REPORTED_SUSPICIOUS')

    def test_8_analysis_feedback_stored_separately(self):
        job_data = {'job_title': 'QA Engineer'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand, report)
        pass_id = res['job_passport']['metadata']['passport_id']

        fb_res = self.store.record_analysis_feedback(
            passport_id=pass_id, useful=True, inaccurate_areas=['salary_estimate'], comments="Good model"
        )
        self.assertTrue(fb_res['success'])

        rec = self.store.get_record(pass_id)
        self.assertEqual(rec['analysis_feedback']['comments'], "Good model")

    def test_9_no_feedback_no_negative_inference(self):
        job_data = {'job_title': 'Mobile Developer'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand, report)
        pass_id = res['job_passport']['metadata']['passport_id']

        rec = self.store.get_record(pass_id)
        self.assertEqual(rec['outcome']['application_status'], 'NOT_REPORTED')

    def test_10_multi_job_separation(self):
        j1 = self.intel_service.analyze_job({'job_title': 'Job A'})
        r1 = self.matching_service.match_candidate_to_job(self.cand, j1)
        id1 = r1['job_passport']['metadata']['passport_id']
        self.store.record_outcome(passport_id=id1, application_status='APPLIED')

        time.sleep(1.1)  # Ensure unique passport_id timestamp

        j2 = self.intel_service.analyze_job({'job_title': 'Job B'})
        r2 = self.matching_service.match_candidate_to_job(self.cand, j2)
        id2 = r2['job_passport']['metadata']['passport_id']
        self.store.record_outcome(passport_id=id2, application_status='DIDNT_APPLY')

        self.assertNotEqual(id1, id2)
        self.assertEqual(self.store.get_record(id1)['outcome']['application_status'], 'APPLIED')
        self.assertEqual(self.store.get_record(id2)['outcome']['application_status'], 'DIDNT_APPLY')

    def test_11_reanalysis_data_integrity(self):
        job_data = {'job_title': 'Security Engineer'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand, report)
        pass_id = res['job_passport']['metadata']['passport_id']

        self.store.record_outcome(passport_id=pass_id, application_status='APPLIED')

        # Re-save prediction snapshot
        self.store.save_prediction_snapshot(
            passport_id=pass_id, job_identity={'job_title': 'Security Engineer'},
            decision_report=res['application_decision'], matrix_data=res['risk_fit_matrix'],
            safety_info=report.safety_analysis, salary_info=report.salary_analysis, match_result=res
        )

        # Outcome timeline preserved!
        self.assertEqual(self.store.get_record(pass_id)['outcome']['application_status'], 'APPLIED')

    def test_12_disk_persistence_survives_reload(self):
        job_data = {'job_title': 'System Administrator'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand, report)
        pass_id = res['job_passport']['metadata']['passport_id']

        self.store.record_outcome(passport_id=pass_id, application_status='APPLIED')

        # Create new store instance loading same file
        new_store = JobFeedbackStore(data_file=self.test_db_file)
        self.assertEqual(new_store.get_record(pass_id)['outcome']['application_status'], 'APPLIED')

    def test_13_non_existent_passport(self):
        res = self.store.record_outcome(passport_id='NON-EXISTENT', application_status='APPLIED')
        self.assertFalse(res['success'])

    def test_14_job_passport_compatibility(self):
        job_data = {'job_title': 'Full Stack Engineer'}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand, report)

        self.assertIn('real_world_outcome', res['job_passport'])

    def test_15_pipeline_non_regression(self):
        job_data = {'company_size': 'Large', 'has_website': 1}
        report = self.intel_service.analyze_job(job_data)
        res = self.matching_service.match_candidate_to_job(self.cand, report)

        self.assertTrue('job_passport' in res)
        self.assertTrue('risk_fit_matrix' in res)
        self.assertTrue('evidence_explanations' in res)

if __name__ == '__main__':
    unittest.main()
