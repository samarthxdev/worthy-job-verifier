"""
services/job_schema.py
======================
Data schemas and constants for Normalized Job representation and Intelligence Reports.
Stage 4 Unified Safety Engine Data Models.
"""

import numpy as np
import pandas as pd
from dataclasses import dataclass
from typing import Dict, List, Any, Optional

# Validated Categorical Value Maps (Stage 1-4)
COMPANY_SIZES = {
    'Small': 0, 'Medium': 1, 'Large': 2, 'Enterprise': 3
}

EXPERIENCE_LEVELS = {
    'Entry Level': 0, 'Mid Level': 1, 'Senior': 2, 'Executive': 3
}

DEGREES = {
    'High School': 0, 'Diploma': 1, "Bachelor's": 2, "Master's": 3, 'PhD': 4
}

JOB_TYPES = {
    'Full-Time': 0, 'Part-Time': 1, 'Contract': 2, 'Internship': 3
}

INDUSTRIES = {
    'Information Technology': 0, 'Finance & Banking': 1, 'Healthcare': 2,
    'Education': 3, 'Retail & E-commerce': 4, 'Manufacturing': 5
}

EMAIL_DOMAINS = {
    'company.com': 0, 'gmail.com': 1, 'yahoo.com': 2,
    'hotmail.com': 3, 'outlook.com': 4, 'other_public.com': 5
}

FREE_EMAILS = {'gmail.com', 'yahoo.com', 'hotmail.com', 'outlook.com', 'other_public.com'}

FEATURE_COLUMNS = [
    'Company_Size', 'Experience', 'Degree', 'Job_Type', 'Industry',
    'Remote', 'Has_Company_Website', 'Has_Company_Logo',
    'Email_Domain', 'Application_Fee', 'Urgent_Hiring'
]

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
    salary: float = 500000.0
    skills: str = "Not specified"
    job_title: str = "Software Engineer"
    company_name: str = "TechCorp"
    raw_description: Optional[str] = None

    def __post_init__(self):
        # Normalize and validate categorical string values
        self.company_size = self.company_size if self.company_size in COMPANY_SIZES else "Medium"
        self.experience = self.experience if self.experience in EXPERIENCE_LEVELS else "Entry Level"
        self.degree = self.degree if self.degree in DEGREES else "Bachelor's"
        self.job_type = self.job_type if self.job_type in JOB_TYPES else "Full-Time"
        self.industry = self.industry if self.industry in INDUSTRIES else "Information Technology"
        self.email_domain = self.email_domain if self.email_domain in EMAIL_DOMAINS else "company.com"

        # Normalize binary flags (0 or 1)
        self.remote = 1 if int(self.remote) in [1, True] else 0
        self.has_website = 1 if int(self.has_website) in [1, True] else 0
        self.has_logo = 1 if int(self.has_logo) in [1, True] else 0
        self.application_fee = 1 if int(self.application_fee) in [1, True] else 0
        self.urgent_hiring = 1 if int(self.urgent_hiring) in [1, True] else 0

        # Validate salary
        try:
            self.salary = float(self.salary)
            if self.salary < 0:
                self.salary = 0.0
        except (ValueError, TypeError):
            self.salary = 500000.0

    def to_feature_vector(self) -> np.ndarray:
        """Returns 2D NumPy array matching 11 ML features."""
        comp_size_val = COMPANY_SIZES[self.company_size]
        exp_val = EXPERIENCE_LEVELS[self.experience]
        degree_val = DEGREES[self.degree]
        jtype_val = JOB_TYPES[self.job_type]
        ind_val = INDUSTRIES[self.industry]
        email_val = EMAIL_DOMAINS[self.email_domain]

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
            salary=data.get('salary', 500000.0),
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
