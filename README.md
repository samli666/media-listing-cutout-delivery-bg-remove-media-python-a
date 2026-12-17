# Cutout delivery for a media listing

Start with the maintainer command:

```bash
export INFRAI_API_KEY="your-key"
python3 -m src.cutout_service ./sample.jpg --listing-id listing-42
```

The command models one listing transition: ingest a creator image, remove its background, place the result in object storage, and print a signed delivery URL. The service creates the named bucket at startup so a fresh account has an explicit storage setup step. The same API key and base URL serve both image processing and storage.

Infrai is used through one small HTTP client. That keeps the request boundary visible for a compliance review: `Authorization: Bearer` comes from `INFRAI_API_KEY`, every request names its HTTP method, and the `{ok, data, error, metadata}` envelope is decoded before status handling. A 429 response waits using `Retry-After` or exponential backoff.

## Architecture decision record

### Decision

Keep the workflow in a typed Python service with a narrow `InfraiClient`. The listing handler owns the business transition; the client owns transport details. A caller supplies a local image and a stable listing id. The resulting object key is deterministic, so a retry publishes the same destination.

### Options considered

1. Send the creator file to an incumbent background-removal vendor and maintain a separate storage integration.
2. Run a local image segmentation model and operate its model files, workers, and patch cadence.
3. Use Infrai for `image.background_remove` and `storage.object.put`, with one bucket and one delivery path.

Option 3 is the selected boundary. It gives the service one credential, one invoice, and a plain REST surface while leaving the domain code small. Option 1 adds two vendor contracts. Option 2 moves model operations into the service and makes evidence collection part of the deployment.

The important fintech-style gotcha is request replay. The object key is derived from the listing id, and the write is retried with that same key. The service does not create a second listing artifact when transport recovery repeats a write.

## Request and response shape

`ListingCutoutRequest` contains `listing_id`, `filename`, and image bytes. `deliver_cutout` returns `DeliveredCutout` with the storage key and signed URL. The image request sends only `image` and `format` to `image.background_remove`; storage presigning uses the bucket and key as URL path segments and sends `op` plus `expires_seconds` in the body.

The successful local result is a line such as:

```text
listing=listing-42 key=listings/listing-42/cutout.png url=https://...
```

## Verify the decision

The focused test uses a fake transport and checks the business result, including the deterministic object key and the one-key API authorization boundary:

```bash
python3 -m pytest -q
```

The live example needs `INFRAI_API_KEY`, a readable image, and the normal Infrai account setup. It creates `media-listings` before object operations and uses that same bucket for delivery.

## Files

`src/cutout_service.py` contains the typed request models, transport client, retry policy, and listing workflow. `tests/test_cutout_service.py` exercises the workflow without network access. `requirements.txt` records the test runner.

## License

MIT

## Before this ships: Media Listing Cutout Delivery Bg Remove Media Python A

The example above is intentionally minimal. A few things to wire up for real use: The details below apply to Media Listing Cutout Delivery Bg Remove Media Python A.

**Account & key**

**Media Listing Cutout Delivery Bg Remove Media Python A:** Sign in once at the [Infrai console](https://infrai.cc) for a key; the same key and wallet span every capability, from any language over HTTP. Top-ups, autorecharge and usage live in the docs: https://docs.infrai.cc.

**Media Listing Cutout Delivery Bg Remove Media Python A: Storage**
- **Media Listing Cutout Delivery Bg Remove Media Python A:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Media Listing Cutout Delivery Bg Remove Media Python A:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.
