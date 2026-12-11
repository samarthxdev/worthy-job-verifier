"""
services/universal_input_service.py
===================================
Combined Phase 10, 11 & 12 Universal Job Input Router & Any-Format Extraction Service.

Supports:
1. Plain Text Job Description
2. Safe URL Extraction (JSON-LD, Meta, Semantic HTML, SSRF Protected)
3. Digital & Scanned PDF Documents (with PyMuPDF + RapidOCR fallback)
4. DOCX Documents (python-docx)
5. Images / Screenshots / Posters (RapidOCR Vision Extraction)
6. Plain TXT Files

Outputs:
- NormalizedJob dictionary format compatible with JobIntelligenceService.analyze_job()
- ExtractionConfidence tracking (AVAILABLE, UNAVAILABLE, UNCERTAIN, EXTRACTED)
- User Confirmation / Edit Payload
"""

import os
import re
import logging
import urllib.parse
import urllib.request
import ssl
import time
from typing import Dict, List, Any, Optional, Tuple

import pypdf
import docx
import pymupdf
import numpy as np
from PIL import Image, ImageOps

from .job_schema import NormalizedJob
from .extractor import JobDescriptionParser
from .external_verification_service import ExternalVerificationService
from .ocr_engine import get_ocr_engine

logger = logging.getLogger(__name__)

ALLOWED_FILE_EXTENSIONS = {'pdf', 'docx', 'txt', 'png', 'jpg', 'jpeg', 'webp'}
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB limit
MAX_OCR_PDF_PAGES = 15

