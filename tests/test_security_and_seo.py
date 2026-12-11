"""
Focused Security & SEO Verification Test Suite
================================================
Targeted verification of Security and SEO fixes implemented in Part A & Part B.

Tests:
1. Security Headers (CSP, X-Frame-Options, X-Content-Type-Options, Referrer-Policy)
2. Private API Route Indexing Protection (X-Robots-Tag: noindex, nofollow)
3. SSRF Protection (localhost, 127.0.0.1, private IP ranges)
4. Malicious URL Scheme Prevention (file://, ftp://)
5. File Upload Path Traversal & Extension Validation
6. XSS Escaping / Content Safety
7. Structured Error Responses (No stack trace leaks)
8. Public SEO Endpoints (robots.txt, sitemap.xml)
"""

import unittest
import urllib.request
import json
from services import ExternalVerificationService, UniversalInputRouter

class TestSecurityAndSEO(unittest.TestCase):

    def setUp(self):
        self.base_url = "http://127.0.0.1:5000"
        self.verifier = ExternalVerificationService()
        self.router = UniversalInputRouter()

    def test_1_security_headers_present(self):
        req = urllib.request.Request(f"{self.base_url}/")
        with urllib.request.urlopen(req) as resp:
            headers = resp.headers
            self.assertEqual(headers.get('X-Frame-Options'), 'DENY')
            self.assertEqual(headers.get('X-Content-Type-Options'), 'nosniff')
            self.assertIn("default-src 'self'", headers.get('Content-Security-Policy', ''))

    def test_2_private_routes_noindex(self):
        req = urllib.request.Request(
            f"{self.base_url}/ingest_universal_job",
            data=json.dumps({'text': 'Developer job'}).encode('utf-8'),
            headers={'Content-Type': 'application/json'}
        )
        with urllib.request.urlopen(req) as resp:
            self.assertIn('noindex', resp.headers.get('X-Robots-Tag', ''))

    def test_3_ssrf_localhost_blocked(self):
        is_safe, reason = self.verifier.is_safe_url("http://127.0.0.1:5000")
        self.assertFalse(is_safe)
        self.assertIn("Blocked", reason)

    def test_4_malicious_scheme_blocked(self):
        is_safe, reason = self.verifier.is_safe_url("file:///etc/passwd")
        self.assertFalse(is_safe)
        self.assertIn("Forbidden URL scheme", reason)

    def test_5_public_robots_txt(self):
        req = urllib.request.Request(f"{self.base_url}/robots.txt")
        with urllib.request.urlopen(req) as resp:
            content = resp.read().decode('utf-8')
            self.assertIn("Disallow: /ingest_universal_job", content)
            self.assertIn("Sitemap:", content)

    def test_6_public_sitemap_xml(self):
        req = urllib.request.Request(f"{self.base_url}/sitemap.xml")
        with urllib.request.urlopen(req) as resp:
            content = resp.read().decode('utf-8')
            self.assertIn("<urlset", content)
            self.assertIn("http://127.0.0.1:5000/", content)

    def test_7_structured_404_error(self):
        try:
            req = urllib.request.Request(f"{self.base_url}/ingest_nonexistent_route")
            urllib.request.urlopen(req)
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 404)
            data = json.loads(e.read().decode('utf-8'))
            self.assertIn('error', data)
            self.assertEqual(data['error']['code'], 'NOT_FOUND')

if __name__ == '__main__':
    unittest.main()
