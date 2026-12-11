"""
services/job_schema.py
======================
Data schemas and constants for Normalized Job representation and Intelligence Reports.
Stage 4 Unified Safety Engine Data Models.
Calibrated to match exact training-time LabelEncoder artifacts from label_encoders.pkl.
"""

import numpy as np
import pandas as pd
from dataclasses import dataclass
from typing import Dict, List, Any, Optional

# ==============================================================================
# Exact Categorical Value Maps (Synchronized with label_encoders.pkl)
# ==============================================================================

COMPANY_SIZES = {
    'Enterprise': 0,
    'Large': 1,
    'Medium': 2,
    'Small': 3
}

EXPERIENCE_LEVELS = {
    'Entry Level': 0,
    'Executive': 1,
    'Internship': 2,
    'Mid Level': 3,
    'Senior': 4
}

DEGREES = {
    "Bachelor's": 0,
    'Diploma': 1,
    'High School': 2,
    "Master's": 3,
    'PhD': 4
}

JOB_TYPES = {
    'Contract': 0,
    'Freelance': 1,
    'Full-Time': 2,
    'Internship': 3,
    'Part-Time': 4
}

INDUSTRIES = {
    'Automotive': 0,
    'Consulting': 1,
    'Education': 2,
    'Finance': 3,
    'Healthcare': 4,
    'Information Technology': 5,
    'Manufacturing': 6,
    'Media': 7,
    'Retail': 8,
    'Telecommunications': 9
}

EMAIL_DOMAINS = {
    'company.com': 0,
    'gmail.com': 1,
    'hire-now.net': 2,
    'hotmail.com': 3,
    'hr-solutions.com': 4,
    'innovate.com': 5,
    'jobs-apply.com': 6,
    'outlook.com': 7,
    'techcorp.com': 8,
    'yahoo.com': 9
}

# ==============================================================================
# Security & Domain Classification Maps
# ==============================================================================

# Known scam / high-risk recruitment domains identified in dataset & security rules
KNOWN_SUSPICIOUS_DOMAINS = {
    'hire-now.net',
    'jobs-apply.com'
}

# Standard free / public webmail providers
FREE_EMAILS = {
    'gmail.com',
    'yahoo.com',
    'hotmail.com',
    'outlook.com',
    'other_public.com',
    'protonmail.com',
    'icloud.com',
    'mail.com',
    'zoho.com',
    'aol.com',
    'yandex.com'
}

# Verified corporate domains from training corpus
KNOWN_CORPORATE_DOMAINS = {
    'company.com',
    'techcorp.com',
    'innovate.com',
    'hr-solutions.com'
}

def classify_email_domain(domain: Optional[str]) -> str:
    """
    Classifies an email domain into a security category.
    
    Returns one of:
    - 'MISSING': empty or None
    - 'KNOWN_SUSPICIOUS': hire-now.net, jobs-apply.com, etc.
    - 'FREE_PROVIDER': gmail.com, yahoo.com, hotmail.com, etc.
    - 'VERIFIED_CORPORATE': known legitimate corporate domains from training/registry
    - 'UNKNOWN_UNVERIFIED': any other domain not explicitly verified
    """
    if not domain or not str(domain).strip():
        return 'MISSING'
    d = str(domain).lower().strip()
    if '@' in d:
        d = d.split('@')[-1].strip()
    d = d.replace('mailto:', '').strip('/')
    if not d:
        return 'MISSING'
    if d in KNOWN_SUSPICIOUS_DOMAINS:
        return 'KNOWN_SUSPICIOUS'
    if d in FREE_EMAILS:
        return 'FREE_PROVIDER'
    if d in KNOWN_CORPORATE_DOMAINS:
        return 'VERIFIED_CORPORATE'
    return 'UNKNOWN_UNVERIFIED'

# ==============================================================================
# Input Aliases & Normalization Mappings
# ==============================================================================

COMPANY_SIZE_ALIASES = {
    'enterprise': 'Enterprise',
    'large': 'Large',
    'medium': 'Medium',
    'mid-sized': 'Medium',
    'small': 'Small',
    'startup': 'Small'
}

EXPERIENCE_ALIASES = {
    'entry level': 'Entry Level',
    'entry-level': 'Entry Level',
    'fresher': 'Entry Level',
    'junior': 'Entry Level',
    'executive': 'Executive',
    'director': 'Executive',
    'internship': 'Internship',
    'intern': 'Internship',
    'mid level': 'Mid Level',
    'mid-level': 'Mid Level',
    'intermediate': 'Mid Level',
    'senior': 'Senior',
    'lead': 'Senior'
}

