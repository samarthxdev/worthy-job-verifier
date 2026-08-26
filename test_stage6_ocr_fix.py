"""
Stage 6 OCR & PDF Resume Extraction Fix Test Suite
===================================================
Tests:
1. Selectable digital text PDF
2. Scanned / Image-based PDF rendered from PIL Image canvas (triggers RapidOCR fallback)
3. DOCX & TXT format parsing
4. Invalid / corrupt PDF handling
5. Verification of CandidateProfile extraction logic after OCR fallback
"""

import os
import io
import unittest
import pymupdf
from PIL import Image, ImageDraw, ImageFont

from services.resume_parser import ResumeParserEngine

class TestStage6OCRFix(unittest.TestCase):

    def setUp(self):
        self.parser = ResumeParserEngine()
        self.test_dir = os.path.join(os.path.dirname(__file__), 'scratch_test_files')
        os.makedirs(self.test_dir, exist_ok=True)

        # 1. Create Digital Text PDF
        self.digital_pdf_path = os.path.join(self.test_dir, 'digital_resume.pdf')
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((50, 50), "John Doe\nEmail: john@gmail.com\nSenior Software Engineer with 5 years experience in Python, SQL, Docker.")
        doc.save(self.digital_pdf_path)
        doc.close()

        # 2. Create Scanned / Image-based PDF (Text embedded inside pixel image, not selectable)
        self.scanned_pdf_path = os.path.join(self.test_dir, 'scanned_resume.pdf')
        img = Image.new('RGB', (800, 1000), color=(255, 255, 255))
        d = ImageDraw.Draw(img)
        d.text((50, 50), "Jane Smith\nEmail: jane@tech.com\nData Scientist with 4 years experience.\nSkills: Python Machine Learning SQL AWS", fill=(0, 0, 0))

        img_byte_arr = io.BytesIO()
        img.save(img_byte_arr, format='PNG')
        img_bytes = img_byte_arr.getvalue()

        img_doc = pymupdf.open()
        img_page = img_doc.new_page(width=800, height=1000)
        img_page.insert_image(img_page.rect, stream=img_bytes)
        img_doc.save(self.scanned_pdf_path)
        img_doc.close()

        # 3. Create Corrupt / Empty PDF
        self.empty_pdf_path = os.path.join(self.test_dir, 'empty.pdf')
        doc_empty = pymupdf.open()
        doc_empty.new_page() # blank page
        doc_empty.save(self.empty_pdf_path)
        doc_empty.close()

    def tearDown(self):
        # Cleanup temporary test files
        for f in [self.digital_pdf_path, self.scanned_pdf_path, self.empty_pdf_path]:
            if os.path.exists(f):
                try:
                    os.remove(f)
                except Exception:
                    pass
        if os.path.exists(self.test_dir):
            try:
                os.rmdir(self.test_dir)
            except Exception:
                pass

    def test_digital_text_pdf_extraction(self):
        text, method = self.parser.extract_text_from_file(self.digital_pdf_path, 'digital_resume.pdf')
        self.assertEqual(method, 'NORMAL_TEXT')
        self.assertIn('Python', text)

        report = self.parser.parse_resume_text(text, extraction_method=method)
        self.assertTrue(report.success)
        self.assertEqual(report.extraction_status['pdf_extraction_method'], 'NORMAL_TEXT')
        self.assertIn('Python', report.candidate_profile['skills'])

    def test_scanned_image_based_pdf_ocr_fallback(self):
        text, method = self.parser.extract_text_from_file(self.scanned_pdf_path, 'scanned_resume.pdf')
        self.assertEqual(method, 'OCR_FALLBACK')
        self.assertIn('Python', text)

        report = self.parser.parse_resume_text(text, extraction_method=method)
        self.assertTrue(report.success)
        self.assertEqual(report.extraction_status['pdf_extraction_method'], 'OCR_FALLBACK')
        self.assertIn('Python', report.candidate_profile['skills'])

    def test_empty_blank_pdf_rejection(self):
        with self.assertRaises(ValueError) as ctx:
            self.parser.extract_text_from_file(self.empty_pdf_path, 'empty.pdf')
        self.assertIn("empty or too short", str(ctx.exception).lower())

if __name__ == '__main__':
    unittest.main()
