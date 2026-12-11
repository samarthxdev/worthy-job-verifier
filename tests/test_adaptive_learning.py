import os
import tempfile
import unittest
import warnings

from app import app
from services.adaptive_learning_service import AdaptiveLearningService
from services.db import reset_db_cache_for_tests
from services.job_schema import NormalizedJob


class TestAdaptiveLearningAndUpgrades(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix='.db', delete=False)
        self.tmp.close()
        os.environ['WORTHY_DB_PATH'] = self.tmp.name
        reset_db_cache_for_tests()
        app.config['TESTING'] = True
        self.client = app.test_client()

    def tearDown(self):
        os.environ.pop('WORTHY_DB_PATH', None)
        reset_db_cache_for_tests()
        try:
            os.unlink(self.tmp.name)
        except OSError:
            pass

    def test_1_fraud_and_salary_calibration_learns_from_user_outcomes(self):
        svc = AdaptiveLearningService(db_path=self.tmp.name)
        job = NormalizedJob.from_dict({
            'job_title': 'Python Backend Engineer',
            'company_name': 'Acme Cloud Labs',
            'email_domain': 'acmecloud.io',
            'industry': 'Information Technology',
            'experience': 'Mid-Senior Level',
            'job_type': 'Full-Time',
        })
        base_prob = 20.0
        base_sal = 800000.0  # 8 LPA

        before = svc.calibrate_fraud(job, base_prob)
        self.assertEqual(before['sample_count'], 0)
        self.assertEqual(before['calibrated_prob'], base_prob)

        passport = {
            'job_identity': {
                'company_name': 'Acme Cloud Labs',
                'email_domain': 'acmecloud.io',
                'industry': 'Information Technology',
                'experience': 'Mid-Senior Level',
                'job_type': 'Full-Time',
            },
            'prediction_snapshot': {
                'expected_salary_range': 'Rs. 6.4 LPA - Rs. 9.6 LPA',
            },
        }
        for _ in range(4):
            res = svc.learn_from_passport(
                passport,
                is_scam_label=True,
                actual_salary_lpa=14.0,
                feedback_accurate=False,
            )
            self.assertTrue(res['updated'])

        after_fraud = svc.calibrate_fraud(job, base_prob)
        self.assertGreater(after_fraud['calibrated_prob'], base_prob)
        self.assertGreater(after_fraud['sample_count'], 0)
        self.assertTrue(any('acmecloud.io' in e for e in after_fraud['evidence']))

        after_sal = svc.calibrate_salary(job, base_sal)
        self.assertGreater(after_sal['calibrated_inr'], base_sal)
        self.assertGreater(after_sal['delta_lpa'], 0)

        stats = svc.get_learning_stats()
        self.assertGreaterEqual(stats['outcomes_learned'], 8)
        self.assertEqual(stats['accuracy_votes'], 4)

    def test_2_learning_stats_endpoint_and_zero_sklearn_warnings(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            resp = self.client.post('/evaluate_should_i_apply', json={
                'job_data': {'job_title': 'Senior Python Developer', 'company_name': 'Stripe', 'email_domain': 'stripe.com', 'skills': 'Python, Flask, PostgreSQL, Docker'},
                'candidate_profile': {'skills': ['Python', 'Flask', 'PostgreSQL', 'Docker'], 'years_of_experience': 4.0, 'experience_level': 'Mid Level'},
            })
            self.assertEqual(resp.status_code, 200)
            sklearn_feature_warnings = [
                w for w in caught
                if 'does not have valid feature names' in str(w.message)
            ]
            self.assertEqual(sklearn_feature_warnings, [])

        st_resp = self.client.get('/api/learning/stats')
        self.assertEqual(st_resp.status_code, 200)
        st_data = st_resp.get_json()
        self.assertTrue(st_data['success'])
        self.assertIn('storage', st_data['learning'])
        self.assertEqual(st_data['learning']['storage']['active_backend'], 'sqlite')


if __name__ == '__main__':
    unittest.main()
