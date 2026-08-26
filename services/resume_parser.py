"""
services/resume_parser.py
==========================
Resume File Extraction and Candidate Profile Parser Engine for Stage 6.
Supports Normal Text PDFs (pypdf), Image-Based Scanned PDFs (PyMuPDF + RapidOCR),
DOCX (python-docx), and TXT text extraction with explicit extraction tracking.
"""

import os
import re
from typing import Dict, Any, List, Tuple, Optional

import pypdf
import docx
import pymupdf
import numpy as np
from PIL import Image

from .candidate_schema import CandidateProfile, ResumeAnalysisReport, normalize_skill, SKILL_TAXONOMY_MAP

try:
    from rapidocr_onnxruntime import RapidOCR
    RAPIDOCR_AVAILABLE = True
    ocr_engine = RapidOCR()
except Exception:
    RAPIDOCR_AVAILABLE = False
    ocr_engine = None

ALLOWED_EXTENSIONS = {'pdf', 'docx', 'txt'}
MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB Limit
TEXT_EXTRACTION_THRESHOLD = 30  # Minimum character count to consider text extraction valid

class ResumeParserEngine:
    """Parses raw resume files/text into a CandidateProfile with extraction tracking."""

    def allowed_file(self, filename: str) -> bool:
        return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

    def extract_text_from_file(self, file_path: str, filename: str) -> Tuple[str, str]:
        """
        Extracts text from file.
        For PDFs:
        1. First attempts normal text extraction via PyMuPDF / pypdf.
        2. If extracted text is empty or below threshold (< 30 chars), detects image-based PDF.
        3. Runs OCR fallback (RapidOCR) on PDF page images.
        Returns: (extracted_text, extraction_method) where method is 'NORMAL_TEXT' or 'OCR_FALLBACK'
        """
        ext = filename.rsplit('.', 1)[1].lower()
        text = ""
        method = "NORMAL_TEXT"

        if ext == 'txt':
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                text = f.read()

        elif ext == 'docx':
            try:
                doc = docx.Document(file_path)
                for para in doc.paragraphs:
                    text += para.text + "\n"
            except Exception as e:
                raise ValueError(f"Failed to read DOCX resume: {str(e)}")

        elif ext == 'pdf':
            # Step 1: Attempt Normal Selectable Text Extraction using PyMuPDF / pypdf
            try:
                doc = pymupdf.open(file_path)
                for page in doc:
                    page_text = page.get_text()
                    if page_text:
                        text += page_text + "\n"
            except Exception:
                try:
                    reader = pypdf.PdfReader(file_path)
                    for page in reader.pages:
                        page_text = page.extract_text()
                        if page_text:
                            text += page_text + "\n"
                except Exception as e:
                    raise ValueError(f"Failed to open PDF document: {str(e)}")

            # Step 2: Check if extracted text is empty or below threshold (< 30 chars)
            clean_normal_text = text.strip()
            if len(clean_normal_text) < TEXT_EXTRACTION_THRESHOLD:
                # Step 3 & 4: Automatically detect image-based PDF & Run OCR Fallback
                ocr_text = self._run_ocr_on_pdf(file_path)
                if len(ocr_text.strip()) >= TEXT_EXTRACTION_THRESHOLD:
                    text = ocr_text
                    method = "OCR_FALLBACK"
                else:
                    raise ValueError("Extracted text is empty or too short to be a valid resume.")

        text_clean = text.strip()
        if not text_clean or len(text_clean) < TEXT_EXTRACTION_THRESHOLD:
            raise ValueError("Extracted text is empty or too short to be a valid resume.")

        return text_clean, method

    def _run_ocr_on_pdf(self, pdf_path: str) -> str:
        """Converts PDF pages to high-DPI images and runs RapidOCR fallback."""
        if not RAPIDOCR_AVAILABLE or ocr_engine is None:
            raise ValueError("OCR engine is not available on server to parse image-based PDF.")

        ocr_full_text = ""
        try:
            doc = pymupdf.open(pdf_path)
            for page in doc:
                # Render page at 200 DPI for optimal OCR accuracy
                pix = page.get_pixmap(dpi=200)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                img_np = np.array(img)

                # Run RapidOCR engine
                result, _ = ocr_engine(img_np)
                if result:
                    for line in result:
                        if len(line) >= 2 and line[1]:
                            ocr_full_text += line[1] + "\n"
        except Exception as e:
            raise ValueError(f"OCR fallback processing failed: {str(e)}")

        return ocr_full_text

    def parse_resume_text(self, text: str, extraction_method: str = "NORMAL_TEXT") -> ResumeAnalysisReport:
        text_lower = text.lower()

        # 1. Detect Sections
        sections = self._detect_sections(text_lower)

        # 2. Extract Contact Info
        email = self._extract_email(text)
        phone = self._extract_phone(text)
        name = self._extract_name(text)

        # 3. Extract Skills
        skills, skill_status = self._extract_skills(text)

        # 4. Extract Years of Experience & Titles
        years_exp, titles, exp_status = self._extract_experience(text, text_lower)

        # 5. Extract Education
        education, edu_status = self._extract_education(text_lower)

        # 6. Extract Projects & Certifications
        projects, proj_status = self._extract_projects(text_lower)
        certs, cert_status = self._extract_certifications(text_lower)

        # 7. Extract General Keywords
        keywords = self._extract_keywords(text)

        # Construct Candidate Profile Dataclass
        profile = CandidateProfile(
            name=name,
            email=email,
            phone=phone,
            skills=skills,
            years_of_experience=years_exp,
            education=education,
            job_titles=titles,
            projects=projects,
            certifications=certs,
            keywords=keywords,
            raw_text=text
        )

        extraction_status = {
            "skills": skill_status,
            "experience": exp_status,
            "education": edu_status,
            "projects": proj_status,
            "certifications": cert_status,
            "contact_info": "CONFIDENT" if (email or phone) else "PARTIAL",
            "pdf_extraction_method": extraction_method
        }

        summary_stats = {
            "skills_count": len(profile.skills),
            "years_experience": profile.years_of_experience,
            "education_count": len(profile.education),
            "projects_count": len(profile.projects),
            "certifications_count": len(profile.certifications)
        }

        return ResumeAnalysisReport(
            success=True,
            candidate_profile=profile.to_dict(),
            extraction_status=extraction_status,
            sections_detected=sections,
            summary_stats=summary_stats
        )

    def _detect_sections(self, text_lower: str) -> List[str]:
        sections = []
        section_patterns = {
            "Skills": ["skills", "technical skills", "technologies", "competencies"],
            "Experience": ["experience", "employment", "work history", "work experience"],
            "Education": ["education", "academic", "degree", "qualification"],
            "Projects": ["projects", "personal projects", "key projects"],
            "Certifications": ["certifications", "certificates", "licenses"]
        }
        for sec_name, keywords in section_patterns.items():
            if any(kw in text_lower for kw in keywords):
                sections.append(sec_name)
        return sections

    def _extract_email(self, text: str) -> Optional[str]:
        match = re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', text)
        return match.group(0) if match else None

    def _extract_phone(self, text: str) -> Optional[str]:
        match = re.search(r'(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}', text)
        return match.group(0) if match else None

    def _extract_name(self, text: str) -> str:
        lines = [line.strip() for line in text.split('\n') if line.strip()]
        if lines:
            first_line = lines[0]
            if len(first_line) < 40 and not any(char.isdigit() for char in first_line):
                return first_line.title()
        return "Candidate"

    def _extract_skills(self, text: str) -> Tuple[List[str], str]:
        detected = set()
        for alias, canonical in SKILL_TAXONOMY_MAP.items():
            if re.search(r'\b' + re.escape(alias) + r'\b', text, re.IGNORECASE):
                detected.add(canonical)

        skills_list = sorted(list(detected))
        if len(skills_list) >= 3:
            status = "CONFIDENT"
        elif len(skills_list) > 0:
            status = "PARTIAL"
        else:
            status = "MISSING"
        return skills_list, status

    def _extract_experience(self, text: str, text_lower: str) -> Tuple[float, List[str], str]:
        years = 0.0
        exp_match = re.search(r'(\d+(?:\.\d+)?)\s*(?:\+|\s*to\s*\d+)?\s*(?:years|yrs)\s*(?:of)?\s*(?:experience|exp)', text_lower)
        if exp_match:
            years = float(exp_match.group(1))

        titles = []
        title_keywords = ['software engineer', 'data scientist', 'data analyst', 'developer', 'frontend', 'backend', 'full stack', 'project manager', 'architect']
        for tk in title_keywords:
            if tk in text_lower:
                titles.append(tk.title())

        status = "CONFIDENT" if years > 0 or titles else "MISSING"
        return years, titles, status

    def _extract_education(self, text_lower: str) -> Tuple[List[Dict[str, str]], str]:
        edu_list = []
        degrees = [
            ("Bachelor's", ["b.tech", "btech", "b.e", "bachelor", "b.sc", "bsc", "bca"]),
            ("Master's", ["m.tech", "mtech", "master", "m.s", "ms", "mca", "mba"]),
            ("PhD", ["phd", "ph.d", "doctorate"]),
            ("Diploma", ["diploma", "polytechnic"])
        ]
        for deg_name, kws in degrees:
            if any(kw in text_lower for kw in kws):
                edu_list.append({"degree": deg_name, "status": "Extracted"})

        status = "CONFIDENT" if edu_list else "MISSING"
        return edu_list, status

    def _extract_projects(self, text_lower: str) -> Tuple[List[str], str]:
        projects = []
        if "project" in text_lower:
            projects.append("Technical Project Work (Extracted from Resume)")
            status = "PARTIAL"
        else:
            status = "MISSING"
        return projects, status

    def _extract_certifications(self, text_lower: str) -> Tuple[List[str], str]:
        certs = []
        cert_kws = ['aws certified', 'azure certified', 'google certified', 'scrum master', 'pmp', 'certification', 'certified']
        for ck in cert_kws:
            if ck in text_lower:
                certs.append(ck.title())
        status = "CONFIDENT" if certs else "MISSING"
        return certs, status

    def _extract_keywords(self, text: str) -> List[str]:
        words = re.findall(r'\b[a-zA-Z]{4,}\b', text)
        common = {'with', 'from', 'that', 'this', 'have', 'been', 'work', 'your', 'about', 'skills', 'experience', 'education'}
        filtered = list(set([w.title() for w in words if w.lower() not in common]))
        return filtered[:15]
