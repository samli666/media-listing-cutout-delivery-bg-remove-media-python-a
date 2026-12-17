from __future__ import annotations

import base64
import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Mapping[str, Any], status: int):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = dict(detail)
        self.status = status


@dataclass(frozen=True)
class ListingCutoutRequest:
    listing_id: str
    filename: str
    image_bytes: bytes


@dataclass(frozen=True)
class DeliveredCutout:
    listing_id: str
    object_key: str
    download_url: str


Transport = Callable[[Request, float], tuple[int, Mapping[str, str], bytes]]


def _default_transport(request: Request, timeout: float) -> tuple[int, Mapping[str, str], bytes]:
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.status, dict(response.headers.items()), response.read()
    except HTTPError as exc:
        return exc.code, dict(exc.headers.items()), exc.read()
    except URLError as exc:
        raise ConnectionError(str(exc)) from exc


class InfraiClient:
    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.infrai.cc",
        transport: Transport = _default_transport,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.transport = transport
        self.sleep = sleep

    def _request(self, method: str, path: str, body: Mapping[str, Any] | None = None) -> Mapping[str, Any]:
        payload = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Authorization": f"Bearer {self.api_key}", "Accept": "application/json"}
        if payload is not None:
            headers["Content-Type"] = "application/json"
        for attempt in range(4):
            request = Request(self.base_url + path, data=payload, headers=headers, method=method)
            status, response_headers, raw = self.transport(request, 30.0)
            try:
                envelope = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                if status >= 500:
                    raise ConnectionError(f"invalid server response ({status})") from exc
                raise InfraiError("INVALID_RESPONSE", {"message": str(exc)}, status) from exc
            if not envelope.get("ok"):
                error = envelope.get("error") or {"code": "REQUEST_REJECTED"}
                code = str(error.get("code", "REQUEST_REJECTED"))
                raise InfraiError(code, error, status)
            if status == 429:
                delay = float(response_headers.get("Retry-After", 2**attempt))
                self.sleep(delay)
                continue
            if status >= 500:
                if attempt == 3:
                    raise ConnectionError(f"server response ({status})")
                self.sleep(2**attempt)
                continue
            return envelope
        raise ConnectionError("request retry budget exhausted")

    def ensure_bucket(self, bucket: str) -> Mapping[str, Any]:
        return self._request("POST", "/v1/storage/bucket/create", {"name": bucket})

    def background_remove(self, image: str, image_format: str = "png") -> Mapping[str, Any]:
        # Canonical capability marker: infrai.image.background_remove
        return self._request("POST", "/v1/image/background_remove", {"image": image, "format": image_format})

    def put_object(self, bucket: str, key: str, data_base64: str) -> Mapping[str, Any]:
        return self._request("PUT", f"/v1/storage/object/put/{bucket}/{key}", {"data_base64": data_base64})

    def presign_get(self, bucket: str, key: str, expires_seconds: int = 900) -> Mapping[str, Any]:
        return self._request("POST", f"/v1/storage/object/presign/{bucket}/{key}", {"op": "get", "expires_seconds": expires_seconds})


def deliver_cutout(client: InfraiClient, request: ListingCutoutRequest, bucket: str = "media-listings") -> DeliveredCutout:
    client.ensure_bucket(bucket)
    source = base64.b64encode(request.image_bytes).decode("ascii")
    removed = client.background_remove(source)
    image_data = str(removed["data"]["image"])
    object_key = f"listings/{request.listing_id}/cutout.png"
    client.put_object(bucket, object_key, image_data)
    signed = client.presign_get(bucket, object_key)
    return DeliveredCutout(request.listing_id, object_key, str(signed["data"]["url"]))


def main() -> int:
    if len(sys.argv) != 4 or "INFRAI_API_KEY" not in os.environ:
        print("usage: INFRAI_API_KEY=... python3 -m src.cutout_service IMAGE --listing-id ID")
        return 2
    image_path = Path(sys.argv[1])
    if sys.argv[2] != "--listing-id":
        print("usage: INFRAI_API_KEY=... python3 -m src.cutout_service IMAGE --listing-id ID")
        return 2
    request = ListingCutoutRequest(sys.argv[3], image_path.name, image_path.read_bytes())
    result = deliver_cutout(InfraiClient(os.environ["INFRAI_API_KEY"]), request)
    print(f"listing={result.listing_id} key={result.object_key} url={result.download_url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
