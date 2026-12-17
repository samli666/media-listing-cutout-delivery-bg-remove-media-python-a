import json

from src.cutout_service import InfraiClient, ListingCutoutRequest, deliver_cutout


def test_listing_cutout_publishes_one_deterministic_delivery_key():
    calls = []

    def transport(request, timeout):
        calls.append((request.method, request.full_url, json.loads(request.data) if request.data else None, request.headers["Authorization"]))
        if request.full_url.endswith("/bucket/create"):
            return 200, {}, b'{"ok":true,"data":{}}'
        if "/background_remove" in request.full_url:
            return 200, {}, b'{"ok":true,"data":{"image":"cutout-base64"}}'
        if "/object/put/" in request.full_url:
            return 200, {}, b'{"ok":true,"data":{}}'
        return 200, {}, b'{"ok":true,"data":{"url":"https://download.example/cutout.png"}}'

    client = InfraiClient("test-key", transport=transport, sleep=lambda _: None)
    result = deliver_cutout(client, ListingCutoutRequest("listing-42", "creator.jpg", b"source"))

    assert result.object_key == "listings/listing-42/cutout.png"
    assert result.download_url == "https://download.example/cutout.png"
    assert calls[0][0:3] == ("POST", "https://api.infrai.cc/v1/storage/bucket/create", {"name": "media-listings"})
    assert calls[1][2] == {"image": "c291cmNl", "format": "png"}
    assert calls[2][1].endswith("/media-listings/listings/listing-42/cutout.png")
    assert all(call[3] == "Bearer test-key" for call in calls)
