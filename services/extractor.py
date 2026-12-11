"""
services/extractor.py
======================
Regex and Heuristic-based Job Description Information Extraction Engine.
Extracts structured parameters from raw job text into a NormalizedJob dictionary.
"""

import re
from typing import Dict, Any, List, Tuple

# Domain & Keyword Mapping Patterns
COMPANY_SIZE_KEYWORDS = {
    'Enterprise': ['enterprise', 'multinational', 'fortune 500', 'global leader', '10000+ employees', '5000+ employees'],
    'Large': ['large enterprise', '1000+ employees', '500+ employees', 'corporate', 'established firm'],
    'Medium': ['mid-sized', 'medium', '100+ employees', '50+ employees', 'growing team'],
    'Small': ['startup', 'boutique', 'small team', 'seed-stage', '1-10 employees', 'bootstrapped']
}

EXPERIENCE_KEYWORDS = {
    'Executive': ['executive', 'director', 'vp', 'vice president', 'head of', '10+ years', '12+ years', '15+ years'],
    'Senior': ['senior', 'sr.', 'lead', 'principal', '5+ years', '6+ years', '7+ years', '8+ years'],
    'Mid Level': ['mid-level', 'mid level', 'intermediate', '2+ years', '3+ years', '4+ years', '3-5 years'],
    'Entry Level': ['entry level', 'junior', 'jr.', 'associate', 'fresher', '0-1 year', '1+ year', 'graduate'],
    'Internship': ['intern', 'internship', 'trainee', 'apprentice']
}

DEGREE_KEYWORDS = {
    'PhD': ['phd', 'ph.d', 'doctorate', 'doctoral'],
    'Master\'s': ['master', 'm.tech', 'mtech', 'm.s', 'ms', 'mca', 'm.sc', 'msc', 'mba'],
    'Bachelor\'s': ['bachelor', 'b.tech', 'btech', 'b.e', 'be', 'b.sc', 'bsc', 'bca', 'b.com', 'degree', 'undergraduate'],
    'Diploma': ['diploma', 'polytechnic'],
    'High School': ['high school', '12th', '12th pass', 'secondary', 'pass']
}

JOB_TYPE_KEYWORDS = {
    'Contract': ['contract', 'contractual', 'temporary', 'freelance/contract'],
    'Freelance': ['freelance', 'freelancer', 'gig', 'consultant'],
    'Part-Time': ['part time', 'part-time', 'half-day'],
    'Internship': ['internship', 'intern', 'stipend'],
    'Full-Time': ['full time', 'full-time', 'permanent', 'regular']
}

INDUSTRY_KEYWORDS = {
    'Information Technology': ['it', 'software', 'technology', 'tech', 'computer', 'developer', 'engineering', 'saas', 'data', 'cloud', 'ai', 'cybersecurity'],
    'Finance': ['finance', 'banking', 'fintech', 'accounting', 'investment', 'audit', 'tax'],
    'Healthcare': ['healthcare', 'health', 'medical', 'pharma', 'biotech', 'clinical', 'hospital'],
    'Education': ['education', 'edtech', 'teaching', 'academic', 'school', 'university', 'learning'],
    'Manufacturing': ['manufacturing', 'factory', 'production', 'automobile', 'industrial'],
    'Retail': ['retail', 'e-commerce', 'ecommerce', 'store', 'consumer goods', 'fmcg'],
    'Consulting': ['consulting', 'advisory', 'strategy', 'business analyst'],
    'Media': ['media', 'entertainment', 'journalism', 'content', 'broadcasting', 'publishing'],
    'Telecommunications': ['telecom', 'telecommunications', 'network', 'wireless', '5g'],
    'Automotive': ['automotive', 'vehicle', 'automobiles', 'ev']
}