class UniversalInputRouter:
    """Universal Job Input Router for Text, URL, PDF, DOCX, TXT, and Images."""

    def __init__(self):
        self.parser = JobDescriptionParser()
        self.verifier = ExternalVerificationService()

    def detect_input_type(self, input_val: Any, filename: Optional[str] = None) -> str:
        """Determines input format type."""
        if filename:
            ext = filename.rsplit('.', 1)[1].lower() if '.' in filename else ''
            if ext in ['pdf', 'docx', 'txt']:
                return 'DOCUMENT'
            elif ext in ['png', 'jpg', 'jpeg', 'webp']:
                return 'IMAGE'

        if isinstance(input_val, str):
            val_strip = input_val.strip()
            if val_strip.startswith(('http://', 'https://')) or ('.' in val_strip and '/' in val_strip and not '\n' in val_strip and len(val_strip) < 250):
                return 'URL'
            return 'TEXT'

        return 'UNKNOWN'

    def extract_text_from_url(self, raw_url: str, timeout: float = 3.5) -> Tuple[str, str, Dict[str, Any]]:
        """
        Safely fetches web content from URL with SSRF protection and extracts job text.
        Returns: (extracted_text, extraction_method, meta_data)
        """
        is_safe, target_or_reason = self.verifier.is_safe_url(raw_url)
        if not is_safe:
            return "", "URL_BLOCKED", {"error": target_or_reason}

        safe_url = target_or_reason

        req = urllib.request.Request(
            safe_url,
            headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                'Accept-Language': 'en-US,en;q=0.9',
            }
        )

        ctx = ssl.create_default_context()

        try:
            with self.verifier.open_safe_url(req, timeout=timeout, context=ctx) as response:
                raw_bytes = response.read(220000)  # 220KB limit
                html_text = raw_bytes.decode('utf-8', errors='ignore')

                # Attempt JSON-LD JobPosting extraction (supports dict, list, and @graph)
                for ld_match in re.finditer(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', html_text, re.DOTALL | re.IGNORECASE):
                    try:
                        import json
                        ld_raw = json.loads(ld_match.group(1))
                        candidates = ld_raw if isinstance(ld_raw, list) else (ld_raw.get('@graph', [ld_raw]) if isinstance(ld_raw, dict) else [])
                        for item in candidates:
                            if isinstance(item, dict) and item.get('@type') == 'JobPosting':
                                title = item.get('title', '')
                                desc = item.get('description', '')
                                org = item.get('hiringOrganization', {})
                                comp = org.get('name', '') if isinstance(org, dict) else str(org or '')
                                combined = f"Job Title: {title}\nCompany: {comp}\n\nDescription:\n{desc}"
                                clean_text = re.sub(r'<[^>]+>', ' ', combined)
                                clean_text = re.sub(r'\s+', ' ', clean_text).strip()
                                if len(clean_text) >= 40:
                                    return clean_text[:10000], "URL_JSON_LD", {"url": safe_url, "company": comp, "title": title}
                    except Exception:
                        pass

                # Extract OpenGraph / meta fallbacks for JS-rendered sites
                og_title = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']', html_text, re.IGNORECASE)
                og_desc = re.search(r'<meta[^>]+(?:property=["\']og:description["\']|name=["\']description["\'])[^>]+content=["\']([^"\']+)["\']', html_text, re.IGNORECASE)
                meta_parts = []
                if og_title:
                    meta_parts.append(og_title.group(1).strip())
                if og_desc:
                    meta_parts.append(og_desc.group(1).strip())

                # Fallback: Strip HTML tags to plain text
                clean_text = re.sub(r'<script[^>]*>.*?</script>', ' ', html_text, flags=re.DOTALL | re.IGNORECASE)
                clean_text = re.sub(r'<style[^>]*>.*?</style>', ' ', clean_text, flags=re.DOTALL | re.IGNORECASE)
                clean_text = re.sub(r'<[^>]+>', ' ', clean_text)
                clean_text = re.sub(r'\s+', ' ', clean_text).strip()

                if len(clean_text) < 120 and meta_parts:
                    combined_meta = ' — '.join(meta_parts) + (' ' + clean_text if clean_text else '')
                    return combined_meta[:10000], "URL_META_FALLBACK", {"url": safe_url}

                if len(clean_text) < 80:
                    return "", "URL_JS_OR_BLOCKED", {
                        "error": "This site rendered minimal text (likely JS-only or behind login/anti-bot protection). Please paste the job text or upload a screenshot."
                    }

                return clean_text[:10000], "URL_HTML_SCRAPE", {"url": safe_url}
        except Exception as e:
            return "", "URL_FETCH_FAILED", {"error": str(e)}

    def extract_text_from_document(self, file_path: str, filename: str) -> Tuple[str, str]:
        """
        Extracts text from PDF/DOCX/TXT with automatic OCR fallback for scanned documents.
        """
        ext = filename.rsplit('.', 1)[1].lower()
        text = ""
        method = "DOCUMENT_TEXT"

        if ext == 'txt':
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                text = f.read()

        elif ext == 'docx':
            try:
                doc = docx.Document(file_path)
                for para in doc.paragraphs:
                    text += para.text + "\n"
            except Exception:
                pass

        elif ext == 'pdf':
            # Try PyMuPDF normal text extraction first
            try:
                doc = pymupdf.open(file_path)
                for page in doc:
                    text += page.get_text() + "\n"
            except Exception:
                pass

            # Fallback to PyPDF if PyMuPDF extracted minimal text
            if len(text.strip()) < 30:
                try:
                    reader = pypdf.PdfReader(file_path)
                    for page in reader.pages:
                        extracted_p = page.extract_text()
                        if extracted_p:
                            text += extracted_p + "\n"
                except Exception:
                    pass

            # OCR Fallback for scanned PDF
            engine = get_ocr_engine() if len(text.strip()) < 30 else None
            if len(text.strip()) < 30 and engine:
                try:
                    doc = pymupdf.open(file_path)
                    ocr_text = ""
                    for page in doc[:MAX_OCR_PDF_PAGES]:
                        pix = page.get_pixmap(dpi=150)
                        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                        img_np = np.array(img)
                        result, _ = engine(img_np)
                        if result:
                            page_lines = [line[1] for line in result if line[1]]
                            ocr_text += "\n".join(page_lines) + "\n"
                    if len(ocr_text.strip()) >= 20:
                        text = ocr_text
                        method = "DOCUMENT_OCR"
                except Exception as exc:
                    logger.warning("PDF OCR fallback failed for %s: %s", filename, exc)

        return text, method

    def _run_ocr_on_pil_image(self, engine: Any, img: Image.Image) -> str:
        """Runs RapidOCR on a PIL image and joins recognized lines."""
        img_np = np.array(img)
        result, _ = engine(img_np)
        if not result:
            return ""
        lines = [line[1] for line in result if len(line) >= 2 and line[1]]
        return "\n".join(lines).strip()

    def extract_text_from_image(self, file_path: str) -> Tuple[str, str]:
        """
        Extracts text from job poster/screenshot using RapidOCR with preprocessing
        for EXIF orientation, small screenshots, and dark-mode backgrounds.
        """
        engine = get_ocr_engine()
        if not engine:
            return "", "IMAGE_OCR_UNAVAILABLE"

        try:
            with Image.open(file_path) as raw_img:
                img = ImageOps.exif_transpose(raw_img).convert("RGB")

            # Upscale small screenshots for better OCR recognition
            if img.width < 900:
                scale = max(2, int(round(900 / max(img.width, 1))))
                scale = min(scale, 3)
                img = img.resize((img.width * scale, img.height * scale), Image.Resampling.LANCZOS)

            extracted = self._run_ocr_on_pil_image(engine, img)
            if len(extracted) >= 10:
                return extracted, "IMAGE_OCR_SUCCESS"

            # Dark-mode screenshot fallback: invert colors and retry
            inverted = ImageOps.invert(img)
            extracted_inv = self._run_ocr_on_pil_image(engine, inverted)
            if len(extracted_inv) > len(extracted):
                return extracted_inv, "IMAGE_OCR_SUCCESS"
            if extracted:
                return extracted, "IMAGE_OCR_SUCCESS"
        except Exception as exc:
            logger.warning("Image OCR extraction failed for %s: %s", file_path, exc)

        return "", "IMAGE_OCR_FAILED"

    def process_universal_input(
        self,
        input_type: str,
        input_data: Any,
        filename: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Main router method. Takes any input type and converts it into a NormalizedJob payload.
        """
        raw_text = ""
        method = "DIRECT_TEXT"
        meta = {}

        if input_type == 'TEXT':
            raw_text = str(input_data).strip()
            method = "DIRECT_TEXT"

        elif input_type == 'URL':
            raw_text, method, meta = self.extract_text_from_url(str(input_data).strip())
            if not raw_text:
                return {
                    "success": False,
                    "error": meta.get("error", "Could not extract job text from the provided URL. Please paste the job description directly.")
                }

        elif input_type == 'DOCUMENT':
            file_path = input_data
            raw_text, method = self.extract_text_from_document(file_path, filename or 'job.pdf')
            if not raw_text.strip():
                return {
                    "success": False,
                    "error": "Could not extract text from this document. The file may be corrupted or unreadable. Please try pasting the text manually."
                }

        elif input_type == 'IMAGE':
            file_path = input_data
            raw_text, method = self.extract_text_from_image(file_path)
            if not raw_text.strip():
                return {
                    "success": False,
                    "error": "Could not recognize visible text in this image. Please ensure the screenshot is clear or paste the job description text."
                }

        # Step 2: Parse raw text with JobDescriptionParser
        parsed = self.parser.parse(raw_text)
        extracted = parsed['extracted_fields']
        statuses = parsed['fields_status']

        # Step 3: Calculate Extraction Confidence Metrics
        total_fields = len(statuses)
        confident_fields = sum(1 for st in statuses.values() if st == 'CONFIDENT')
        inferred_fields = sum(1 for st in statuses.values() if st in ['INFERRED', 'PARTIAL'])

        if confident_fields >= 5:
            confidence_level = "HIGH"
            confidence_badge = "CONFIDENT EXTRACTION"
            needs_user_review = False
        elif confident_fields >= 2 or inferred_fields >= 2:
            confidence_level = "MEDIUM"
            confidence_badge = "REVIEW EXTRACTED DETAILS"
            needs_user_review = True
        else:
            confidence_level = "LOW"
            confidence_badge = "PARTIAL EXTRACTION"
            needs_user_review = True

        return {
            "success": True,
            "input_type": input_type,
            "extraction_method": method,
            "raw_text_preview": raw_text[:300],
            "extracted_fields": extracted,
            "fields_status": statuses,
            "confidence_level": confidence_level,
            "confidence_badge": confidence_badge,
            "needs_user_review": needs_user_review,
            "total_fields": total_fields,
            "confident_count": confident_fields
        }
