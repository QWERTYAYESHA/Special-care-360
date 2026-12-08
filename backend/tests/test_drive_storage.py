import unittest
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

import drive_storage
import file_storage
from routers import file_links


class Resp:
    def __init__(self, status, json_body=None, content=b"", headers=None):
        self.status_code, self._json, self.content = status, json_body, content
        self.headers = headers or {}
        self.text = ""
        self.closed = False

    def json(self):
        return self._json

    def iter_content(self, size):
        yield self.content

    def close(self):
        self.closed = True


class FakeDrive:
    """Just enough of the Drive v3 REST API for drive_storage."""

    def __init__(self):
        self.files, self.next_id, self.pending, self.ranges = {}, 1, {}, []

    def get(self, url, params=None, headers=None, stream=False, timeout=None):
        if url == drive_storage.API:
            name = params["q"].split("'")[1]
            hits = [{"id": i, "mimeType": f["mimeType"]} for i, f in self.files.items() if f["name"] == name]
            return Resp(200, {"files": hits})
        file_id = url.rsplit("/", 1)[1]
        if file_id not in self.files:
            return Resp(404)
        data = self.files[file_id]["data"]
        rng = (headers or {}).get("Range")
        self.ranges.append(rng)
        if rng:
            start, end = (int(x) for x in rng.split("=")[1].split("-"))
            part = data[start:end + 1]
            return Resp(206, content=part, headers={"Content-Length": str(len(part)),
                                                    "Content-Range": f"bytes {start}-{end}/{len(data)}"})
        return Resp(200, content=data, headers={"Content-Length": str(len(data))})

    def post(self, url, params=None, json=None, headers=None, timeout=None):
        token = f"upload-{len(self.pending)}"
        self.pending[token] = json
        return Resp(200, headers={"Location": token})

    def put(self, url, data=None, headers=None, timeout=None):
        meta = self.pending.pop(url)
        file_id = str(self.next_id); self.next_id += 1
        self.files[file_id] = {"name": meta["name"], "mimeType": meta["mimeType"], "data": data,
                               "parents": meta["parents"]}
        return Resp(200, {"id": file_id, "mimeType": meta["mimeType"]})

    def delete(self, url, timeout=None):
        return Resp(204 if self.files.pop(url.rsplit("/", 1)[1], None) else 404)


class DriveStorageTests(unittest.TestCase):
    def setUp(self):
        self.drive = FakeDrive()
        env = {"FILE_STORAGE_BACKEND": "drive", "DRIVE_FOLDER_ID": "folder-1",
               "DRIVE_REFRESH_TOKEN": "refresh-secret", "PUBLIC_API_URL": "https://api.example/",
               "FILE_LINK_SECRET": ""}
        for p in (patch.dict("os.environ", env), patch("drive_storage.session", return_value=self.drive),
                  patch.dict(drive_storage._ids, clear=True)):
            p.start(); self.addCleanup(p.stop)

    def test_round_trip_in_the_configured_folder(self):
        file_storage.put("student-documents/s1/d1", b"%PDF-1", "application/pdf")
        stored = next(iter(self.drive.files.values()))
        self.assertEqual((stored["name"], stored["parents"]), ("student-documents/s1/d1", ["folder-1"]))
        self.assertEqual(file_storage.read("student-documents/s1/d1", 100), b"%PDF-1")
        file_storage.delete("student-documents/s1/d1")
        self.assertEqual(self.drive.files, {})
        file_storage.delete("student-documents/s1/d1")  # missing counts as deleted

    def test_never_overwrites(self):
        file_storage.put("k/doc", b"a", "application/pdf")
        drive_storage._ids.clear()  # found through the Drive query, not just the cache
        with self.assertRaises(HTTPException) as caught:
            file_storage.put("k/doc", b"b", "application/pdf")
        self.assertEqual(caught.exception.status_code, 502)

    def test_keys_are_still_validated(self):
        for bad in ("../x", "a'b", ""):
            with self.assertRaises(HTTPException):
                file_storage.put(bad, b"x", "application/pdf")

    def test_read_rejects_oversized(self):
        file_storage.put("k/v", b"12345", "video/mp4")
        with self.assertRaises(HTTPException):
            file_storage.read("k/v", 4)

    def test_link_points_at_api_and_expires(self):
        url = file_storage.signed_url("k/doc", "Report.pdf")
        self.assertTrue(url.startswith("https://api.example/api/files/"))
        token = url.rsplit("/", 1)[1]
        self.assertEqual(drive_storage.read_token(token), ("k/doc", "Report.pdf"))
        with self.assertRaises(HTTPException) as caught:
            drive_storage.read_token(token, now=10**11)
        self.assertEqual(caught.exception.status_code, 410)

    def test_link_base_without_scheme_still_gives_an_absolute_url(self):
        # A bare host made the browser resolve the link under the current page (404).
        for value, expected in (("api.example", "https://api.example/api/files/"),
                                ("localhost:8000", "http://localhost:8000/api/files/"),
                                ("", "http://localhost:8000/api/files/")):
            with patch.dict("os.environ", {"PUBLIC_API_URL": value}):
                self.assertTrue(file_storage.signed_url("k/doc").startswith(expected), value)

    def test_tampered_link_is_refused(self):
        token = drive_storage.make_token("k/doc", None)
        forged = drive_storage.make_token("k/other", None).split(".")[0] + "." + token.split(".")[1]
        with self.assertRaises(HTTPException) as caught:
            drive_storage.read_token(forged)
        self.assertEqual(caught.exception.status_code, 404)

    def test_missing_refresh_token_is_503(self):
        with patch.dict("os.environ", {"DRIVE_REFRESH_TOKEN": "", "FILE_LINK_SECRET": ""}):
            with self.assertRaises(HTTPException) as caught:
                drive_storage.make_token("k", None)
        self.assertEqual(caught.exception.status_code, 503)


class FileLinkRouteTests(DriveStorageTests.__base__):
    def setUp(self):
        DriveStorageTests.setUp(self)
        app = FastAPI(); app.include_router(file_links.router)
        self.client = TestClient(app)
        file_storage.put("student-documents/s1/d1", b"0123456789", "application/pdf")

    def link(self, name=None):
        return "/api/files/" + drive_storage.make_token("student-documents/s1/d1", name)

    def test_download_streams_privately_as_attachment(self):
        response = self.client.get(self.link("Speech report.pdf"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"0123456789")
        self.assertEqual(response.headers["content-type"], "application/pdf")
        self.assertEqual(response.headers["content-disposition"], "attachment; filename*=UTF-8''Speech%20report.pdf")
        self.assertIn("no-store", response.headers["cache-control"])
        self.assertIn("sandbox", response.headers["content-security-policy"])

    def test_range_requests_pass_through_for_video(self):
        response = self.client.get(self.link(), headers={"Range": "bytes=2-5"})
        self.assertEqual(response.status_code, 206)
        self.assertEqual(response.content, b"2345")
        self.assertEqual(response.headers["content-range"], "bytes 2-5/10")

    def test_bad_link_and_firebase_mode_are_refused(self):
        self.assertEqual(self.client.get("/api/files/not-a-token").status_code, 404)
        with patch.dict("os.environ", {"FILE_STORAGE_BACKEND": ""}):
            self.assertEqual(self.client.get(self.link()).status_code, 404)


if __name__ == "__main__":
    unittest.main()