DEGREE_ALIASES = {
    "bachelor's": "Bachelor's",
    'bachelors': "Bachelor's",
    'bachelor': "Bachelor's",
    'b.tech': "Bachelor's",
    'btech': "Bachelor's",
    'b.e': "Bachelor's",
    'b.sc': "Bachelor's",
    'bsc': "Bachelor's",
    'undergraduate': "Bachelor's",
    'diploma': 'Diploma',
    'high school': 'High School',
    '12th': 'High School',
    'secondary': 'High School',
    "master's": "Master's",
    'masters': "Master's",
    'master': "Master's",
    'm.tech': "Master's",
    'mtech': "Master's",
    'mba': "Master's",
    'm.sc': "Master's",
    'msc': "Master's",
    'phd': 'PhD',
    'ph.d': 'PhD',
    'doctorate': 'PhD'
}

JOB_TYPE_ALIASES = {
    'contract': 'Contract',
    'freelance': 'Freelance',
    'full-time': 'Full-Time',
    'full time': 'Full-Time',
    'internship': 'Internship',
    'part-time': 'Part-Time',
    'part time': 'Part-Time'
}

INDUSTRY_ALIASES = {
    'information technology': 'Information Technology',
    'it': 'Information Technology',
    'software': 'Information Technology',
    'tech': 'Information Technology',
    'finance': 'Finance',
    'finance & banking': 'Finance',
    'banking': 'Finance',
    'fintech': 'Finance',
    'healthcare': 'Healthcare',
    'health': 'Healthcare',
    'medical': 'Healthcare',
    'education': 'Education',
    'edtech': 'Education',
    'manufacturing': 'Manufacturing',
    'retail': 'Retail',
    'retail & e-commerce': 'Retail',
    'ecommerce': 'Retail',
    'e-commerce': 'Retail',
    'consulting': 'Consulting',
    'telecommunications': 'Telecommunications',
    'telecom': 'Telecommunications',
    'media': 'Media',
    'automotive': 'Automotive'
}

FEATURE_COLUMNS = [
    'Company_Size', 'Experience', 'Degree', 'Job_Type', 'Industry',
    'Remote', 'Has_Company_Website', 'Has_Company_Logo',
    'Email_Domain', 'Application_Fee', 'Urgent_Hiring'
]

# ==============================================================================
# Domain Models
# ==============================================================================

