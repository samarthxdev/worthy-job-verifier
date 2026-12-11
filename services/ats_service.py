"""
services/ats_service.py
=======================
ATS (Applicant Tracking System) Resume Scoring & Gap Analysis Service.
Evaluates a resume against ATS parameters and an optional target job description.
"""

import os
import re
import shutil
import tempfile
from typing import Any, Dict, List, Optional, Set
from werkzeug.utils import secure_filename

from .candidate_schema import normalize_skill, SKILL_TAXONOMY_MAP
from .extractor import JobDescriptionParser, SKILL_VOCABULARY
from .resume_parser import ResumeParserEngine

ACTION_VERBS = {
    'achieved', 'architected', 'automated', 'built', 'created', 'delivered',
    'deployed', 'designed', 'developed', 'engineered', 'established', 'improved',
    'implemented', 'increased', 'launched', 'led', 'managed', 'migrated',
    'optimized', 'orchestrated', 'reduced', 'refactored', 'scaled', 'streamlined'
}

STANDARD_SECTIONS = {'Skills', 'Experience', 'Education', 'Projects'}


class ATSCheckerService:
    """Scores resumes on ATS compatibility, keyword alignment, impact, and structure."""

    def __init__(self):
        self.resume_parser = ResumeParserEngine()
        self.job_parser = JobDescriptionParser()

    def score_resume_pdf(self, file_storage, job_description: Optional[str] = None) -> Dict[str, Any]:
        """Extracts text from an uploaded PDF resume (with OCR fallback) and runs ATS scoring."""
        if not file_storage or not file_storage.filename:
            return {'success': False, 'error': 'Please upload a PDF resume (.pdf) to run the ATS check.'}

        orig_name = file_storage.filename
        ext = orig_name.rsplit('.', 1)[1].lower() if '.' in orig_name else ''
        if ext != 'pdf':
            return {'success': False, 'error': 'ATS Score Checker only accepts PDF files (.pdf).'}

        safe_name = secure_filename(orig_name)
        if not safe_name or not safe_name.lower().endswith('.pdf'):
            safe_name = 'resume.pdf'

        temp_dir = tempfile.mkdtemp()
        temp_path = os.path.join(temp_dir, safe_name)
        try:
            file_storage.save(temp_path)
            extracted_text, method = self.resume_parser.extract_text_from_file(temp_path, safe_name)
        except ValueError as exc:
            return {'success': False, 'error': str(exc)}
        except Exception:
            return {'success': False, 'error': 'Could not extract readable text from this PDF resume.'}
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

        result = self.score_resume(extracted_text, job_description=job_description)
        if result.get('success'):
            result['extraction_method'] = method
            result['filename'] = orig_name
        return result

    def score_resume(self, resume_text: str, job_description: Optional[str] = None) -> Dict[str, Any]:
        if not resume_text or len(resume_text.strip()) < 30:
            return {
                'success': False,
                'error': 'Please provide resume text (at least 30 characters) to run the ATS check.'
            }

        report = self.resume_parser.parse_resume_text(resume_text, extraction_method='ATS_CHECK')
        profile = report.candidate_profile
        sections = set(report.sections_detected or [])
        text_lower = resume_text.lower()
        words = re.findall(r'\b\w+\b', resume_text)
        word_count = len(words)

        # 1. Section & Contact Completeness (25 pts)
        has_email = bool(profile.get('email'))
        has_phone = bool(profile.get('phone'))
        contact_pts = (6 if has_email else 0) + (4 if has_phone else 0)
        matched_sections = STANDARD_SECTIONS.intersection(sections)
        section_pts = int(round((len(matched_sections) / len(STANDARD_SECTIONS)) * 15))
        completeness_score = min(25, contact_pts + section_pts)

        # 2. Keyword & Skill Alignment (40 pts)
        resume_skills_list = profile.get('skills', [])
        resume_skills_norm: Set[str] = {normalize_skill(s) for s in resume_skills_list}

        target_skills: Set[str] = set()
        if job_description and len(job_description.strip()) >= 15:
            jd_parsed = self.job_parser.parse(job_description)
            raw_jd_skills = jd_parsed['extracted_fields'].get('skills', '')
            if raw_jd_skills and raw_jd_skills != 'Not specified':
                target_skills = {normalize_skill(s) for s in raw_jd_skills.split(',') if s.strip()}
            # Also scan full SKILL_VOCABULARY + SKILL_TAXONOMY_MAP against JD text
            jd_lower = job_description.lower()
            for skill in SKILL_VOCABULARY:
                if re.search(r'\b' + re.escape(skill) + r'\b', jd_lower, re.IGNORECASE):
                    target_skills.add(normalize_skill(skill))
            for alias, canonical in SKILL_TAXONOMY_MAP.items():
                if len(alias) >= 3 and re.search(r'\b' + re.escape(alias) + r'\b', jd_lower, re.IGNORECASE):
                    target_skills.add(canonical)

        if target_skills:
            matched_keywords = sorted(resume_skills_norm.intersection(target_skills))
            missing_keywords = sorted(target_skills.difference(resume_skills_norm))
            match_ratio = len(matched_keywords) / len(target_skills)
            keyword_score = int(round(match_ratio * 40))
        else:
            # General ATS evaluation without JD: reward breadth of recognized skills
            matched_keywords = sorted(resume_skills_norm)
            missing_keywords = []
            keyword_score = min(40, len(resume_skills_norm) * 6)

        # 3. Quantifiable Impact & Action Verbs (20 pts)
        metrics_found = re.findall(r'\b\d+(?:\.\d+)?%|\b\d+\+\s*(?:years?|yrs?|projects?|users?|clients?)|(?:\$|rs\.?|inr)\s*\d+', text_lower)
        verbs_found = sorted({v for v in ACTION_VERBS if re.search(r'\b' + v + r'\b', text_lower)})
        metric_pts = min(10, len(metrics_found) * 3)
        verb_pts = min(10, len(verbs_found) * 2)
        impact_score = metric_pts + verb_pts

        # 4. Formatting & Readability (15 pts)
        bullet_lines = [ln for ln in resume_text.splitlines() if re.match(r'^\s*[-*•]', ln)]
        length_pts = 8 if 180 <= word_count <= 950 else (5 if 80 <= word_count <= 1300 else 2)
        bullet_pts = 7 if len(bullet_lines) >= 3 else (4 if len(bullet_lines) >= 1 else 1)
        formatting_score = min(15, length_pts + bullet_pts)

        total_score = max(0, min(100, completeness_score + keyword_score + impact_score + formatting_score))

        if total_score >= 80:
            grade = 'ATS READY'
        elif total_score >= 60:
            grade = 'GOOD — MINOR GAPS'
        else:
            grade = 'NEEDS OPTIMIZATION'

        # Prioritized Actionable Improvements
        improvements: List[str] = []
        if not has_email:
            improvements.append('Add a professional email address in the header.')
        if not has_phone:
            improvements.append('Add a phone number so recruiters and ATS parsers can extract contact info.')
        missing_sections = sorted(STANDARD_SECTIONS.difference(sections))
        if missing_sections:
            improvements.append(f"Include standard ATS section headings: {', '.join(missing_sections)}.")
        if missing_keywords:
            improvements.append(f"Add or demonstrate missing target skills: {', '.join(missing_keywords[:8])}.")
        if len(metrics_found) < 2:
            improvements.append('Quantify achievements with numbers or percentages (e.g., "Reduced API latency by 35%").')
        if len(verbs_found) < 3:
            improvements.append('Start bullet points with strong action verbs (Built, Designed, Optimized, Deployed).')
        if len(bullet_lines) < 3:
            improvements.append('Use clean "-" bullet points instead of dense paragraphs for better ATS parsing.')
        if word_count < 150:
            improvements.append('Expand experience and project details (target 250–800 words for optimal ATS depth).')

        return {
            'success': True,
            'ats_score': total_score,
            'grade': grade,
            'word_count': word_count,
            'has_target_jd': bool(target_skills),
            'breakdown': {
                'completeness': {'score': completeness_score, 'max': 25},
                'keywords': {'score': keyword_score, 'max': 40},
                'impact': {'score': impact_score, 'max': 20},
                'formatting': {'score': formatting_score, 'max': 15},
            },
            'sections_found': sorted(sections),
            'sections_missing': missing_sections,
            'matched_keywords': matched_keywords,
            'missing_keywords': missing_keywords,
            'action_verbs_found': verbs_found,
            'metrics_count': len(metrics_found),
            'improvements': improvements,
            'candidate_profile': profile
        }
