"""
services/external_verification_service.py
=========================================
Phase 9 External Verification & Evidence Service for JobGuard.

Provides independent verification of job/company claims against public web endpoints.

Principles:
1. Every claim returns (CLAIM, SOURCE, OBSERVATION, VERIFICATION_STATUS).
2. Standard Statuses: VERIFIED, PARTIALLY_VERIFIED, NOT_VERIFIED, CONTRADICTED, UNAVAILABLE.
3. Strict SSRF Protection: Blocks localhost (127.0.0.1, ::1), private IP ranges (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, 169.254.0.0/16), file://, javascript: URLs.
4. Bounded HTTP Probes: Strict 2.5s timeouts, max 100KB payload limit, no unsafe redirects.
5. Technical failures (timeouts, 403, 500, unreachable domains) map strictly to UNAVAILABLE (never Fake).
6. Non-Defamatory: No accusation of fraud; focuses on clear factual observation.
"""

import re
import socket
import ipaddress
import urllib.request
import urllib.parse
import ssl
import time
from typing import Dict, List, Any, Optional, Tuple
from .job_schema import FREE_EMAILS, KNOWN_SUSPICIOUS_DOMAINS, classify_email_domain

PRIVATE_NETWORKS = [
    ipaddress.ip_network('127.0.0.0/8'),
    ipaddress.ip_network('10.0.0.0/8'),
    ipaddress.ip_network('172.16.0.0/12'),
    ipaddress.ip_network('192.168.0.0/16'),
    ipaddress.ip_network('169.254.0.0/16'),
    ipaddress.ip_network('::1/128'),
    ipaddress.ip_network('fc00::/7'),
    ipaddress.ip_network('fe80::/10')
]

