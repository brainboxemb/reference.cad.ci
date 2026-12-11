"""Read exact GitHub attempt metadata and observe bounded raw log archives.

Adapted from the existing catalog history API approach. No GitHub writes.
"""

from __future__ import annotations

import hashlib
import io
import json
from urllib import error, parse, request
from zipfile import is_zipfile

from .record import EvidenceError, positive, repository_name
from .receipt import MAX_ARCHIVE, select_artifact


_MAX_JSON = 16 * 1024 * 1024
_MAX_LOG = 64 * 1024 * 1024


class GitHub:

    def __init__(self, repository, token):
        self.repository = repository_name(repository)
        if not token:
            raise EvidenceError("GitHub read token required")
        self.base = f"https://api.github.com/repos/{self.repository}"
        self.token = token
        self.opener = request.build_opener(_NoRedirect())

    def attempt(self, run_id, attempt):
        return self.json(f"actions/runs/{positive(run_id)}/attempts/{positive(attempt)}")

    def jobs(self, run_id, attempt):
        prefix = f"actions/runs/{positive(run_id)}/attempts/{positive(attempt)}/jobs"
        rows, total = [], None
        for page in range(1, 101):
            data = self.json(f"{prefix}?per_page=100&page={page}")
            count, jobs = data.get("total_count"), data.get("jobs")
            if (type(count) is not int or count < 0 or not isinstance(jobs, list)
                    or len(jobs) > 100 or (total is not None and count != total)):
                raise EvidenceError("invalid or changing job inventory")
            total = count
            rows.extend(jobs)
            if len(rows) == total:
                return rows
            if len(rows) > total or not jobs:
                raise EvidenceError("incomplete job inventory")
        raise EvidenceError("job inventory exceeded bounded pagination")

    def receipt_artifact(self, run, *, kind="producer-receipt", owner="run-evidence"):
        """Read a unique, attempt-named artifact from the exact run inventory."""
        return select_artifact(run, self.artifacts(run), kind=kind, owner=owner)

    def artifacts(self, run):
        """Return the bounded exact run artifact inventory."""
        rows, total = [], None
        for page in range(1, 101):
            data = self.json(f"actions/runs/{positive(run['id'])}/artifacts?per_page=100&page={page}")
            count, items = data.get("total_count"), data.get("artifacts")
            if (type(count) is not int or count < 0 or not isinstance(items, list)
                    or len(items) > 100 or (total is not None and count != total)):
                raise EvidenceError("invalid artifact inventory")
            total = count
            rows.extend(items)
            if len(rows) == total:
                return rows
            if len(rows) > total or not items:
                raise EvidenceError("incomplete artifact inventory")
        raise EvidenceError("artifact inventory exceeded bounded pagination")

    def download_receipt(self, artifact):
        path = f"actions/artifacts/{positive(artifact['id'])}/zip"
        try:
            try:
                with self.opener.open(self._request(path), timeout=30) as response:
                    return self._bounded(response, MAX_ARCHIVE)
            except error.HTTPError as exc:
                code, location = exc.code, exc.headers.get("Location")
                exc.close()
                if code not in {301, 302, 303, 307, 308} or not location:
                    raise EvidenceError("receipt download unavailable")
                url = parse.urlsplit(location)
                if url.scheme != "https" or not url.hostname or url.username or url.password:
                    raise EvidenceError("invalid receipt download redirect")
                with self.opener.open(request.Request(location), timeout=30) as response:
                    return self._bounded(response, MAX_ARCHIVE)
        except (OSError, ValueError):
            raise EvidenceError("receipt download unavailable") from None

    def observe_logs(self, run_id, attempt):
        """Hash the downloaded archive; never persist its potentially sensitive bytes."""
        path = f"actions/runs/{positive(run_id)}/attempts/{positive(attempt)}/logs"
        try:
            try:
                with self.opener.open(self._request(path), timeout=30) as response:
                    data = self._bounded(response, _MAX_LOG)
            except error.HTTPError as exc:
                code = exc.code
                location = exc.headers.get("Location")
                exc.close()
                if code not in {301, 302, 303, 307, 308}:
                    return {"observed": False, "retained": False, "reason": f"HTTP_{code}"}
                if not location or parse.urlsplit(location).scheme != "https":
                    raise EvidenceError("invalid raw log redirect")
                # The signed download URL is not stored, printed or sent the API token.
                with self.opener.open(request.Request(location), timeout=30) as response:
                    data = self._bounded(response, _MAX_LOG)
            if not is_zipfile(io.BytesIO(data)):
                raise EvidenceError("raw log response is not a ZIP archive")
            return {"observed": True, "retained": False,
                    "sha256": hashlib.sha256(data).hexdigest(), "size": len(data),
                    "reason": "PILOT_OBSERVATION_ONLY"}
        except (OSError, ValueError):
            return {"observed": False, "retained": False, "reason": "LOG_DOWNLOAD_UNAVAILABLE"}

    def json(self, path):
        try:
            with self.opener.open(self._request(path), timeout=30) as response:
                return json.loads(self._bounded(response, _MAX_JSON))
        except error.HTTPError as exc:
            code = exc.code
            exc.close()
            raise EvidenceError(f"GitHub API HTTP {code}") from None
        except (OSError, ValueError):
            raise EvidenceError("GitHub JSON response unavailable or invalid") from None

    def _request(self, path):
        return request.Request(self.base + "/" + path, headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {self.token}",
            "X-GitHub-Api-Version": "2022-11-28",
        })

    @staticmethod
    def _bounded(response, limit):
        data = response.read(limit + 1)
        if len(data) > limit:
            raise EvidenceError("response exceeds configured size bound")
        return data


class _NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None
