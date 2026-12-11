"""
services/resume_builder_service.py
==================================
ATS-Friendly Resume Maker & Exporter (Plain Text, DOCX, and Selectable PDF).
Supports multiple strict single-column ATS templates without tables or graphics
that break ATS parsers, and enforces exports strictly under 10 MB.
"""

import io
from typing import Any, Dict, List
import docx
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, Inches, RGBColor
import pymupdf

from .ats_service import ATSCheckerService

MAX_EXPORT_BYTES = 10 * 1024 * 1024  # 10 MB hard ceiling

ATS_TEMPLATES: Dict[str, Dict[str, Any]] = {
    'classic_ats': {
        'id': 'classic_ats',
        'name': 'Classic ATS',
        'subtitle': 'Traditional single-column layout with crisp section dividers',
        'headings': {
            'summary': 'SUMMARY',
            'skills': 'TECHNICAL SKILLS',
            'experience': 'EXPERIENCE',
            'projects': 'PROJECTS',
            'education': 'EDUCATION',
            'certifications': 'CERTIFICATIONS',
        },
        'accent_rgb': (0.11, 0.11, 0.12),
        'docx_font': 'Calibri',
    },
    'modern_tech': {
        'id': 'modern_tech',
        'name': 'Modern Tech ATS',
        'subtitle': 'Engineering-first hierarchy tuned for tech recruiters & parsers',
        'headings': {
            'summary': 'PROFESSIONAL SUMMARY',
            'skills': 'CORE COMPETENCIES & STACK',
            'experience': 'PROFESSIONAL EXPERIENCE',
            'projects': 'KEY ENGINEERING PROJECTS',
            'education': 'EDUCATION',
            'certifications': 'CERTIFICATIONS',
        },
        'accent_rgb': (0.0, 0.44, 0.89),
        'docx_font': 'Arial',
    },
    'executive_clean': {
        'id': 'executive_clean',
        'name': 'Executive Minimal ATS',
        'subtitle': 'Clean high-contrast layout for senior & leadership roles',
        'headings': {
            'summary': 'EXECUTIVE PROFILE',
            'skills': 'AREAS OF EXPERTISE',
            'experience': 'CAREER EXPERIENCE',
            'projects': 'SELECTED INITIATIVES',
            'education': 'EDUCATION & CREDENTIALS',
            'certifications': 'CERTIFICATIONS & HONORS',
        },
        'accent_rgb': (0.18, 0.22, 0.28),
        'docx_font': 'Georgia',
    },
}


