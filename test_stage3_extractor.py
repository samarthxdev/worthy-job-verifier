"""
Stage 3 Extractor Engine Unit & Integration Test Suite
======================================================
Tests parser extraction against multiple job description formats:
1. Well-structured job description
2. Short/sparse description
3. Missing salary / missing experience
4. Different salary formats (LPA, monthly, INR)
5. Security signals (fee, urgent, email)
"""

import unittest
from services.extractor import JobDescriptionParser
from services.intelligence_service import JobIntelligenceService

class TestStage3Extractor(unittest.TestCase):

    def setUp(self):
        self.parser = JobDescriptionParser()
        self.intel_service = JobIntelligenceService()

        # Format 1: Well-structured enterprise posting
        self.desc_structured = """
        Senior Software Engineer - Full Time
        Company: TechCorp Innovations
        Location: Bangalore (Onsite)
        Experience: 5+ years of experience in backend development.
        Salary: Rs. 12-16 LPA
        Education: B.Tech / Master's degree in Computer Science required.
        Skills required: Python, SQL, Docker, AWS, React.
        Contact: hr@techcorp.com
        Visit our website: www.techcorp.com
        """

        # Format 2: Short / Sparse posting
        self.desc_sparse = """
        Data Analyst needed. Junior role. Contact john@gmail.com.
        """

        # Format 3: Scam listing with fee & urgent pressure
        self.desc_scam = """
        URGENT HIRING! Work from home typist!
        No experience needed, 12th pass eligible.
        Earn Rs 50,000 per month!
        Refundable application fee of Rs 1000 required before interview.
        Send resume to jobs-apply@hotmail.com immediately.
        """

    def test_structured_extraction(self):
        res = self.parser.parse(self.desc_structured)
        ext = res['extracted_fields']
        status = res['fields_status']

        self.assertEqual(ext['experience'], 'Senior')
        self.assertEqual(ext['degree'], "Master's")
        self.assertEqual(ext['salary'], 1600000.0)
        self.assertEqual(ext['email_domain'], 'techcorp.com')
        self.assertEqual(ext['application_fee'], 0)
        self.assertIn('Python', ext['skills'])

        self.assertEqual(status['salary'], 'CONFIDENT')
        self.assertEqual(status['experience'], 'CONFIDENT')

    def test_sparse_extraction(self):
        res = self.parser.parse(self.desc_sparse)
        ext = res['extracted_fields']
        status = res['fields_status']

        self.assertEqual(ext['email_domain'], 'gmail.com')
        self.assertEqual(status['email_domain'], 'CONFIDENT')
        self.assertEqual(status['salary'], 'MISSING')
        self.assertEqual(ext['salary'], 500000.0) # Fallback

    def test_scam_extraction_and_pipeline_integration(self):
        res = self.intel_service.analyze_job_text(self.desc_scam)
        self.assertTrue(res['success'])

        ext = res['extracted_fields']
        self.assertEqual(ext['application_fee'], 1)
        self.assertEqual(ext['urgent_hiring'], 1)
        self.assertEqual(ext['remote'], 1)
        self.assertEqual(ext['email_domain'], 'hotmail.com')
        self.assertEqual(ext['salary'], 600000.0) # 50k/mo * 12

        report = res['report']
        self.assertTrue(report.safety_analysis['is_fake'])
        self.assertEqual(report.safety_analysis['risk_level'], 'HIGH RISK')
        self.assertGreater(len(report.safety_analysis['red_flags']), 2)

if __name__ == '__main__':
    unittest.main()