SKILL_VOCABULARY = [
    'Python', 'Java', 'C++', 'C#', 'JavaScript', 'TypeScript', 'React', 'Angular', 'Vue',
    'Node.js', 'Express', 'Django', 'Flask', 'HTML', 'CSS', 'SQL', 'MySQL', 'PostgreSQL',
    'MongoDB', 'Redis', 'AWS', 'Azure', 'GCP', 'Docker', 'Kubernetes', 'Git', 'GitHub',
    'Machine Learning', 'Deep Learning', 'Data Analysis', 'Pandas', 'NumPy', 'Scikit-learn',
    'TensorFlow', 'PyTorch', 'REST API', 'GraphQL', 'Linux', 'Agile', 'Scrum', 'DevOps',
    'Cybersecurity', 'Communication', 'Leadership', 'Excel', 'Tableau', 'Power BI'
]

class JobDescriptionParser:
    """Parses raw unstructured job text into structured fields with confidence tracking."""

    def parse(self, text: str) -> Dict[str, Any]:
        text_lower = text.lower()
        extracted = {}
        fields_status = {}

        # 1. Extract Salary
        salary_val, sal_status = self._extract_salary(text)
        extracted['salary'] = salary_val
        fields_status['salary'] = sal_status

        # 2. Extract Company Size
        comp_size, cs_status = self._extract_keyword(text_lower, COMPANY_SIZE_KEYWORDS, 'Medium')
        extracted['company_size'] = comp_size
        fields_status['company_size'] = cs_status

        # 3. Extract Experience
        exp, exp_status = self._extract_keyword(text_lower, EXPERIENCE_KEYWORDS, 'Entry Level')
        extracted['experience'] = exp
        fields_status['experience'] = exp_status

        # 4. Extract Degree
        degree, deg_status = self._extract_keyword(text_lower, DEGREE_KEYWORDS, "Bachelor's")
        extracted['degree'] = degree
        fields_status['degree'] = deg_status

        # 5. Extract Job Type
        jtype, jt_status = self._extract_keyword(text_lower, JOB_TYPE_KEYWORDS, 'Full-Time')
        extracted['job_type'] = jtype
        fields_status['job_type'] = jt_status

        # 6. Extract Industry
        industry, ind_status = self._extract_keyword(text_lower, INDUSTRY_KEYWORDS, 'Information Technology')
        extracted['industry'] = industry
        fields_status['industry'] = ind_status

        # 7. Extract Work Setup (Remote vs Onsite)
        remote_val, rem_status = self._extract_remote(text_lower)
        extracted['remote'] = remote_val
        fields_status['remote'] = rem_status

        # 8. Extract Email Domain & Security Signals
        email_domain, has_site, has_logo, app_fee, urgent, sec_status = self._extract_security_signals(text, text_lower)
        extracted['email_domain'] = email_domain
        extracted['has_website'] = has_site
        extracted['has_logo'] = has_logo
        extracted['application_fee'] = app_fee
        extracted['urgent_hiring'] = urgent
        fields_status['email_domain'] = sec_status['email_domain']
        fields_status['application_fee'] = sec_status['application_fee']
        fields_status['urgent_hiring'] = sec_status['urgent_hiring']

        # 9. Extract Skills
        skills_str, skills_status = self._extract_skills(text)
        extracted['skills'] = skills_str
        fields_status['skills'] = skills_status

        # 10. Extract Job Title & Company Name
        title, company = self._extract_title_company(text)
        extracted['job_title'] = title
        extracted['company_name'] = company
        extracted['raw_description'] = text

        return {
            'extracted_fields': extracted,
            'fields_status': fields_status
        }

    def _extract_salary(self, text: str) -> Tuple[float, str]:
        """Extracts salary using regex patterns (LPA, INR, USD, annual range)."""
        # Pattern 1: LPA format e.g. "8-12 LPA", "10 LPA", "Rs. 6.5 LPA"
        lpa_match = re.search(r'(?:rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*(?:-|to)?\s*(\d+(?:\.\d+)?)?\s*lpa', text, re.IGNORECASE)
        if lpa_match:
            g1, g2 = lpa_match.group(1), lpa_match.group(2)
            val = float(g2) if g2 else float(g1)
            return val * 100000.0, "CONFIDENT"

        # Pattern 2: Monthly salary e.g. "50,000 per month", "50000 per month", "30k/month"
        monthly_match = re.search(r'(?:rs\.?|inr|₹)?\s*([\d,]+)\s*k?\s*(?:per month|/month|pm)', text, re.IGNORECASE)
        if monthly_match:
            raw_val = float(monthly_match.group(1).replace(',', ''))
            if raw_val < 1000:
                raw_val *= 1000
            return raw_val * 12.0, "INFERRED"

        # Pattern 3: Numerical Indian Rupees e.g. "Rs. 6,00,000", "INR 800000", "₹ 500000"
        inr_match = re.search(r'(?:rs\.?|inr|₹)\s*([\d,]+)', text, re.IGNORECASE)
        if inr_match:
            raw_num = inr_match.group(1).replace(',', '')
            if len(raw_num) >= 5:
                return float(raw_num), "CONFIDENT"

        return 500000.0, "MISSING"

    def _extract_keyword(self, text_lower: str, mapping: Dict[str, List[str]], default_val: str) -> Tuple[str, str]:
        for category, keywords in mapping.items():
            for kw in keywords:
                if kw in text_lower:
                    return category, "CONFIDENT"
        return default_val, "MISSING"

    def _extract_remote(self, text_lower: str) -> Tuple[int, str]:
        if any(w in text_lower for w in ['remote', 'work from home', 'wfh', 'virtual', 'anywhere']):
            return 1, "CONFIDENT"
        if any(w in text_lower for w in ['onsite', 'in-office', 'in office', 'location:', 'office-based']):
            return 0, "CONFIDENT"
        return 0, "MISSING"

    def _extract_security_signals(self, text: str, text_lower: str) -> Tuple[str, int, int, int, int, Dict[str, str]]:
        # Email extraction
        email_match = re.search(r'[a-zA-Z0-9._%+-]+@([a-zA-Z0-9.-]+\.[a-zA-Z]{2,})', text)
        email_domain = "company.com"
        email_status = "MISSING"
        if email_match:
            email_domain = email_match.group(1).lower()
            email_status = "CONFIDENT"

        # Website check
        has_site = 1 if ('http' in text_lower or 'www.' in text_lower or '.com' in text_lower) else 0

        # Application fee check
        has_fee = 0
        fee_status = "MISSING"
        if any(w in text_lower for w in ['application fee', 'registration fee', 'processing fee', 'refundable deposit', 'pay rs', 'pay INR']):
            has_fee = 1
            fee_status = "CONFIDENT"

        # Urgent hiring check
        has_urgent = 0
        urgent_status = "MISSING"
        if any(w in text_lower for w in ['urgent', 'urgently hiring', 'immediate joining', 'start immediately']):
            has_urgent = 1
            urgent_status = "CONFIDENT"

        sec_status = {
            'email_domain': email_status,
            'application_fee': fee_status,
            'urgent_hiring': urgent_status
        }
        return email_domain, has_site, 1, has_fee, has_urgent, sec_status

    def _extract_skills(self, text: str) -> Tuple[str, str]:
        found_skills = []
        for skill in SKILL_VOCABULARY:
            if re.search(r'\b' + re.escape(skill) + r'\b', text, re.IGNORECASE):
                found_skills.append(skill)

        if found_skills:
            return ", ".join(found_skills), "CONFIDENT"
        return "Not specified", "MISSING"

    def _extract_title_company(self, text: str) -> Tuple[str, str]:
        title_match = re.search(r'(?:position|job\s*title|role)\s*:\s*([^\n]+)', text, re.IGNORECASE)
        if title_match:
            title = title_match.group(1).strip()
        else:
            noise_re = re.compile(r'^(?:\d{1,2}:\d{2}|\d+%|\d+|home|my\s*network|notifications|video|jobs|kb/s)$', re.IGNORECASE)
            lines = [
                line.strip() for line in text.split('\n')
                if line.strip() and len(line.strip()) >= 4 and not noise_re.match(line.strip())
            ]
            title = lines[0] if lines else "Software Engineer"
            title = re.sub(r'^(?:urgent\s*hiring\s*:\s*)', '', title, flags=re.IGNORECASE).strip()

        company = "Not specified"
        comp_match = re.search(r'(?:company|organization|employer)\s*:\s*([^\n,]+)', text, re.IGNORECASE)
        if comp_match:
            company = comp_match.group(1).strip()

        return title[:80], company[:60]
