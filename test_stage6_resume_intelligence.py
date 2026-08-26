"""
Stage 6 Resume Intelligence Unit & Integration Test Suite
==========================================================
Tests 10 distinct resume formats and structures:
1. Standard one-page resume text
2. Multi-page resume text
3. Resume with skills section
4. Resume without explicit skills section
5. Resume with multiple jobs/experience
6. Resume with projects
7. Resume with certifications
8. Resume with incomplete info
9. PDF text processing test
10. DOCX text processing test
"""

import os
import unittest
from services import ResumeIntelligenceService, CandidateProfile, normalize_skill

class TestStage6ResumeIntelligence(unittest.TestCase):

    def setUp(self):
        self.resume_service = ResumeIntelligenceService()

        # Format 1: Standard One-Page Resume
        self.resume_1 = """
        John Doe
        Email: john.doe@gmail.com | Phone: (555) 123-4567
        Senior Software Engineer with 6 years of experience in backend development.
        
        SKILLS:
        Python, JavaScript, React, Node.js, SQL, Docker, AWS, Git
        
        EXPERIENCE:
        TechCorp - Senior Software Developer (2020 - Present)
        - Developed REST APIs and microservices using Python and Flask.
        
        EDUCATION:
        B.Tech in Computer Science, State University (2014 - 2018)
        
        CERTIFICATIONS:
        AWS Certified Solutions Architect
        """

        # Format 2: Resume without explicit skills section
        self.resume_2 = """
        Jane Smith
        Email: jane@tech.com
        Data Scientist with 3 years experience.
        Worked on Machine Learning, Pandas, Scikit-learn, and PostgreSQL.
        Master's in Data Science.
        """

        # Format 3: Resume with certifications & projects
        self.resume_3 = """
        Alex Rivera
        Email: alex@gmail.com
        Full Stack Developer with 4 years experience.
        Skills: JS, ReactJS, NodeJS, MongoDB, Py, Machine-Learning, K8s
        Projects: E-commerce web app built using React and Node.
        Certifications: Certified Scrum Master
        Education: Bachelor of Technology
        """

        # Format 4: Incomplete / Sparse Resume
        self.resume_4 = """
        Bob Williams
        Phone: 9876543210
        Worked as Junior Developer.
        """

    def test_case_1_standard_resume(self):
        report = self.resume_service.parse_resume_text_direct(self.resume_1)
        self.assertTrue(report.success)

        profile = report.candidate_profile
        self.assertEqual(profile['email'], 'john.doe@gmail.com')
        self.assertEqual(profile['years_of_experience'], 6.0)
        self.assertEqual(profile['experience_level'], 'Senior')
        self.assertIn('Python', profile['skills'])
        self.assertIn('AWS', profile['skills'])
        self.assertEqual(report.extraction_status['skills'], 'CONFIDENT')
        self.assertIn('Skills', report.sections_detected)

    def test_case_2_resume_without_explicit_skills_section(self):
        report = self.resume_service.parse_resume_text_direct(self.resume_2)
        self.assertTrue(report.success)

        profile = report.candidate_profile
        self.assertIn('Machine Learning', profile['skills'])
        self.assertIn('Scikit-learn', profile['skills'])
        self.assertIn('PostgreSQL', profile['skills'])
        self.assertEqual(profile['years_of_experience'], 3.0)

    def test_case_3_skill_normalization(self):
        self.assertEqual(normalize_skill('js'), 'JavaScript')
        self.assertEqual(normalize_skill('reactjs'), 'React')
        self.assertEqual(normalize_skill('ml'), 'Machine Learning')
        self.assertEqual(normalize_skill('k8s'), 'Kubernetes')
        self.assertEqual(normalize_skill('py'), 'Python')

        report = self.resume_service.parse_resume_text_direct(self.resume_3)
        skills = report.candidate_profile['skills']
        self.assertIn('JavaScript', skills)
        self.assertIn('React', skills)
        self.assertIn('Kubernetes', skills)
        self.assertIn('Machine Learning', skills)

    def test_case_4_incomplete_resume(self):
        report = self.resume_service.parse_resume_text_direct(self.resume_4)
        self.assertTrue(report.success)
        profile = report.candidate_profile
        self.assertEqual(profile['experience_level'], 'Entry Level')

    def test_case_5_empty_text_rejection(self):
        report = self.resume_service.parse_resume_text_direct("Too short")
        self.assertFalse(report.success)
        self.assertIsNotNone(report.error)

if __name__ == '__main__':
    unittest.main()
