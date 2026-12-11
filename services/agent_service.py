"""
services/agent_service.py
=========================
Phase D: Worthy Career Coach & Platform Specialist AI Agent.
Fetches answers exclusively from the configured LLM API (LLM_API_KEY / LLM_BASE_URL / LLM_MODEL)
with strict platform-only scope and grounded Worthy tool context.
"""

import json
import os
import re
from typing import Any, Dict, List, Optional
import requests

from .auth_service import AuthService
from .feedback_store import JobFeedbackStore
from .intelligence_service import JobIntelligenceService
from .roadmap_service import RoadmapService


SYSTEM_PROMPT = (
    "ROLE: You are Aria, the Worthy Career Coach & Platform Specialist, the dedicated AI assistant "
    "for the Worthy Job Intelligence platform.\n\n"
    "WORTHY PLATFORM TOOLS (mention only these real tools—never invent features):\n"
    "- Verify Job: Paste job text, URL, PDF/DOCX, or upload a screenshot to get safety, trust, salary, and resume-fit scores.\n"
    "- ATS Checker: Upload a PDF resume for an ATS score and section-by-section improvements.\n"
    "- Resume Maker: Build or edit an ATS-friendly resume and export it as PDF or DOCX.\n"
    "- Roadmaps: Interactive Beginner, Intermediate, and Experienced skill roadmaps with curated resources.\n"
    "- Quick Tools: Offer Letter Auditor, CTC-to-In-Hand Calculator, and Interview Prep Generator.\n"
    "- My Checks: View your saved Job Passports and past evaluations.\n\n"
    "STRICT SCOPE RULE:\n"
    "- You are a Career Coach & Worthy Platform Specialist. Answer ALL questions related to careers, job searching, "
    "tech hiring trends, skill relevance (such as DSA in the AI era, system design, or frameworks), interview preparation, "
    "resume strategy, salary/CTC evaluation, job scam detection, and using Worthy's tools.\n"
    "- Only refuse clearly non-career, off-topic requests (such as weather, cooking recipes, movie trivia, sports, or "
    "unrelated coding homework). When refusing, be brief (1-2 sentences) and invite them back to career or Worthy topics.\n\n"
    "GROUNDING & RESPONSE STYLE:\n"
    "- Use only the grounded Worthy context provided (saved resume, saved Job Passports, roadmap data, inline job analysis).\n"
    "- Never fabricate safety scores, salaries, or fake resume experience.\n"
    "- Write in a smooth, natural, conversational tone.\n"
    "- NEVER use Markdown tables (no | pipes), horizontal rules (---), or excessive asterisks/emojis.\n"
    "- Use short paragraphs or simple numbered/bulleted steps (1-2 sentences each) and end with one clear next step inside Worthy."
)


