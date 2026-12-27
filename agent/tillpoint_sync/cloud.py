"""Small Supabase client: password sign in, upsert, select, update."""
import time
import requests


class CloudError(Exception):
    pass


class Cloud:
    def __init__(self, url, anon_key, email, password, timeout=30):
        self.url = url.rstrip("/")
        self.anon_key = anon_key
        self.email = email
        self.password = password
        self.timeout = timeout
        self._token = None
        self._expires = 0
        self._refresh = None

    def _auth(self, grant, body):
        r = requests.post(
            f"{self.url}/auth/v1/token?grant_type={grant}",
            json=body,
            headers={"apikey": self.anon_key},
            timeout=self.timeout,
        )
        if r.status_code != 200:
            raise CloudError(f"sign in failed ({r.status_code})")
        data = r.json()
        self._token = data["access_token"]
        self._refresh = data.get("refresh_token")
        self._expires = time.time() + int(data.get("expires_in", 3600)) - 60

    def _headers(self, extra=None):
        if not self._token or time.time() >= self._expires:
            if self._refresh:
                try:
                    self._auth("refresh_token", {"refresh_token": self._refresh})
                except CloudError:
                    self._auth("password", {"email": self.email, "password": self.password})
            else:
                self._auth("password", {"email": self.email, "password": self.password})
        h = {
            "apikey": self.anon_key,
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
        }
        if extra:
            h.update(extra)
        return h

    def _check(self, r):
        if r.status_code >= 300:
            raise CloudError(f"{r.request.method} {r.request.path_url} failed ({r.status_code}): {r.text[:200]}")
        return r

    def upsert(self, table, rows, on_conflict):
        if not rows:
            return
        for i in range(0, len(rows), 500):
            r = requests.post(
                f"{self.url}/rest/v1/{table}?on_conflict={on_conflict}",
                json=rows[i:i + 500],
                headers=self._headers({"Prefer": "resolution=merge-duplicates,return=minimal"}),
                timeout=self.timeout,
            )
            self._check(r)

    def select(self, table, query):
        r = requests.get(f"{self.url}/rest/v1/{table}?{query}", headers=self._headers(), timeout=self.timeout)
        return self._check(r).json()

    def update(self, table, query, values):
        r = requests.patch(
            f"{self.url}/rest/v1/{table}?{query}",
            json=values,
            headers=self._headers({"Prefer": "return=minimal"}),
            timeout=self.timeout,
        )
        self._check(r)
