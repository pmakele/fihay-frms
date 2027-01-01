"""Pure checks: no live DB, email, or customer records."""
import re
import unittest
from pathlib import Path
from security_controls import csrf_token, valid_csrf, local_redirect, matching_upload_signature, can_manage_membership

class SecurityControlsTests(unittest.TestCase):
    def test_csrf(self):
        session={}
        token=csrf_token(session)
        self.assertEqual(csrf_token(session),token)
        self.assertTrue(valid_csrf(session,token))
        for wrong in (None,"",token[:-1],token[:-1]+"é",csrf_token({})):
            self.assertFalse(valid_csrf(session,wrong))
        self.assertFalse(valid_csrf({},token))
    def test_redirects(self):
        self.assertEqual(local_redirect("/reports?months=6"),"/reports?months=6")
        for path in ("https://other.invalid","//other.invalid","/%2fother.invalid","/\\other.invalid","/%0aother","/\nother",None):
            self.assertEqual(local_redirect(path),"/")
    def test_file_signatures(self):
        valid={".jpg":b"\xff\xd8\xffother", ".png":b"\x89PNG\r\n\x1a\n", ".pdf":b"%PDF-test", ".webp":b"RIFF0000WEBP"}
        for ext,content in valid.items():
            self.assertTrue(matching_upload_signature(ext,content))
            self.assertFalse(matching_upload_signature(ext,b"<script>"))
        self.assertFalse(matching_upload_signature(".html",b"%PDF-test"))
    def test_roles(self):
        self.assertTrue(can_manage_membership("Owner","Manager","Viewer"))
        self.assertTrue(can_manage_membership("Manager",None,"Viewer"))
        self.assertTrue(can_manage_membership("Manager","Field Officer","Viewer"))
        for role in ("Owner","Manager"):
            self.assertFalse(can_manage_membership("Manager",None,role))
            self.assertFalse(can_manage_membership("Manager",role,"Viewer"))
            self.assertFalse(can_manage_membership("Manager",role))
        self.assertFalse(can_manage_membership("Viewer",None,"Viewer"))
        self.assertFalse(can_manage_membership("Owner",None,"unknown"))
    def test_template_csrf_coverage(self):
        forms=0
        for path in Path("templates").glob("*.html"):
            for body in re.findall(r'<form\b[^>]*method\s*=\s*["\']post["\'][^>]*>(.*?)</form>',path.read_text(),re.I|re.S):
                self.assertIn('name="_csrf"', body, path.name)
                forms+=1
        self.assertGreater(forms,30)
        print(f"CSRF field is present in all {forms} POST template forms.")
if __name__=="__main__":
    unittest.main()
