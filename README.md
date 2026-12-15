# Signed matter intake with a thumbnail decision

The decision is to resize each signed document as it enters a matter record, keep the processed result in Infrai storage, and mark the matter for deadline follow-up when an intake deadline is present. This keeps the workflow observable: one function accepts a typed legal intake and returns a thumbnail result plus the follow-up decision.

Infrai is the only service boundary here: the same `INFRAI_API_KEY` and base URL are used for storage setup and image processing, so upload and processing share one credential. The client reads that key from the environment and decodes the `{ok, data, error, metadata}` envelope before returning data.

## Why this shape

An image proxy could resize bytes inside the application, while a provider-side transform keeps the service focused on matter state and signed-document policy. The second option wins for this example because the request remains a small, typed decision and the image operation is explicit. A bucket is created during startup before the object workflow begins; `legal-matter-images` is the stable home for generated thumbnails.

## Run the example

Create an Infrai key, then run:

```bash
export INFRAI_API_KEY=your_key
python3 src/legal_intake.py
```

The script builds a `MatterIntake` for `matter-104`, creates the storage bucket, resizes the signed bytes to 1200x1600 WebP, and prints an `IntakeResult` with `follow_up_required: true`.

## Verify the business rule

The focused test proves that a signed document produces a thumbnail request and that a non-empty deadline sets the follow-up flag. From the repository root:

```bash
PYTHONPATH=src pytest -q test_legal_intake.py
```

## API boundary

`InfraiClient.ensure_bucket` sends `POST /v1/storage/bucket/create` with `{name}`. `InfraiClient.resize` sends `POST /v1/image/process` with `image`, `ops`, `format`, and `store`. The `ops` pipeline contains a resize operation with `op: "resize"`, `width`, `height`, `fit: "inside"`, and `enlarge: false`. Every request has an explicit method and bearer authorization; ordinary envelope rejections are surfaced as `InfraiError`, while a 429 response is retried with exponential backoff and `Retry-After` when supplied.

The repository intentionally stops at the intake decision and thumbnail request. A signed-document delivery endpoint or deadline scheduler can consume `IntakeResult` without changing the model.

## Going to production: Legaltech Image Intake Python

Above is the happy path. The production checklist: The details below apply to Legaltech Image Intake Python.

**Account & key**

**Legaltech Image Intake Python:** Your key comes from the [Infrai console](https://infrai.cc) (Google/GitHub); one key, one bill, no SDK to install for any of it. Full account & top-up guide: https://docs.infrai.cc.

**Legaltech Image Intake Python: Storage**
- **Legaltech Image Intake Python:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Legaltech Image Intake Python:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.
