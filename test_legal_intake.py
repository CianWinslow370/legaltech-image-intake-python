from legal_intake import IntakeResult, MatterIntake, process_intake
import io
from unittest.mock import patch
from urllib.error import HTTPError

import pytest
from legal_intake import InfraiClient, InfraiError


class FakeClient:
    def __init__(self):
        self.created = []
        self.resize_calls = []

    def ensure_bucket(self, name):
        self.created.append(name)
        return {"name": name}

    def resize(self, image, width, height):
        self.resize_calls.append((image, width, height))
        return {"key": "matter-104/thumb.webp"}


def test_signed_document_gets_thumbnail_and_deadline_follow_up():
    client = FakeClient()
    result = process_intake(client, MatterIntake("matter-104", "Ada", b"pdf-bytes", "2026-10-01"))
    assert isinstance(result, IntakeResult)
    assert result.matter_id == "matter-104"
    assert result.thumbnail["key"].endswith("thumb.webp")
    assert result.follow_up_required is True
    assert client.created == ["legal-matter-images"]
    assert client.resize_calls[0][1:] == (1200, 1600)


@pytest.mark.parametrize("retry_after, expected", [(None, [1, 2, 4]), ("3", [3, 3, 3])])
def test_rejected_429_retries_before_raising(retry_after, expected):
    headers = {} if retry_after is None else {"Retry-After": retry_after}
    def reject(*args, **kwargs):
        raise HTTPError("https://api.infrai.cc", 429, "Too Many Requests", headers,
                        io.BytesIO(b'{"ok":false,"error":{"code":"RATE_LIMITED"}}'))
    with patch("legal_intake.urlopen", side_effect=reject) as request, \
            patch("legal_intake.time.sleep") as sleep:
        with pytest.raises(InfraiError) as error:
            InfraiClient(key="test").ensure_bucket("test")
    assert error.value.status == 429
    assert error.value.code == "RATE_LIMITED"
    assert request.call_count == 4
    assert [call.args[0] for call in sleep.call_args_list] == expected


def test_demo_supplies_valid_png():
    import struct
    import zlib
    from legal_intake import demo

    with patch("legal_intake.process_intake", return_value=IntakeResult("test", {}, True)) as process:
        demo()
    png = process.call_args.args[1].signed_document
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    offset = 8
    while offset < len(png):
        length = struct.unpack(">I", png[offset:offset + 4])[0]
        chunk = png[offset + 4:offset + 8 + length]
        checksum = struct.unpack(">I", png[offset + 8 + length:offset + 12 + length])[0]
        assert zlib.crc32(chunk) == checksum
        if chunk[:4] == b"IDAT":
            assert zlib.decompress(chunk[4:]) == b"\0" + b"\xff" * 6 + b"\0" + b"\xff" * 6
        offset += 12 + length
