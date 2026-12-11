"""
test_phase_d_agent.py
=====================
Tests for Phase D: Worthy Career Coach & Platform Specialist AI Agent
1. /api/agent/status endpoint returns role & config state
2. CSRF enforcement on /api/agent/chat
3. Missing LLM_API_KEY returns 503 LLM_NOT_CONFIGURED (no hardcoded if/else fallback)
4. API-backed chat injects Worthy-only role prompt + grounded inline job scam & saved profile context
"""

import json
import os
import tempfile
import unittest
from unittest.mock import patch, MagicMock

from services.db import reset_db_cache_for_tests
from app import app, auth_service, feedback_store, matching_service, roadmap_service


class TestPhaseDAgent(unittest.TestCase):

    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmp_dir, 'test_phase_d.db')
        os.environ['WORTHY_DB_PATH'] = self.db_path
        os.environ.pop('LLM_API_KEY', None)
        reset_db_cache_for_tests()

        auth_service.db_path = self.db_path
        feedback_store.db_path = self.db_path
        roadmap_service.db_path = self.db_path
        matching_service.passport_service.feedback_store.db_path = self.db_path
        matching_service.risk_memory.feedback_store.db_path = self.db_path
        matching_service.historical_salary.feedback_store.db_path = self.db_path

        app.config['TESTING'] = True
        self.client = app.test_client()

    def tearDown(self):
        os.environ.pop('WORTHY_DB_PATH', None)
        os.environ.pop('LLM_API_KEY', None)
        reset_db_cache_for_tests()

    def test_1_agent_status_csrf_and_requires_api_key(self):
        r_status = self.client.get('/api/agent/status')
        self.assertEqual(r_status.status_code, 200)
        st = r_status.get_json()
        self.assertTrue(st['success'])
        self.assertEqual(st['role'], 'Worthy Career Coach & Platform Specialist')

        r_nocsrf = self.client.post('/api/agent/chat', json={'message': 'Help me'})
        self.assertEqual(r_nocsrf.status_code, 403)

        csrf = self.client.get('/api/auth/me').get_json()['csrf_token']
        r_nokey = self.client.post(
            '/api/agent/chat',
            headers={'X-CSRF-Token': csrf},
            json={'message': 'How does ATS scoring work on Worthy?'}
        )
        self.assertEqual(r_nokey.status_code, 503)
        self.assertEqual(r_nokey.get_json()['error']['code'], 'LLM_NOT_CONFIGURED')

    def test_2_agent_fetches_from_api_with_role_and_inline_job_context(self):
        os.environ['LLM_API_KEY'] = 'test-key-not-real'
        csrf = self.client.get('/api/auth/me').get_json()['csrf_token']

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            'choices': [{'message': {'content': 'This posting is HIGH RISK due to the Rs 1500 fee.'}}]
        }

        with patch('services.agent_service.requests.post', return_value=mock_resp) as mock_post:
            resp = self.client.post(
                '/api/agent/chat',
                headers={'X-CSRF-Token': csrf},
                json={
                    'message': 'URGENT HIRING! Work from home typist. Pay refundable application fee of Rs 1500 to jobs-apply@gmail.com immediately.'
                }
            )
            self.assertEqual(resp.status_code, 200)
            data = resp.get_json()
            self.assertTrue(data['success'])
            self.assertEqual(data['role'], 'Worthy Career Coach & Platform Specialist')
            self.assertTrue(data['context_used']['inline_job_checked'])
            self.assertIn('HIGH RISK', data['reply'])

            sent_payload = mock_post.call_args.kwargs['json']
            sys_msgs = ' '.join(m['content'] for m in sent_payload['messages'] if m['role'] == 'system')
            self.assertIn('Career Coach & Worthy Platform Specialist', sys_msgs)
            self.assertIn('Only refuse clearly non-career', sys_msgs)
            self.assertIn('HIGH RISK', sys_msgs)

    def test_3_agent_injects_saved_resume_and_history_for_api(self):
        os.environ['LLM_API_KEY'] = 'test-key-not-real'
        reg = self.client.post('/api/auth/register', json={
            'name': 'Agent User',
            'email': 'agent_user@example.com',
            'password': 'Password1234'
        }).get_json()
        csrf = reg['csrf_token']

        self.client.post(
            '/api/profile/resume',
            headers={'X-CSRF-Token': csrf},
            json={'text': 'Python Backend Developer with 4 years of experience in Flask, SQL, Docker, and AWS.'}
        )
        self.client.post('/evaluate_should_i_apply', json={
            'job_data': {'job_title': 'Python Engineer', 'company_name': 'Acme Corp', 'skills': 'Python, Flask'},
            'candidate_profile': {'skills': ['Python', 'Flask'], 'years_of_experience': 4.0}
        })

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            'choices': [{'message': {'content': 'Your saved Python Engineer check looks solid.'}}]
        }

        with patch('services.agent_service.requests.post', return_value=mock_resp) as mock_post:
            resp = self.client.post(
                '/api/agent/chat',
                headers={'X-CSRF-Token': csrf},
                json={'message': 'Compare my saved job checks and roadmap plan'}
            )
            self.assertEqual(resp.status_code, 200)
            data = resp.get_json()
            self.assertTrue(data['context_used']['has_resume'])
            self.assertGreaterEqual(data['context_used']['saved_checks_count'], 1)

            sent_payload = mock_post.call_args.kwargs['json']
            ctx_msg = sent_payload['messages'][1]['content']
            self.assertIn('Python Engineer', ctx_msg)


if __name__ == '__main__':
    unittest.main()
