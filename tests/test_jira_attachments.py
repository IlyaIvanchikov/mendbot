import httpx


def test_filter_keeps_allowed_under_cap():
    from services.jira_attachments import filter_attachments

    raw = [
        {"filename": "error.png", "size": 1000, "mimeType": "image/png", "content": "u1"},
        {"filename": "server.log", "size": 2000, "mimeType": "text/plain", "content": "u2"},
    ]
    kept, skipped = filter_attachments(raw)
    assert [a["filename"] for a in kept] == ["error.png", "server.log"]
    assert skipped == []


def test_filter_skips_disallowed_type():
    from services.jira_attachments import filter_attachments

    raw = [{"filename": "repro.zip", "size": 1000, "mimeType": "application/zip", "content": "u"}]
    kept, skipped = filter_attachments(raw)
    assert kept == []
    assert len(skipped) == 1
    assert skipped[0].filename == "repro.zip"
    assert "zip" in skipped[0].reason


def test_filter_skips_oversize():
    from services.jira_attachments import filter_attachments, MAX_BYTES

    raw = [{"filename": "huge.log", "size": MAX_BYTES + 1, "mimeType": "text/plain", "content": "u"}]
    kept, skipped = filter_attachments(raw)
    assert kept == []
    assert "exceeds" in skipped[0].reason


def test_filter_no_extension_skipped():
    from services.jira_attachments import filter_attachments

    raw = [{"filename": "Dockerfile", "size": 10, "mimeType": "text/plain", "content": "u"}]
    kept, skipped = filter_attachments(raw)
    assert kept == []


def test_download_writes_file_and_returns_attachment(tmp_path):
    from unittest.mock import patch, MagicMock
    from services.jira_attachments import download_attachment, Attachment

    meta = {"filename": "error.png", "size": 4, "mimeType": "image/png",
            "content": "https://x.atlassian.net/rest/api/3/attachment/content/1"}
    resp = MagicMock()
    resp.content = b"\x89PNG"
    resp.raise_for_status = MagicMock()

    with patch("services.jira_attachments.httpx.get", return_value=resp) as g:
        att = download_attachment(meta, str(tmp_path), "e@x.com", "tok")

    assert isinstance(att, Attachment)
    assert att.filename == "error.png"
    assert att.path == str(tmp_path / "error.png")
    assert att.size == 4
    assert att.mime == "image/png"
    with open(att.path, "rb") as f:
        assert f.read() == b"\x89PNG"
    _, kwargs = g.call_args
    assert kwargs["auth"] == ("e@x.com", "tok")
    assert kwargs["follow_redirects"] is True


def test_download_failure_returns_none(tmp_path):
    from unittest.mock import patch
    from services.jira_attachments import download_attachment

    meta = {"filename": "error.png", "size": 4, "mimeType": "image/png", "content": "u"}
    with patch("services.jira_attachments.httpx.get", side_effect=httpx.HTTPError("boom")):
        att = download_attachment(meta, str(tmp_path), "e@x.com", "tok")
    assert att is None


def test_download_unique_path_on_collision(tmp_path):
    from unittest.mock import patch, MagicMock
    from services.jira_attachments import download_attachment

    (tmp_path / "error.png").write_text("existing")
    meta = {"filename": "error.png", "size": 1, "mimeType": "image/png", "content": "u"}
    resp = MagicMock()
    resp.content = b"x"
    resp.raise_for_status = MagicMock()
    with patch("services.jira_attachments.httpx.get", return_value=resp):
        att = download_attachment(meta, str(tmp_path), "e@x.com", "tok")
    assert att.path == str(tmp_path / "error-1.png")
