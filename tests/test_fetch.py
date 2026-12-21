"""Downloads retry when a connection stalls or is cut off.

    python -m pytest tests
"""
import io
import os
import sys
import urllib.error

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import fetch  # noqa: E402


class Reply(io.BytesIO):
    def __init__(self, body, length=None):
        super().__init__(body)
        self.headers = {"Content-Length": str(length or len(body))}


def serve(monkeypatch, replies):
    calls = []

    def urlopen(url, timeout):
        calls.append(timeout)
        r = replies[len(calls) - 1]
        if isinstance(r, Exception):
            raise r
        return r
    monkeypatch.setattr(fetch.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(fetch.time, "sleep", lambda s: None)
    return calls


def test_stall_and_cut_off_are_retried(monkeypatch, tmp_path):
    calls = serve(monkeypatch, [TimeoutError("stalled"), Reply(b"ab", 4), Reply(b"abcd")])
    dest = tmp_path / "f"
    fetch.download("https://x", str(dest))
    assert dest.read_bytes() == b"abcd" and len(calls) == 3 and all(calls)


def test_missing_file_fails_at_once(monkeypatch, tmp_path):
    calls = serve(monkeypatch, [urllib.error.HTTPError("https://x", 404, "no", {}, None)] * 4)
    with pytest.raises(urllib.error.HTTPError):
        fetch.download("https://x", str(tmp_path / "f"))
    assert len(calls) == 1 and not (tmp_path / "f").exists()
