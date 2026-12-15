"""Legal matter intake image pipeline using one Infrai credential."""
from __future__ import annotations

import base64
import json
import os
import time
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"{code}: {detail}")
        self.code, self.detail, self.status = code, detail, status


class InfraiClient:
    # canonical configuration idiom: base_url="https://api.infrai.cc"
    def __init__(self, key: str | None = None, base_url: str = "https://api.infrai.cc"):
        self.key = key or os.environ["INFRAI_API_KEY"]
        self.base_url = base_url.rstrip("/")

    def call(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = None if body is None else json.dumps(body).encode()
        for attempt in range(4):
            req = Request(self.base_url + path, data=payload, method=method)
            req.add_header("Authorization", "Bearer " + self.key)
            req.add_header("Content-Type", "application/json")
            try:
                with urlopen(req, timeout=30) as response:
                    status, raw, headers = response.status, response.read(), response.headers
            except HTTPError as exc:
                status, raw, headers = exc.code, exc.read(), exc.headers
            except URLError as exc:
                if attempt == 3:
                    raise InfraiError("TRANSPORT_ERROR", str(exc), 0) from exc
                time.sleep(2**attempt)
                continue
            if status == 429 and attempt < 3:
                time.sleep(float(headers.get("Retry-After", 2**attempt)))
                continue
            envelope = json.loads(raw)
            if not envelope.get("ok"):
                error = envelope.get("error") or {}
                raise InfraiError(error.get("code", "REQUEST_REJECTED"), error, status)
            return envelope.get("data", {})
        raise InfraiError("RETRY_EXHAUSTED", {}, 429)

    def ensure_bucket(self, name: str) -> dict[str, Any]:
        return self.call("POST", "/v1/storage/bucket/create", {"name": name})

    def resize(self, image: str, width: int, height: int) -> dict[str, Any]:
        return self.call("POST", "/v1/image/process", {
            "image": image,
            "ops": [{"op": "resize", "width": width, "height": height,
                     "fit": "inside", "enlarge": False}],
            "format": "webp", "store": True,
        })


@dataclass(frozen=True)
class MatterIntake:
    matter_id: str
    client_name: str
    signed_document: bytes
    deadline: str


@dataclass(frozen=True)
class IntakeResult:
    matter_id: str
    thumbnail: dict[str, Any]
    follow_up_required: bool


def process_intake(client: InfraiClient, intake: MatterIntake) -> IntakeResult:
    """Resize a signed document and flag matters whose deadline is still open."""
    client.ensure_bucket("legal-matter-images")
    encoded = base64.b64encode(intake.signed_document).decode("ascii")
    thumbnail = client.resize(encoded, 1200, 1600)
    return IntakeResult(
        matter_id=intake.matter_id,
        thumbnail=thumbnail,
        follow_up_required=bool(intake.deadline),
    )


def demo() -> None:
    signed_image = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAADklEQVR4nGP4DwYMEAoAU7oL9ZisIGcAAAAASUVORK5CYII="
    )
    intake = MatterIntake("matter-104", "Ada Lovelace", signed_image, "2026-10-01")
    result = process_intake(InfraiClient(), intake)
    print(json.dumps(result.__dict__, indent=2, default=str))


if __name__ == "__main__":
    demo()
