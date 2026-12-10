"""Read adapter checks for exact pagination and untrusted raw-log redirects."""
import io
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from zipfile import ZipFile

from cad_reference_run_evidence.github import GitHub
from cad_reference_run_evidence.record import EvidenceError


class GitHubTests(unittest.TestCase):
    def setUp(self):
        self.api = GitHub("example/fixture", "fixture-token")

    def test_exact_attempt_endpoint(self):
        with patch.object(self.api, "json", return_value={}) as fetch:
            self.api.attempt(123, 2)
        fetch.assert_called_once_with("actions/runs/123/attempts/2")

    def test_paginated_jobs(self):
        first = [{"id": i} for i in range(100)]
        last = [{"id": 100}]
        with patch.object(self.api, "json", side_effect=[
            {"total_count": 101, "jobs": first}, {"total_count": 101, "jobs": last}
        ]) as fetch:
            self.assertEqual(first + last, self.api.jobs(123, 2))
        self.assertIn("/attempts/2/jobs?per_page=100&page=2", fetch.call_args.args[0])

    def test_incomplete_or_changing_inventory_rejected(self):
        with patch.object(self.api, "json", return_value={"total_count": 1, "jobs": []}):
            with self.assertRaises(EvidenceError):
                self.api.jobs(123, 1)

    def test_signed_download_has_no_api_token_and_bytes_not_retained(self):
        zip_data = io.BytesIO()
        with ZipFile(zip_data, "w") as archive:
            archive.writestr("job.txt", "fixture")
        location = "https://logs.example.invalid/signed"
        redirect = HTTPError("https://api.github.com/", 302, "redirect",
                             {"Location": location}, io.BytesIO())
        with patch.object(self.api.opener, "open",
                          side_effect=[redirect, io.BytesIO(zip_data.getvalue())]) as open_:
            result = self.api.observe_logs(123, 2)
        self.assertTrue(result["observed"])
        self.assertFalse(result["retained"])
        self.assertEqual(len(zip_data.getvalue()), result["size"])
        first, second = [call.args[0] for call in open_.call_args_list]
        self.assertEqual("Bearer fixture-token", first.get_header("Authorization"))
        self.assertIsNone(second.get_header("Authorization"))
        self.assertEqual(location, second.full_url)

    def test_missing_raw_logs_is_explicit(self):
        unavailable = HTTPError("https://api.github.com/", 404, "missing", {}, io.BytesIO())
        with patch.object(self.api.opener, "open", side_effect=unavailable):
            self.assertEqual({"observed": False, "retained": False, "reason": "HTTP_404"},
                             self.api.observe_logs(123, 1))