class ExternalVerificationService:
    """Independent verification engine for company domains, career portals, and job claims."""

    def __init__(self, cache_ttl_seconds: int = 86400):
        self.cache_ttl = cache_ttl_seconds
        self._verification_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}

    def is_safe_url(self, raw_url: str) -> Tuple[bool, str]:
        """
        Validates URL scheme and checks IP resolution against SSRF / private network access.
        Returns: (is_safe, reason_or_normalized_url)
        """
        if not raw_url or not isinstance(raw_url, str):
            return False, "Invalid or empty URL."

        url = raw_url.strip()

        # Check explicit scheme before prepending
        if re.match(r'^[a-zA-Z][a-zA-Z0-9+\-.]*://', url):
            scheme = url.split('://')[0].lower()
            if scheme not in ['http', 'https']:
                return False, f"Forbidden URL scheme '{scheme}'. Only http and https allowed."

        if not url.startswith(('http://', 'https://')):
            url = 'https://' + url

        try:
            parsed = urllib.parse.urlparse(url)
        except Exception:
            return False, "Malformed URL format."

        if parsed.scheme not in ['http', 'https']:
            return False, f"Forbidden URL scheme '{parsed.scheme}'. Only http and https allowed."

        hostname = parsed.hostname
        if not hostname:
            return False, "Missing hostname in URL."

        # Block localhost strings explicitly
        if hostname.lower() in ['localhost', 'localhost.localdomain', 'loopback', '127.0.0.1', '::1']:
            return False, "Blocked: Access to localhost is forbidden."

        # Resolve IP and verify against private network ranges
        try:
            addr_info = socket.getaddrinfo(hostname, None)
            for family, socktype, proto, canonname, sockaddr in addr_info:
                ip_str = sockaddr[0]
                ip_obj = ipaddress.ip_address(ip_str)
                for priv_net in PRIVATE_NETWORKS:
                    if ip_obj in priv_net:
                        return False, f"Blocked: Resolved IP {ip_str} belongs to private/internal network."
        except socket.gaierror:
            return False, f"Domain name '{hostname}' could not be resolved by DNS."
        except Exception as e:
            return False, f"DNS Resolution Error: {str(e)}"

        return True, url

    def open_safe_url(self, req: urllib.request.Request, timeout: float = 2.5, context: Optional[ssl.SSLContext] = None):
        """Opens an HTTP/HTTPS URL while validating every redirect target against SSRF."""
        verifier = self

        class SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req_obj, fp, code, msg, headers, newurl):
                abs_url = urllib.parse.urljoin(req_obj.full_url, newurl)
                safe, reason = verifier.is_safe_url(abs_url)
                if not safe:
                    raise urllib.error.URLError(f"Redirect blocked: {reason}")
                return super().redirect_request(req_obj, fp, code, msg, headers, newurl)

        ssl_ctx = context or ssl.create_default_context()
        opener = urllib.request.build_opener(
            SafeRedirectHandler(),
            urllib.request.HTTPSHandler(context=ssl_ctx)
        )
        return opener.open(req, timeout=timeout)

    def probe_http_target(self, url: str, timeout: float = 2.5) -> Dict[str, Any]:
        """
        Performs bounded HTTP GET probe with strict timeout and payload limit.
        Returns probe summary dictionary.
        """
        is_safe, target_or_reason = self.is_safe_url(url)
        if not is_safe:
            return {
                "success": False,
                "status_code": None,
                "reason": target_or_reason,
                "content_preview": "",
                "is_ssrf_blocked": "Blocked:" in target_or_reason
            }

        safe_url = target_or_reason

        req = urllib.request.Request(
            safe_url,
            headers={
                'User-Agent': 'JobGuard-Verifier/1.0 (Public Claim Verification Engine; +https://jobguard.platform)',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8'
            }
        )

        ctx = ssl.create_default_context()

        start_time = time.time()
        try:
            with self.open_safe_url(req, timeout=timeout, context=ctx) as response:
                status_code = response.getcode()
                raw_bytes = response.read(102400)  # Read max 100KB
                content_text = raw_bytes.decode('utf-8', errors='ignore')
                elapsed = time.time() - start_time

                return {
                    "success": True,
                    "status_code": status_code,
                    "final_url": response.geturl(),
                    "content_preview": content_text[:5000],
                    "response_time_sec": round(elapsed, 2),
                    "reason": "OK"
                }
        except urllib.error.HTTPError as e:
            return {
                "success": False,
                "status_code": e.code,
                "reason": f"HTTP Error {e.code}: {e.reason}",
                "content_preview": ""
            }
        except urllib.error.URLError as e:
            return {
                "success": False,
                "status_code": None,
                "reason": f"Network / Host Reachability Error: {str(e.reason)}",
                "content_preview": ""
            }
        except socket.timeout:
            return {
                "success": False,
                "status_code": None,
                "reason": f"Connection timed out after {timeout} seconds.",
                "content_preview": ""
            }
        except Exception as e:
            return {
                "success": False,
                "status_code": None,
                "reason": f"Unexpected Connection Error: {str(e)}",
                "content_preview": ""
            }

    def verify_company_and_job(self, job_info: Dict[str, Any], advertised_salary_text: Optional[str] = None) -> Dict[str, Any]:
        """
        Main verification entry point for a job posting.
        Runs company domain check, email consistency check, and official portal check.
        """
        company_name = (job_info.get('company_name') or 'TechCorp').strip()
        job_title = (job_info.get('job_title') or 'Software Engineer').strip()
        location = (job_info.get('location') or 'Remote').strip()
        email_domain = (job_info.get('email_domain') or 'company.com').strip().lower()
        has_website_flag = job_info.get('has_website', 1)

        # Cache Lookup
        cache_key = f"{company_name}|{job_title}|{email_domain}".lower()
        now = time.time()
        if cache_key in self._verification_cache:
            ts, cached_res = self._verification_cache[cache_key]
            if now - ts < self.cache_ttl:
                return cached_res

        evidence_items: List[Dict[str, Any]] = []
        contradictions: List[Dict[str, Any]] = []

        # 1. Email Domain Consistency Check
        dom_cat = classify_email_domain(email_domain)
        if dom_cat == "KNOWN_SUSPICIOUS":
            email_status = "CONTRADICTED"
            email_obs = f"Contact email domain ({email_domain}) is a known fraudulent / recruitment scam domain."
            email_claim = "Recruiter uses an official corporate email domain."
            recruiter_type = "SUSPICIOUS / UNVERIFIED ENTITY"
        elif dom_cat in ["FREE_PROVIDER", "MISSING"]:
            email_status = "PARTIALLY_VERIFIED"
            email_obs = f"Contact email domain ({email_domain}) uses a free public email provider."
            email_claim = "Recruiter uses an official corporate email domain."
            recruiter_type = "RECRUITER / RECRUITMENT AGENCY"
        elif dom_cat == "UNKNOWN_UNVERIFIED":
            email_status = "NOT_VERIFIED"
            email_obs = f"Contact email domain ({email_domain}) is an unverified domain not confirmed as an official corporate domain."
            email_claim = "Recruiter email domain corresponds to company."
            recruiter_type = "UNVERIFIED THIRD-PARTY"
        else:
            email_claim = "Recruiter email domain corresponds to company."
            # Check domain name similarity
            clean_comp = re.sub(r'[^a-zA-Z0-9]', '', company_name.lower())
            clean_dom = email_domain.split('.')[0]
            if clean_dom in clean_comp or clean_comp in clean_dom:
                email_status = "VERIFIED"
                email_obs = f"Corporate email domain ({email_domain}) matches claimed company name ({company_name})."
                recruiter_type = "DIRECT EMPLOYER"
            else:
                email_status = "PARTIALLY_VERIFIED"
                email_obs = f"Corporate email domain is {email_domain}. May represent a recruitment agency or parent entity."
                recruiter_type = "THIRD-PARTY AGENCY / AFFILIATE"

        evidence_items.append({
            "claim": email_claim,
            "source": f"Email Domain ({email_domain})",
            "source_type": "official_domain",
            "observation": email_obs,
            "status": email_status,
            "checked_at": time.strftime("%d %b %Y %H:%M"),
            "confidence": "HIGH"
        })

        # 2. Company Website Probe
        website_url = None
        if dom_cat == "VERIFIED_CORPORATE":
            website_url = f"https://{email_domain}"

        web_status = "NOT_VERIFIED"
        web_obs = "No official company website domain available for verification probe."
        company_verified = False

        if website_url:
            probe_res = self.probe_http_target(website_url, timeout=2.5)
            if probe_res['success']:
                content = probe_res['content_preview'].lower()
                clean_comp = re.sub(r'[^a-zA-Z0-9]', '', company_name.lower())
                if clean_comp in re.sub(r'[^a-zA-Z0-9]', '', content):
                    web_status = "VERIFIED"
                    web_obs = f"Company website ({website_url}) is active and explicitly mentions {company_name}."
                    company_verified = True
                else:
                    web_status = "PARTIALLY_VERIFIED"
                    web_obs = f"Company website ({website_url}) is active and reachable."
                    company_verified = True
            elif probe_res.get('is_ssrf_blocked'):
                web_status = "UNAVAILABLE"
                web_obs = f"Verification probe blocked: {probe_res['reason']}"
            else:
                web_status = "UNAVAILABLE"
                web_obs = f"Company website probe ({website_url}) could not be reached ({probe_res['reason']})."

        evidence_items.append({
            "claim": "Company operates an active official website.",
            "source": website_url or "Company Domain Record",
            "source_type": "official_website",
            "observation": web_obs,
            "status": web_status,
            "checked_at": time.strftime("%d %b %Y %H:%M"),
            "confidence": "HIGH" if web_status in ["VERIFIED", "PARTIALLY_VERIFIED"] else "MEDIUM"
        })

        # 3. Official Careers Page & Job Matching Check
        careers_status = "NOT_VERIFIED"
        careers_obs = "Official company careers portal was not checked or indexed."
        job_match_level = "UNKNOWN"

        if company_verified and website_url:
            careers_url = f"{website_url}/careers"
            c_probe = self.probe_http_target(careers_url, timeout=2.0)
            if c_probe['success']:
                c_content = c_probe['content_preview'].lower()
                clean_title = re.sub(r'[^a-zA-Z0-9]', '', job_title.lower())

                if clean_title and clean_title in re.sub(r'[^a-zA-Z0-9]', '', c_content):
                    careers_status = "VERIFIED"
                    careers_obs = f"Role '{job_title}' was independently found on the official careers page ({careers_url})."
                    job_match_level = "STRONG MATCH"
                else:
                    careers_status = "PARTIALLY_VERIFIED"
                    careers_obs = f"Official careers page is active ({careers_url}), but exact role '{job_title}' was not directly indexed."
                    job_match_level = "PARTIAL MATCH"
            else:
                careers_status = "UNAVAILABLE"
                careers_obs = "Official careers page could not be accessed directly."
                job_match_level = "UNKNOWN"

        evidence_items.append({
            "claim": "Advertised job exists on official company careers page.",
            "source": f"{website_url}/careers" if website_url else "Careers Portal",
            "source_type": "official_careers_page",
            "observation": careers_obs,
            "status": careers_status,
            "checked_at": time.strftime("%d %b %Y %H:%M"),
            "confidence": "HIGH" if careers_status == "VERIFIED" else "MEDIUM"
        })

        # 4. Overall Verification Status Synthesis
        # If web probe was UNAVAILABLE, overall status is UNAVAILABLE unless verified signals exist
        if any(item['status'] == 'CONTRADICTED' for item in evidence_items):
            overall_status = "CONTRADICTED"
            overall_reason = "Contradictions detected between advertised posting and external evidence."
        elif all(item['status'] == 'VERIFIED' for item in evidence_items):
            overall_status = "VERIFIED"
            overall_reason = "Strong independent evidence supports company identity, email domain, and official job portal."
        elif web_status == "UNAVAILABLE":
            overall_status = "UNAVAILABLE"
            overall_reason = "Company website or external verification sources were unreachable or unavailable."
        elif any(item['status'] in ['VERIFIED', 'PARTIALLY_VERIFIED'] for item in evidence_items):
            overall_status = "PARTIALLY_VERIFIED"
            overall_reason = "Company identity and corporate domain are supported, but the exact job listing could not be fully confirmed externally."
        else:
            overall_status = "NOT_VERIFIED"
            overall_reason = "No reliable independent external evidence could be established."

        verification_result = {
            "overall_status": overall_status,
            "overall_reason": overall_reason,
            "recruiter_type": recruiter_type,
            "job_match_level": job_match_level,
            "company_verified": company_verified,
            "evidence_count": len(evidence_items),
            "evidence_items": evidence_items,
            "contradictions": contradictions,
            "checked_at": time.strftime("%d %b %Y %H:%M")
        }

        # Cache result
        self._verification_cache[cache_key] = (now, verification_result)
        return verification_result
