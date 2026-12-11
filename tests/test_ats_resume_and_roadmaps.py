"""
test_phase_c_features.py
========================
Tests for Phase C:
1. ATS Score Checker (/api/ats/score)
2. ATS Resume Maker (/api/resume/build)
3. ATS Resume Export PDF & DOCX (/api/resume/export)
4. Job Roadmaps & Skill-Gap Resources (/api/roadmaps, /api/roadmaps/<slug>)
"""

import io
import os
import tempfile
import unittest
import pymupdf
from services.db import reset_db_cache_for_tests
from app import app, auth_service, roadmap_service


class TestPhaseCFeatures(unittest.TestCase):

    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmp_dir, 'test_phase_c.db')
        os.environ['WORTHY_DB_PATH'] = self.db_path
        reset_db_cache_for_tests()
        auth_service.db_path = self.db_path
        roadmap_service.db_path = self.db_path

        app.config['TESTING'] = True
        self.client = app.test_client()

    def tearDown(self):
        os.environ.pop('WORTHY_DB_PATH', None)
        reset_db_cache_for_tests()

    def _make_pdf_bytes(self, text: str) -> io.BytesIO:
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((40, 50), text)
        buf = io.BytesIO(doc.tobytes())
        buf.seek(0)
        return buf

    def test_1_ats_score_pdf_only_with_target_jd(self):
        resume = (
            "Samarth Singh\nsamarth@example.com | +91-9876543210\n"
            "SUMMARY\nBackend Engineer with 4 years of experience building scalable REST APIs.\n"
            "SKILLS\nPython, Flask, SQL, PostgreSQL, Git\n"
            "EXPERIENCE\n- Built Flask microservices reducing API latency by 35%.\n"
            "- Designed PostgreSQL schemas for 100,000+ users.\n- Deployed containerized services.\n"
            "EDUCATION\nB.Tech Computer Science\nPROJECTS\n- Worthy Job Intelligence Platform\n"
        )
        jd = "Looking for a Backend Engineer with Python, Flask, SQL, Docker, and AWS."

        resp = self.client.post(
            '/api/ats/score',
            data={'file': (self._make_pdf_bytes(resume), 'resume.pdf'), 'job_description': jd},
            content_type='multipart/form-data'
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data['success'])
        self.assertGreaterEqual(data['ats_score'], 60)
        self.assertIn('Python', data['matched_keywords'])
        self.assertIn('Docker', data['missing_keywords'])
        self.assertIn('AWS', data['missing_keywords'])

    def test_2_ats_score_rejects_text_and_non_pdf(self):
        r_json = self.client.post('/api/ats/score', json={'resume_text': 'Some long resume text here'})
        self.assertEqual(r_json.status_code, 400)
        self.assertEqual(r_json.get_json()['error']['code'], 'PDF_REQUIRED')

        r_txt = self.client.post(
            '/api/ats/score',
            data={'file': (io.BytesIO(b'Some resume text'), 'resume.txt')},
            content_type='multipart/form-data'
        )
        self.assertEqual(r_txt.status_code, 400)
        self.assertFalse(r_txt.get_json()['success'])

    def test_3_resume_build_and_export_pdf_docx(self):
        payload = {
            'name': 'Priya Sharma',
            'target_role': 'Backend Python Developer',
            'email': 'priya@example.com',
            'phone': '9876543210',
            'summary': 'Backend engineer with 3 years experience in Python and Flask.',
            'skills': 'Python, Flask, SQL, Docker, Git',
            'experience': 'Built REST APIs serving 50,000+ daily requests.\nOptimized SQL queries by 40%.',
            'projects': 'Created automated ATS resume scorer.',
            'education': 'B.Tech in Computer Science'
        }
        r_build = self.client.post('/api/resume/build', json=payload)
        self.assertEqual(r_build.status_code, 200)
        d_build = r_build.get_json()
        self.assertTrue(d_build['success'])
        self.assertIn('SKILLS', d_build['resume_text'])
        self.assertGreaterEqual(d_build['ats_report']['ats_score'], 65)

        r_pdf = self.client.post('/api/resume/export', json={**payload, 'format': 'pdf'})
        self.assertEqual(r_pdf.status_code, 200)
        self.assertEqual(r_pdf.mimetype, 'application/pdf')
        self.assertTrue(r_pdf.data.startswith(b'%PDF-'))

        r_docx = self.client.post('/api/resume/export', json={**payload, 'format': 'docx'})
        self.assertEqual(r_docx.status_code, 200)
        self.assertTrue(r_docx.data.startswith(b'PK'))

    def test_4_roadmaps_list_and_skill_gap_matching(self):
        r_list = self.client.get('/api/roadmaps')
        self.assertEqual(r_list.status_code, 200)
        roadmaps = r_list.get_json()['roadmaps']
        self.assertGreaterEqual(len(roadmaps), 4)

        r_detail = self.client.post('/api/roadmaps/backend-python', json={
            'skills': ['Python', 'SQL', 'Flask', 'Git']
        })
        self.assertEqual(r_detail.status_code, 200)
        rm = r_detail.get_json()['roadmap']
        self.assertEqual(rm['slug'], 'backend-python')
        self.assertGreater(rm['readiness_pct'], 0)
        self.assertIn('Python', rm['completed_skills'])
        self.assertIn('Docker', rm['missing_skills'])

        r_404 = self.client.get('/api/roadmaps/nonexistent-role')
        self.assertEqual(r_404.status_code, 404)

    def test_5_roadmap_interactive_nodes_and_progress_persistence(self):
        # Register user
        reg = self.client.post('/api/auth/register', json={
            'name': 'Roadmap Tester',
            'email': 'roadmap_tester@example.com',
            'password': 'Password1234'
        }).get_json()
        csrf = reg['csrf_token']

        # Save node progress
        r_prog = self.client.post(
            '/api/roadmaps/backend-python/progress',
            headers={'X-CSRF-Token': csrf},
            json={'node_id': 'bp-docker', 'status': 'in_progress'}
        )
        self.assertEqual(r_prog.status_code, 200)
        self.assertEqual(r_prog.get_json()['status'], 'in_progress')

        # Fetch roadmap and verify saved node status is reflected
        r_rm = self.client.get('/api/roadmaps/backend-python')
        self.assertEqual(r_rm.status_code, 200)
        rm = r_rm.get_json()['roadmap']
        all_nodes = [nd for st in rm['stages'] for nd in st['nodes']]
        docker_node = next(nd for nd in all_nodes if nd['id'] == 'bp-docker')
        self.assertEqual(docker_node['status'], 'in_progress')
        self.assertIn('subtopics', docker_node)
        self.assertTrue(len(docker_node['resources']) > 0)

    def test_6_roadmap_levels_and_new_quick_tools(self):
        r_exp = self.client.post('/api/roadmaps/backend-python', json={
            'skills': ['Python'],
            'level': 'experienced'
        })
        self.assertEqual(r_exp.status_code, 200)
        rm = r_exp.get_json()['roadmap']
        self.assertEqual(rm['level'], 'experienced')
        self.assertIn('System Design', str(rm))

        r_offer = self.client.post('/api/tools/offer-audit', json={
            'text': 'Congratulations! You are selected. Pay refundable application fee of Rs 1500 to jobs-apply@gmail.com immediately.'
        })
        self.assertEqual(r_offer.status_code, 200)
        self.assertEqual(r_offer.get_json()['risk_level'], 'HIGH RISK')

        r_ctc = self.client.post('/api/tools/ctc-breakdown', json={'ctc_lpa': 12, 'variable_pct': 10})
        self.assertEqual(r_ctc.status_code, 200)
        self.assertGreater(r_ctc.get_json()['monthly_in_hand'], 50000)

        r_prep = self.client.post('/api/tools/interview-prep', json={
            'role_slug': 'backend-python',
            'level': 'beginner',
            'skills': ['Python']
        })
        self.assertEqual(r_prep.status_code, 200)
        self.assertEqual(len(r_prep.get_json()['questions']), 3)


if __name__ == '__main__':
    unittest.main()
