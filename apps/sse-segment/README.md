# Realtime Segment Server-Side Events

This Cloud Function consumes Pub/Sub payloads representing onboarding and wallet events, enriches them with Segment Profile traits, and forwards them to Segment via the server-side analytics SDK. It also captures any operational failures in BigQuery so they can be monitored downstream.

## Architecture Overview

- **Entry point (`main.py`)** – Validates the Pub/Sub envelope, ensures the `domain` is supported, extracts the user context, and dispatches to the correct event handler. All exceptions bubble up so the Cloud Function invocation fails, while errors are written once to BigQuery for observability.
- **Event context (`event_context.py`)** – A lightweight dataclass that carries the decoded payload, derived identifiers, event metadata, and the Segment analytics client between components.
- **Handlers (`event_handlers/`)** – One module per event type (`signed_up`, `account_update`, `first_time_deposit`). Each handler builds the event-specific payload, optionally calls Segment Profiles to enrich it, and issues the appropriate Identify/Track calls. Handlers raise `EventProcessingError` for any downstream failure.
- **Helpers (`helpers.py`)** – Shared utilities for secret access, trait fetching (with retry/backoff), BigQuery sinking, timestamp conversion, and message property assembly.
- **Exceptions (`exceptions.py`)** – Defines `EventProcessingError`, the canonical way for handlers/utilities to indicate a non-recoverable issue to the main wrapper.

### Event Definition, Context, and Property Builders

1. **EventDefinition wiring** – [event_handlers/__init__.py](cloud_functions/realtime_segment_server_side_events/event_handlers/__init__.py#L8-L42) maps each incoming message type to a handler, the GUID key to pluck from the payload, and the suffix baked into derived IDs.
2. **Context creation** – [main.py](cloud_functions/realtime_segment_server_side_events/main.py#L60-L95) instantiates `EventContext` with the decoded payload, user identifiers, message metadata, and the Segment client. This single object is the contract between the dispatcher and every handler.
3. **Property builders** – Inside each handler, the relevant helper (e.g., `build_signed_up_properties`, `build_account_update_properties`, `build_first_time_deposit_properties`) in [helpers.py](cloud_functions/realtime_segment_server_side_events/helpers.py#L86-L143) normalizes raw payload fields (timestamps, domains, IDs). The handler then copies any essential values (such as `created_date` stored as `recorded_at` on the context) before enriching and emitting Segment Identify/Track calls.
4. **Shared state** – Because the builders always return the canonical property dictionary and the context retains shared metadata, any downstream component can reliably reference `context.recorded_at`, `context.event_suffix`, or the built properties without re-parsing the payload. This keeps validation, enrichment, and analytics emission in lockstep.

## Supported Events

| Event Type              | Source Condition                                  | Handler Module                  | Segment Calls             |
|-------------------------|----------------------------------------------------|---------------------------------|---------------------------|
| Signed Up               | `eventType == "CREATE"` and not wallet transaction | `event_handlers/signed_up.py`   | Identify + Track          |
| Account Update          | `eventType != "CREATE"`                           | `event_handlers/account_update.py` | Identify only            |
| First Time Deposit      | `dataType == "WALLET_TRANSACTIONS"`               | `event_handlers/first_time_deposit.py` | Track (enriched) |

Messages with `domain == "LiveScoreMedia"` are intentionally ignored (acknowledged without further processing).

## Error Handling

- All validation failures and handler issues raise exceptions, ensuring the Cloud Function invocation is marked as failed.
- Before raising, failures are recorded in `realtime_segment.ftd_segment_errors` via `sink_to_bigquery()` so they can be monitored.
- Trait lookups use exponential backoff and ultimately raise `EventProcessingError` if Segment Profiles cannot supply the required data.

## Local Development

1. **Dependencies** – Install Python requirements listed at the repo root (e.g., `pip install -r requirements.txt`). Ensure the `segment` SDK and Google Cloud client libraries are available.
2. **Environment** – Set the required environment variables locally (at minimum `PROJECT_ID`, `SEGMENT_SPACE_ID`, and `GOOGLE_APPLICATION_CREDENTIALS`).
3. **Secrets** – The code expects secrets in Secret Manager (`segment-python-server-source-write-key`, `segment-space-access-token`). When running locally, either mock `get_segment_secrets()` or export equivalent values via env vars.
4. **Emulation** – You can run the function locally using Functions Framework:
   ```bash
   functions-framework --target run --port 8080
   ```
   Then POST a Pub/Sub-style JSON envelope to `http://localhost:8080/` with a base64-encoded message to simulate real traffic.

## Deployment

The Cloud Function is typically deployed via Terraform/Cloud Build in this repository. If you need a manual deploy, the minimal command is:

```bash
gcloud functions deploy sse-segment \
  --region=YOUR_REGION \
  --runtime=python311 \
  --trigger-topic=YOUR_PUBSUB_TOPIC \
  --set-env-vars=PROJECT_ID=...,SEGMENT_SPACE_ID=...
```

(Adjust the name, region, runtime, and topic to match your environment.)

## Monitoring Checklist

- **BigQuery table** `realtime_segment.ftd_segment_errors` for failure counts and payload inspection.
- **Cloud Logging** for runtime logs (identify/track success, handler failures, skipped domains, etc.).
- **Cloud Function metrics** (execution count, error count, latency) to ensure end-to-end health.

Feel free to extend the handler registry in `event_handlers/__init__.py` as new Segment events are onboarded; each new event should supply its own builder module and any enrichment logic required.
