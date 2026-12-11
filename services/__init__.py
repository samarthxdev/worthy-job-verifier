"""
services/__init__.py
====================
Package initialization for Job, Resume, Safety, Matching, Decision, Matrix, Explanation, Action, Passport, Feedback, Risk Memory, Salary Intelligence, External Verification & Universal Input Services.
Exports core domain objects, extractors, and service wrappers.
"""

from .job_schema import (
    NormalizedJob, JobAnalysisReport,
    COMPANY_SIZES, EXPERIENCE_LEVELS, DEGREES,
    JOB_TYPES, INDUSTRIES, EMAIL_DOMAINS, FREE_EMAILS,
    KNOWN_SUSPICIOUS_DOMAINS, KNOWN_CORPORATE_DOMAINS, classify_email_domain
)
from .candidate_schema import CandidateProfile, ResumeAnalysisReport, normalize_skill, SKILL_TAXONOMY_MAP
from .extractor import JobDescriptionParser
from .resume_parser import ResumeParserEngine
from .salary_service import SalaryPredictionService
from .fraud_service import FraudDetectionService
from .rule_engine import RuleEngineService
from .trust_service import CompanyTrustService
from .intelligence_service import JobIntelligenceService
from .resume_service import ResumeIntelligenceService
from .matching_service import JobMatchingService
from .decision_engine import ApplicationDecisionEngine
from .matrix_service import RiskFitMatrixService
from .explanation_engine import ExplanationEngineService
from .action_engine import ActionEngineService
from .feedback_store import JobFeedbackStore
from .risk_memory_service import RiskMemoryService
from .historical_salary_service import HistoricalSalaryService
from .external_verification_service import ExternalVerificationService
from .passport_service import JobPassportService
from .universal_input_service import UniversalInputRouter
from .auth_service import AuthService
from .ats_service import ATSCheckerService
from .resume_builder_service import ResumeBuilderService
from .roadmap_service import RoadmapService
from .agent_service import AIAgentService

__all__ = [
    'NormalizedJob',
    'JobAnalysisReport',
    'CandidateProfile',
    'ResumeAnalysisReport',
    'COMPANY_SIZES',
    'EXPERIENCE_LEVELS',
    'DEGREES',
    'JOB_TYPES',
    'INDUSTRIES',
    'EMAIL_DOMAINS',
    'FREE_EMAILS',
    'KNOWN_SUSPICIOUS_DOMAINS',
    'KNOWN_CORPORATE_DOMAINS',
    'classify_email_domain',
    'normalize_skill',
    'SKILL_TAXONOMY_MAP',
    'JobDescriptionParser',
    'ResumeParserEngine',
    'SalaryPredictionService',
    'FraudDetectionService',
    'RuleEngineService',
    'CompanyTrustService',
    'JobIntelligenceService',
    'ResumeIntelligenceService',
    'JobMatchingService',
    'ApplicationDecisionEngine',
    'RiskFitMatrixService',
    'ExplanationEngineService',
    'ActionEngineService',
    'JobFeedbackStore',
    'RiskMemoryService',
    'HistoricalSalaryService',
    'ExternalVerificationService',
    'JobPassportService',
    'UniversalInputRouter',
    'AuthService',
    'ATSCheckerService',
    'ResumeBuilderService',
    'RoadmapService',
    'AIAgentService'
]
