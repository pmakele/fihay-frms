"""Fetch a real session CSRF token for the pre-existing integration suites."""
import re
from fastapi.testclient import TestClient

class SecureTestClient(TestClient):
    def post(self, url, **kwargs):
        headers=dict(kwargs.pop("headers", {}) or {})
        if not any(k.lower()=="x-csrf-token" for k in headers):
            response=self.get("/api/context", follow_redirects=False)
            if response.status_code==200:
                token=response.json()["csrf_token"]
            else:
                page=self.get("/login",follow_redirects=True)
                match=re.search(r'name="_csrf" value="([^"]+)"',page.text)
                if not match:
                    page=self.get("/onboarding",follow_redirects=True)
                    match=re.search(r'name="_csrf" value="([^"]+)"',page.text)
                if not match:
                    raise RuntimeError("Test client could not obtain CSRF token")
                token=match.group(1)
            headers["X-CSRF-Token"]=token
        return super().post(url,headers=headers,**kwargs)