@dataclass
class NormalizedJob:
    """Normalized Job Object used consistently across services."""
    company_size: str = "Medium"
    experience: str = "Entry Level"
    degree: str = "Bachelor's"
    job_type: str = "Full-Time"
    industry: str = "Information Technology"
    remote: int = 0
    has_website: int = 1
    has_logo: int = 1
    email_domain: str = "company.com"
    application_fee: int = 0
    urgent_hiring: int = 0
    salary: Optional[float] = None
    salary_disclosed: bool = False
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    skills: str = "Not specified"
    job_title: str = "Software Engineer"
    company_name: str = "TechCorp"
    raw_description: Optional[str] = None

    def __post_init__(self):
        # Canonicalize categorical string values using aliases or exact match
        cs_lower = str(self.company_size).strip().lower()
        self.company_size = COMPANY_SIZE_ALIASES.get(cs_lower, self.company_size if self.company_size in COMPANY_SIZES else "Medium")

        exp_lower = str(self.experience).strip().lower()
        self.experience = EXPERIENCE_ALIASES.get(exp_lower, self.experience if self.experience in EXPERIENCE_LEVELS else "Entry Level")

        deg_lower = str(self.degree).strip().lower()
        self.degree = DEGREE_ALIASES.get(deg_lower, self.degree if self.degree in DEGREES else "Bachelor's")

        jt_lower = str(self.job_type).strip().lower()
        self.job_type = JOB_TYPE_ALIASES.get(jt_lower, self.job_type if self.job_type in JOB_TYPES else "Full-Time")

        ind_lower = str(self.industry).strip().lower()
        self.industry = INDUSTRY_ALIASES.get(ind_lower, self.industry if self.industry in INDUSTRIES else "Information Technology")

        # Preserve original email domain; clean leading @ or mailto:
        if self.email_domain:
            ed = str(self.email_domain).lower().strip()
            if '@' in ed:
                ed = ed.split('@')[-1].strip()
            self.email_domain = ed.replace('mailto:', '').strip('/')
        else:
            self.email_domain = ""

        # Normalize binary flags (0 or 1)
        self.remote = 1 if int(self.remote) in [1, True] else 0
        self.has_website = 1 if int(self.has_website) in [1, True] else 0
        self.has_logo = 1 if int(self.has_logo) in [1, True] else 0
        self.application_fee = 1 if int(self.application_fee) in [1, True] else 0
        self.urgent_hiring = 1 if int(self.urgent_hiring) in [1, True] else 0

        # Validate salary & disclosure status
        if self.salary is not None:
            try:
                val = float(self.salary)
                if val > 0:
                    self.salary = val
                    if not hasattr(self, 'salary_disclosed') or self.salary_disclosed is None:
                        self.salary_disclosed = True
                else:
                    self.salary = 0.0
                    self.salary_disclosed = False
            except (ValueError, TypeError):
                self.salary = None
                self.salary_disclosed = False
        else:
            self.salary = None
            self.salary_disclosed = False

    def to_feature_vector(self) -> np.ndarray:
        """Returns 2D NumPy array matching 11 ML features with strict training encodings."""
        comp_size_val = COMPANY_SIZES.get(self.company_size, COMPANY_SIZES['Medium'])
        exp_val = EXPERIENCE_LEVELS.get(self.experience, EXPERIENCE_LEVELS['Entry Level'])
        degree_val = DEGREES.get(self.degree, DEGREES["Bachelor's"])
        jtype_val = JOB_TYPES.get(self.job_type, JOB_TYPES['Full-Time'])
        ind_val = INDUSTRIES.get(self.industry, INDUSTRIES['Information Technology'])

        # Email domain encoding: map known domains to exact index, unverified/unknown safely
        if self.email_domain in EMAIL_DOMAINS:
            email_val = EMAIL_DOMAINS[self.email_domain]
        else:
            dom_cat = classify_email_domain(self.email_domain)
            if dom_cat == 'KNOWN_SUSPICIOUS':
                email_val = EMAIL_DOMAINS['jobs-apply.com']  # 6
            elif dom_cat == 'FREE_PROVIDER':
                email_val = EMAIL_DOMAINS['gmail.com']       # 1
            else:
                # Unknown / unverified domain: map to training distribution mode (yahoo.com: 9)
                email_val = EMAIL_DOMAINS['yahoo.com']       # 9

        return np.array([[
            comp_size_val, exp_val, degree_val, jtype_val, ind_val,
            self.remote, self.has_website, self.has_logo,
            email_val, self.application_fee, self.urgent_hiring
        ]])

    def to_feature_dataframe(self) -> pd.DataFrame:
        """Returns Pandas DataFrame with column names."""
        vec = self.to_feature_vector()
        return pd.DataFrame(vec, columns=FEATURE_COLUMNS)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "NormalizedJob":
        """Constructs NormalizedJob from raw dictionary input."""
        raw_sal = data.get('salary', None)
        raw_disclosed = data.get('salary_disclosed', None)
        fields_status = data.get('fields_status', {})

        salary_val = None
        is_disclosed = False

        if raw_sal is not None:
            try:
                parsed_sal = float(raw_sal)
                if parsed_sal > 0:
                    salary_val = parsed_sal
                    if fields_status.get('salary') == 'MISSING':
                        is_disclosed = False
                    elif raw_disclosed is not None:
                        is_disclosed = bool(raw_disclosed)
                    else:
                        is_disclosed = True
                else:
                    salary_val = 0.0
                    is_disclosed = False
            except (ValueError, TypeError):
                salary_val = None
                is_disclosed = False
        elif raw_disclosed is not None:
            is_disclosed = bool(raw_disclosed)

        return cls(
            company_size=data.get('company_size', 'Medium'),
            experience=data.get('experience', 'Entry Level'),
            degree=data.get('degree', "Bachelor's"),
            job_type=data.get('job_type', 'Full-Time'),
            industry=data.get('industry', 'Information Technology'),
            remote=data.get('remote', 0),
            has_website=data.get('has_website', data.get('has_site', 1)),
            has_logo=data.get('has_logo', 1),
            email_domain=data.get('email_domain', 'company.com'),
            application_fee=data.get('application_fee', data.get('app_fee', 0)),
            urgent_hiring=data.get('urgent_hiring', data.get('urgent', 0)),
            salary=salary_val,
            salary_disclosed=is_disclosed,
            salary_min=data.get('salary_min'),
            salary_max=data.get('salary_max'),
            skills=data.get('skills', 'Not specified'),
            job_title=data.get('job_title') or 'Software Engineer',
            company_name=data.get('company_name') or 'TechCorp',
            raw_description=data.get('raw_description', None)
        )

@dataclass
class JobAnalysisReport:
    """Unified response object returned by JobIntelligenceService."""
    success: bool
    job_info: Dict[str, Any]
    salary_analysis: Dict[str, Any]
    safety_analysis: Dict[str, Any]
    trust_analysis: Dict[str, Any]
    rule_analysis: Dict[str, Any]
