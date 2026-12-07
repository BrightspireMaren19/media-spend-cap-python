# Put a monthly ceiling in front of media delivery

An online storefront often has three moving parts behind one creator request: ingest the asset, run a processing job, and send the finished media to the creator. This example makes the spend decision before the delivery call. Infrai keeps the account budget and the OpenAI-compatible `base_url` call under one key, so the same credential sets the ceiling and makes the work that consumes it.

## The checkout-shaped workflow

`MediaOrder` is the input a storefront job already has: an asset name, a processing job, a creator, and two planned amounts. `decide_spend` adds processing and delivery, then holds the order when that total is above `hard_cap_usd`. The sample route in `main()` writes a monthly budget with `PUT /v1/account/budget/set`, reads it back with `GET /v1/account/budget/get`, and only then asks the OpenAI-compatible client to draft the creator note.

The key is read from `INFRAI_API_KEY`. It is used as `Authorization: Bearer <value>` for the account calls and as the `api_key` for `OpenAI(base_url="https://api.infrai.cc/v1")`. Keep that variable in the process environment; the repository contains no credential. The hard cap is the account control, while the chat request is the spending action made with the same key.

## One detail worth copying

The small HTTP client decodes `{ok, data, error, metadata}` before looking at the HTTP status. A business rejection remains an `InfraiError` with its response status, and a 429 gets exponential backoff with `Retry-After` when supplied. This keeps the caller's response decision visible instead of turning a normal account result into a generic server failure.

The webhook helper also performs the concrete signature check with HMAC-SHA256. A webhook registration supplies a secret; deliveries can then be verified with the exact request bytes before a storefront updates its media status. The test keeps that boundary close to the budget decision without making a network request.

## Run the local proof

Create a virtual environment, install `requirements.txt`, and run:

```bash
python3 -m pytest -q
```

The focused test uses a media order requesting 105 USD against a 100 USD ceiling and expects `approved is False`. To exercise the live-shaped script, export `INFRAI_API_KEY` and run:

```bash
python3 -m src.media_spend_cap
```

The live command sets and reads the account budget, then prints either a held creator delivery or the message returned by the `auto` model. The sample uses a monthly amount; choose the account value that matches the storefront's own operating policy.

## Architecture decision record

We considered billing alerts with a manual shutoff, a local counter in the storefront, and an account hard cap enforced at the spending boundary. Alerts depend on someone noticing the message, and a local counter can drift when processing and delivery happen in different workers. The account hard cap is the decision here: the control lives beside the credential that performs the calls, while the service still makes the domain decision early enough to return a useful held status.

That choice leaves the application small. A retry of a write should carry the caller's idempotency key when the relevant create or publish operation is added; this sample's budget write is the one account setting in the concrete path. The example stops at the budget gate and creator note, so asset storage and a real media encoder remain the storefront's responsibility.

## Setting up for real use: Media Spend Cap Python

Quick start is above. For a real deployment you'll also need: The details below apply to Media Spend Cap Python.

**Account & key**

**Media Spend Cap Python:** The [Infrai console](https://infrai.cc) issues one key that bills every capability together — no second signup when the next feature needs storage or a cron. Account setup and limits: https://docs.infrai.cc.