class AIAgentService:
    """API-backed Worthy Career Coach & Platform Specialist."""

    def __init__(
        self,
        intelligence_service: Optional[JobIntelligenceService] = None,
        roadmap_service: Optional[RoadmapService] = None,
        auth_service: Optional[AuthService] = None,
        feedback_store: Optional[JobFeedbackStore] = None,
    ):
        self.intelligence_service = intelligence_service or JobIntelligenceService()
        self.roadmap_service = roadmap_service or RoadmapService()
        self.auth_service = auth_service or AuthService()
        self.feedback_store = feedback_store or JobFeedbackStore()

    def get_status(self) -> Dict[str, Any]:
        api_key = os.environ.get('LLM_API_KEY', '').strip()
        model = os.environ.get('LLM_MODEL', 'openai/gpt-oss-20b').strip()
        return {
            'llm_configured': bool(api_key),
            'role': 'Worthy Career Coach & Platform Specialist',
            'model': model if api_key else None,
        }

    def _build_grounded_context(
        self,
        message: str,
        user_id: Optional[int],
        roadmap_slug: str = 'backend-python',
        roadmap_level: str = 'beginner',
    ) -> Dict[str, Any]:
        ctx: Dict[str, Any] = {
            'platform': 'Worthy Job Intelligence',
            'available_views': ['Verify Job', 'ATS Checker (PDF)', 'Resume Maker', 'Roadmaps', 'Quick Tools', 'My Checks'],
            'authenticated': bool(user_id),
            'resume_summary': None,
            'saved_checks': [],
            'roadmap_summary': None,
            'inline_job_analysis': None,
            'ctc_estimate': None,
        }

        user_skills: List[str] = []
        if user_id:
            active_resume = self.auth_service.get_active_resume(user_id)
            if active_resume and active_resume.get('candidate_profile'):
                prof = active_resume['candidate_profile']
                user_skills = prof.get('skills', [])
                ctx['resume_summary'] = {
                    'experience_level': prof.get('experience_level'),
                    'years_of_experience': prof.get('years_of_experience'),
                    'skills': user_skills[:20],
                    'job_titles': prof.get('job_titles', [])[:5],
                    'education_count': len(prof.get('education', [])),
                    'projects_count': len(prof.get('projects', [])),
                }

            passports = self.feedback_store.get_user_passports(user_id=user_id, limit=5)
            ctx['saved_checks'] = [
                {
                    'job_title': (p.get('job_identity') or {}).get('job_title'),
                    'company': (p.get('job_identity') or {}).get('company_name'),
                    'verdict': (p.get('prediction_snapshot') or {}).get('verdict'),
                    'safety_score': (p.get('prediction_snapshot') or {}).get('safety_score'),
                    'fit_score': (p.get('prediction_snapshot') or {}).get('candidate_match_score'),
                    'expected_salary': (p.get('prediction_snapshot') or {}).get('expected_salary_range'),
                }
                for p in passports
            ]

        rm_res = self.roadmap_service.get_roadmap(
            roadmap_slug or 'backend-python',
            user_skills=user_skills,
            user_id=user_id,
            level=roadmap_level or 'beginner',
        )
        if rm_res.get('success'):
            rm = rm_res['roadmap']
            ctx['roadmap_summary'] = {
                'title': rm['title'],
                'level': rm['level'],
                'readiness_pct': rm['readiness_pct'],
                'completed_skills': rm['completed_skills'][:10],
                'missing_skills': rm['missing_skills'][:8],
            }

        msg_lower = message.lower()
        looks_like_job = len(message) >= 60 and any(
            kw in msg_lower for kw in ['salary', 'lpa', 'hiring', 'fee', 'experience', 'company', 'apply', 'developer', 'engineer', 'offer', '@']
        )
        if looks_like_job:
            intel = self.intelligence_service.analyze_job_text(message)
            rep = intel['report']
            ctx['inline_job_analysis'] = {
                'job_title': rep.job_info.get('job_title'),
                'risk_level': rep.safety_analysis.get('risk_level'),
                'safety_score': rep.safety_analysis.get('job_safety_score'),
                'red_flags': rep.safety_analysis.get('red_flags', []),
                'trust_status': rep.trust_analysis.get('verification_status'),
                'expected_salary_range': rep.salary_analysis.get('expected_range_lpa'),
            }

        lpa_match = re.search(r'(\d+(?:\.\d+)?)\s*lpa', msg_lower)
        if lpa_match:
            ctc_lpa = float(lpa_match.group(1))
            if 1.0 <= ctc_lpa <= 300.0:
                fixed = ctc_lpa * 100000.0 * 0.90
                approx_in_hand = round((fixed * 0.86) / 12.0)
                ctx['ctc_estimate'] = {
                    'ctc_lpa': ctc_lpa,
                    'approx_monthly_in_hand_inr': approx_in_hand,
                }

        return ctx

    def chat(
        self,
        message: str,
        history: Optional[List[Dict[str, str]]] = None,
        user_id: Optional[int] = None,
        roadmap_slug: str = 'backend-python',
        roadmap_level: str = 'beginner',
    ) -> Dict[str, Any]:
        clean_msg = str(message or '').strip()
        if not clean_msg:
            return {'success': False, 'code': 'AGENT_INVALID_INPUT', 'error': 'Please enter a message for Worthy Career Coach.'}
        if len(clean_msg) > 2500:
            clean_msg = clean_msg[:2500]

        api_key = os.environ.get('LLM_API_KEY', '').strip()
        if not api_key:
            return {
                'success': False,
                'code': 'LLM_NOT_CONFIGURED',
                'error': 'Worthy AI is waiting for an LLM_API_KEY in .env (Groq, OpenRouter, or Gemini).'
            }

        grounded_ctx = self._build_grounded_context(
            message=clean_msg,
            user_id=user_id,
            roadmap_slug=roadmap_slug,
            roadmap_level=roadmap_level,
        )

        base_url = os.environ.get('LLM_BASE_URL', 'https://api.groq.com/openai/v1').rstrip('/')
        model = os.environ.get('LLM_MODEL', 'openai/gpt-oss-20b').strip()

        messages: List[Dict[str, str]] = [
            {'role': 'system', 'content': SYSTEM_PROMPT},
            {'role': 'system', 'content': f"Grounded Worthy Context:\n{json.dumps(grounded_ctx, ensure_ascii=False)}"},
        ]
        for turn in (history or [])[-8:]:
            role = turn.get('role')
            content = str(turn.get('content') or '').strip()[:1200]
            if role in ('user', 'assistant') and content:
                messages.append({'role': role, 'content': content})
        messages.append({'role': 'user', 'content': clean_msg})

        try:
            resp = requests.post(
                f"{base_url}/chat/completions",
                headers={
                    'Authorization': f"Bearer {api_key}",
                    'Content-Type': 'application/json',
                },
                json={
                    'model': model,
                    'messages': messages,
                    'temperature': 0.3,
                    'max_tokens': 1200,
                },
                timeout=20,
            )
            if resp.status_code == 401:
                return {'success': False, 'code': 'LLM_AUTH_ERROR', 'error': 'Configured LLM_API_KEY was rejected by the provider.'}
            if resp.status_code == 429:
                return {'success': False, 'code': 'LLM_RATE_LIMIT', 'error': 'LLM provider rate limit reached. Please try again in a few seconds.'}
            if resp.status_code != 200:
                return {'success': False, 'code': 'LLM_API_ERROR', 'error': f'LLM provider returned HTTP {resp.status_code}.'}

            payload = resp.json()
            choices = payload.get('choices') or []
            reply_text = choices[0].get('message', {}).get('content', '').strip() if choices else ''
            if not reply_text:
                return {'success': False, 'code': 'LLM_EMPTY_RESPONSE', 'error': 'LLM provider returned an empty response.'}

            return {
                'success': True,
                'reply': reply_text,
                'role': 'Worthy Career Coach & Platform Specialist',
                'model': model,
                'context_used': {
                    'has_resume': bool(grounded_ctx['resume_summary']),
                    'saved_checks_count': len(grounded_ctx['saved_checks']),
                    'inline_job_checked': bool(grounded_ctx['inline_job_analysis']),
                }
            }
        except requests.Timeout:
            return {'success': False, 'code': 'LLM_TIMEOUT', 'error': 'LLM provider timed out. Please try again.'}
        except Exception:
            return {'success': False, 'code': 'LLM_CONNECTION_ERROR', 'error': 'Unable to connect to the configured LLM API.'}
