"""
services/resume_service.py
===========================
Resume Intelligence Service for Stage 6.
Handles file validation, safe temporary processing, text extraction with OCR fallback, and parsing.
"""

import os
import tempfile
from typing import Dict, Any
from werkzeug.utils import secure_filename

from .candidate_schema import CandidateProfile, ResumeAnalysisReport
from .resume_parser import ResumeParserEngine, ALLOWED_EXTENSIONS, MAX_FILE_SIZE_BYTES

class ResumeIntelligenceService:
    def __init__(self):
        self.parser_engine = ResumeParserEngine()

    def process_resume_file(self, file_storage) -> ResumeAnalysisReport:
        """Validates file upload, processes safely in a temp file, and extracts candidate profile."""
        if not file_storage or not file_storage.filename:
            return ResumeAnalysisReport(
                success=False,
                candidate_profile={},
                extraction_status={},
                sections_detected=[],
                summary_stats={},
                error="No file uploaded or filename is empty."
            )

        filename = secure_filename(file_storage.filename)
        if not self.parser_engine.allowed_file(filename):
            return ResumeAnalysisReport(
                success=False,
                candidate_profile={},
                extraction_status={},
                sections_detected=[],
                summary_stats={},
                error=f"Unsupported file format '{filename}'. Please upload PDF, DOCX, or TXT."
            )

        # Check content length if available
        file_storage.seek(0, os.SEEK_END)
        file_size = file_storage.tell()
        file_storage.seek(0)

        if file_size > MAX_FILE_SIZE_BYTES:
            return ResumeAnalysisReport(
                success=False,
                candidate_profile={},
                extraction_status={},
                sections_detected=[],
                summary_stats={},
                error="File size exceeds maximum allowed limit of 5 MB."
            )

        # Safe Temporary Processing (Privacy Conscious - Auto-cleaned)
        temp_dir = tempfile.mkdtemp()
        temp_path = os.path.join(temp_dir, filename)

        try:
            file_storage.save(temp_path)
            extracted_text, method = self.parser_engine.extract_text_from_file(temp_path, filename)
            report = self.parser_engine.parse_resume_text(extracted_text, extraction_method=method)
            return report
        except Exception as e:
            return ResumeAnalysisReport(
                success=False,
                candidate_profile={},
                extraction_status={},
                sections_detected=[],
                summary_stats={},
                error=str(e)
            )
        finally:
            # Privacy-Conscious Cleanup: Immediately delete temporary file and directory
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                    os.rmdir(temp_dir)
                except Exception:
                    pass

    def parse_resume_text_direct(self, text: str) -> ResumeAnalysisReport:
        """Parses raw text directly without file upload."""
        if not text or len(text.strip()) < 30:
            return ResumeAnalysisReport(
                success=False,
                candidate_profile={},
                extraction_status={},
                sections_detected=[],
                summary_stats={},
                error="Provided resume text is empty or too short."
            )
        try:
            return self.parser_engine.parse_resume_text(text, extraction_method="DIRECT_TEXT")
        except Exception as e:
            return ResumeAnalysisReport(
                success=False,
                candidate_profile={},
                extraction_status={},
                sections_detected=[],
                summary_stats={},
                error=str(e)
            )