class ResumeBuilderService:
    """Builds ATS-optimized resumes in multiple templates and exports them under 10 MB."""

    def __init__(self):
        self.ats_checker = ATSCheckerService()

    def list_templates(self) -> List[Dict[str, str]]:
        return [
            {'id': t['id'], 'name': t['name'], 'subtitle': t['subtitle']}
            for t in ATS_TEMPLATES.values()
        ]

    def _get_template(self, template_id: Any) -> Dict[str, Any]:
        key = str(template_id or 'classic_ats').strip().lower()
        return ATS_TEMPLATES.get(key, ATS_TEMPLATES['classic_ats'])

    def _normalize_list(self, val: Any) -> List[str]:
        if isinstance(val, list):
            return [str(x).strip() for x in val if str(x).strip()]
        if isinstance(val, str):
            return [line.strip().lstrip('-•* ').strip() for line in val.splitlines() if line.strip()]
        return []

    def _extract_sections(self, data: Dict[str, Any]) -> Dict[str, Any]:
        tmpl = self._get_template(data.get('template'))
        headings = tmpl['headings']
        name = (data.get('name') or 'Candidate Name').strip()
        target_role = (data.get('target_role') or '').strip()
        contact_parts = [
            (data.get('email') or '').strip(),
            (data.get('phone') or '').strip(),
            (data.get('location') or '').strip(),
            (data.get('linkedin') or '').strip(),
        ]
        contact_line = ' | '.join(p for p in contact_parts if p)

        summary = (data.get('summary') or '').strip()
        raw_skills = data.get('skills', '')
        if isinstance(raw_skills, list):
            skills_str = ', '.join(str(s).strip() for s in raw_skills if str(s).strip())
        else:
            skills_str = str(raw_skills or '').strip()

        sections = []
        if summary:
            sections.append((headings['summary'], [summary], False))
        if skills_str:
            sections.append((headings['skills'], [skills_str], False))
        exp = self._normalize_list(data.get('experience'))
        if exp:
            sections.append((headings['experience'], exp, True))
        proj = self._normalize_list(data.get('projects'))
        if proj:
            sections.append((headings['projects'], proj, True))
        edu = self._normalize_list(data.get('education'))
        if edu:
            sections.append((headings['education'], edu, True))
        certs = self._normalize_list(data.get('certifications'))
        if certs:
            sections.append((headings['certifications'], certs, True))

        return {
            'template': tmpl,
            'name': name,
            'target_role': target_role,
            'contact_line': contact_line,
            'sections': sections,
        }

    def build_resume_text(self, data: Dict[str, Any]) -> str:
        parsed = self._extract_sections(data)
        lines: List[str] = [parsed['name'].upper() if parsed['template']['id'] == 'classic_ats' else parsed['name']]
        if parsed['target_role']:
            lines.append(parsed['target_role'])
        if parsed['contact_line']:
            lines.append(parsed['contact_line'])
        lines.append('')

        for heading, items, as_bullets in parsed['sections']:
            lines.append(heading)
            lines.append('-' * min(len(heading) + 12, 42))
            for item in items:
                lines.append(f"- {item}" if as_bullets else item)
            lines.append('')

        return '\n'.join(lines).strip() + '\n'

    def build_and_score(self, data: Dict[str, Any], target_jd: str = '') -> Dict[str, Any]:
        resume_text = self.build_resume_text(data)
        ats_report = self.ats_checker.score_resume(resume_text, job_description=target_jd)
        tmpl = self._get_template(data.get('template'))
        return {
            'success': True,
            'template': tmpl['id'],
            'template_name': tmpl['name'],
            'resume_text': resume_text,
            'ats_report': ats_report,
            'max_size_mb': 10,
        }

    def _add_docx_bottom_border(self, paragraph) -> None:
        pPr = paragraph._p.get_or_add_pPr()
        pBdr = OxmlElement('w:pBdr')
        bottom = OxmlElement('w:bottom')
        bottom.set(qn('w:val'), 'single')
        bottom.set(qn('w:sz'), '6')
        bottom.set(qn('w:space'), '2')
        bottom.set(qn('w:color'), 'CCCCCC')
        pBdr.append(bottom)
        pPr.append(pBdr)

    def export_docx_bytes(self, data: Dict[str, Any]) -> bytes:
        parsed = self._extract_sections(data)
        tmpl = parsed['template']
        font_name = tmpl['docx_font']
        r_c, g_c, b_c = [int(c * 255) for c in tmpl['accent_rgb']]
        accent_color = RGBColor(r_c, g_c, b_c)

        doc = docx.Document()
        for sec in doc.sections:
            sec.top_margin = Inches(0.55)
            sec.bottom_margin = Inches(0.55)
            sec.left_margin = Inches(0.65)
            sec.right_margin = Inches(0.65)

        h = doc.add_paragraph()
        h.paragraph_format.space_after = Pt(2)
        run = h.add_run(parsed['name'])
        run.bold = True
        run.font.name = font_name
        run.font.size = Pt(18)
        run.font.color.rgb = accent_color

        if parsed['target_role']:
            p_role = doc.add_paragraph()
            p_role.paragraph_format.space_after = Pt(2)
            r_role = p_role.add_run(parsed['target_role'])
            r_role.font.name = font_name
            r_role.font.size = Pt(11)
            r_role.bold = True

        if parsed['contact_line']:
            p_c = doc.add_paragraph()
            p_c.paragraph_format.space_after = Pt(8)
            r_c_run = p_c.add_run(parsed['contact_line'])
            r_c_run.font.name = font_name
            r_c_run.font.size = Pt(9.5)
            r_c_run.font.color.rgb = RGBColor(90, 90, 95)

        for heading, items, as_bullets in parsed['sections']:
            sec_p = doc.add_paragraph()
            sec_p.paragraph_format.space_before = Pt(8)
            sec_p.paragraph_format.space_after = Pt(3)
            sec_run = sec_p.add_run(heading)
            sec_run.bold = True
            sec_run.font.name = font_name
            sec_run.font.size = Pt(11)
            sec_run.font.color.rgb = accent_color
            self._add_docx_bottom_border(sec_p)

            for item in items:
                p = doc.add_paragraph(style='List Bullet' if as_bullets else None)
                p.paragraph_format.space_after = Pt(2)
                r = p.add_run(item)
                r.font.name = font_name
                r.font.size = Pt(10)

        buf = io.BytesIO()
        doc.save(buf)
        raw_bytes = buf.getvalue()
        if len(raw_bytes) > MAX_EXPORT_BYTES:
            raise ValueError('Generated DOCX exceeds the 10 MB ATS size limit.')
        return raw_bytes

    def export_pdf_bytes(self, data: Dict[str, Any]) -> bytes:
        parsed = self._extract_sections(data)
        tmpl = parsed['template']
        accent = tmpl['accent_rgb']
        heading_font = 'tiro' if tmpl['id'] == 'executive_clean' else 'hebo'
        body_font = 'tiro' if tmpl['id'] == 'executive_clean' else 'helv'

        pdf = pymupdf.open()
        page = pdf.new_page(width=595, height=842)  # A4
        margin_x = 46
        usable_w = 595 - 2 * margin_x
        y = 50

        def ensure_space(needed: float = 20):
            nonlocal page, y
            if y + needed > 792:
                page = pdf.new_page(width=595, height=842)
                y = 50

        def wrap_text(text: str, max_chars: int) -> List[str]:
            words = text.split()
            if not words:
                return ['']
            out: List[str] = []
            cur = words[0]
            for w in words[1:]:
                if len(cur) + 1 + len(w) <= max_chars:
                    cur += ' ' + w
                else:
                    out.append(cur)
                    cur = w
            out.append(cur)
            return out

        # Header block
        page.insert_text((margin_x, y), parsed['name'], fontsize=19, fontname=heading_font, color=accent)
        y += 18
        if parsed['target_role']:
            page.insert_text((margin_x, y), parsed['target_role'], fontsize=11, fontname=heading_font, color=(0.25, 0.25, 0.28))
            y += 14
        if parsed['contact_line']:
            for chunk in wrap_text(parsed['contact_line'], 88):
                page.insert_text((margin_x, y), chunk, fontsize=9.2, fontname=body_font, color=(0.42, 0.42, 0.45))
                y += 13
        y += 6

        for heading, items, as_bullets in parsed['sections']:
            ensure_space(34)
            page.insert_text((margin_x, y), heading, fontsize=11, fontname=heading_font, color=accent)
            y += 4
            page.draw_line((margin_x, y), (margin_x + usable_w, y), color=(0.82, 0.82, 0.85), width=0.8)
            y += 13

            for item in items:
                prefix = '•  ' if as_bullets else ''
                wrapped = wrap_text(f"{prefix}{item}", 88)
                for idx, chunk in enumerate(wrapped):
                    ensure_space(15)
                    x_pos = margin_x + (10 if (as_bullets and idx > 0) else 0)
                    page.insert_text((x_pos, y), chunk, fontsize=9.8, fontname=body_font, color=(0.11, 0.11, 0.12))
                    y += 13.5
                y += 2
            y += 6

        pdf_bytes = pdf.tobytes(deflate=True, garbage=4)
        if len(pdf_bytes) > MAX_EXPORT_BYTES:
            raise ValueError('Generated PDF exceeds the 10 MB ATS size limit.')
        return pdf_bytes
