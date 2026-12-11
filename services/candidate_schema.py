"""
services/candidate_schema.py
=============================
Defines the CandidateProfile and ResumeAnalysisReport data structures for Stage 6.
Provides skill normalization mapping and field status tracking.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional

# Skill Normalization Map (Alias -> Canonical Skill Name)
SKILL_TAXONOMY_MAP = {
    'js': 'JavaScript',
    'javascript': 'JavaScript',
    'ts': 'TypeScript',
    'typescript': 'TypeScript',
    'py': 'Python',
    'python': 'Python',
    'ml': 'Machine Learning',
    'machine learning': 'Machine Learning',
    'machine-learning': 'Machine Learning',
    'dl': 'Deep Learning',
    'deep learning': 'Deep Learning',
    'cpp': 'C++',
    'c++': 'C++',
    'c#': 'C#',
    'csharp': 'C#',
    'react': 'React',
    'reactjs': 'React',
    'react.js': 'React',
    'node': 'Node.js',
    'nodejs': 'Node.js',
    'node.js': 'Node.js',
    'vue': 'Vue',
    'vuejs': 'Vue',
    'angular': 'Angular',
    'postgres': 'PostgreSQL',
    'postgresql': 'PostgreSQL',
    'mongo': 'MongoDB',
    'mongodb': 'MongoDB',
    'aws': 'AWS',
    'amazon web services': 'AWS',
    'gcp': 'GCP',
    'google cloud': 'GCP',
    'azure': 'Azure',
    'microsoft azure': 'Azure',
    'k8s': 'Kubernetes',
    'kubernetes': 'Kubernetes',
    'docker': 'Docker',
    'git': 'Git',
    'github': 'GitHub',
    'sklearn': 'Scikit-learn',
    'scikit-learn': 'Scikit-learn',
    'scikitlearn': 'Scikit-learn',
    'tf': 'TensorFlow',
    'tensorflow': 'TensorFlow',
    'pytorch': 'PyTorch',
    'sql': 'SQL',
    'mysql': 'MySQL'
}

def normalize_skill(skill_raw: str) -> str:
    """Normalizes a raw skill string to its canonical taxonomy form."""
    clean = skill_raw.strip().lower()
    return SKILL_TAXONOMY_MAP.get(clean, skill_raw.strip().title())

@dataclass
class CandidateProfile:
    """Normalized Candidate Profile structure produced by Stage 6 Resume Intelligence."""
    name: Optional[str] = "Candidate"
    email: Optional[str] = None
    phone: Optional[str] = None
    skills: List[str] = field(default_factory=list)
    years_of_experience: float = 0.0
    experience_level: str = "Entry Level"
    education: List[Dict[str, str]] = field(default_factory=list)
    job_titles: List[str] = field(default_factory=list)
    projects: List[str] = field(default_factory=list)
    certifications: List[str] = field(default_factory=list)
    keywords: List[str] = field(default_factory=list)
    raw_text: Optional[str] = None

    def __post_init__(self):
        # Deduplicate and normalize skills
        norm_skills = set()
        for s in self.skills:
            norm_skills.add(normalize_skill(s))
        self.skills = sorted(list(norm_skills))

        # Derive experience level string from years
        if self.years_of_experience >= 10.0:
            self.experience_level = "Executive"
        elif self.years_of_experience >= 5.0:
            self.experience_level = "Senior"
        elif self.years_of_experience >= 2.0:
            self.experience_level = "Mid Level"
        elif self.years_of_experience > 0.0:
            self.experience_level = "Entry Level"
        else:
            self.experience_level = "Entry Level"

    def to_dict(self) -> Dict[str, Any]:
        """Returns clean dictionary representation of Candidate Profile."""
        return {
            "name": self.name,
            "email": self.email,
            "phone": self.phone,
            "skills": self.skills,
            "years_of_experience": self.years_of_experience,
            "experience_level": self.experience_level,
            "education": self.education,
            "job_titles": self.job_titles,
            "projects": self.projects,
            "certifications": self.certifications,
            "keywords": self.keywords
        }

@dataclass
class ResumeAnalysisReport:
    """Analysis summary output returned by ResumeIntelligenceService."""
    success: bool
    candidate_profile: Dict[str, Any]
    extraction_status: Dict[str, str] # CONFIDENT / PARTIAL / MISSING
    sections_detected: List[str]
    summary_stats: Dict[str, int]
    error: Optional[str] = None
    raw_text: Optional[str] = None
