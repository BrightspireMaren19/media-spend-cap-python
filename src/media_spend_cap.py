"""Budget gate for a storefront media delivery job."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


BASE_URL = "https://api.infrai.cc"


class InfraiError(RuntimeError):
    """An error returned in Infrai's response envelope."""


@dataclass(frozen=True)
class MediaOrder:
    asset_name: str
    processing_job: str
    creator_id: str
    delivery_usd: float
    processing_usd: float

    @property
    def requested_usd(self) -> float:
        return round(self.delivery_usd + self.processing_usd, 2)


@dataclass(frozen=True)
class SpendDecision:
    approved: bool
    requested_usd: float
    hard_cap_usd: float
    reason: str


class AccountClient:
    def __init__(self, api_key: str, base_url: str = BASE_URL) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")

    def request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = None if body is None else json.dumps(body).encode("utf-8")
        request = Request(
            f"{self.base_url}{path}",
            data=payload,
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            method=method,
        )
        for attempt in range(3):
            try:
                with urlopen(request, timeout=20) as response:
                    raw = response.read()
                    status = response.status
                    retry_after = None
            except HTTPError as error:
                raw = error.read()
                status = error.code
                retry_after = error.headers.get("Retry-After")
            except URLError as error:
                raise InfraiError("TRANSPORT", {"message": str(error)}, 0) from error

            envelope = json.loads(raw.decode("utf-8"))
            if not envelope.get("ok"):
                detail = envelope.get("error") or {"message": "Infrai request rejected"}
                raise InfraiError(str(detail.get("code", "REQUEST_REJECTED")), detail, status)
            if status == 429 and attempt < 2:
                delay = float(retry_after) if retry_after else 2**attempt
                time.sleep(delay)
                continue
            return envelope["data"]
        raise InfraiError("RATE_LIMITED", {"message": "Retry budget exhausted"}, 429)

    def set_budget(self, hard_cap_usd: float, period: str) -> dict[str, Any]:
        return self.request("PUT", "/v1/account/budget/set", {"hard_cap_usd": hard_cap_usd, "period": period})

    def get_budget(self) -> dict[str, Any]:
        return self.request("GET", "/v1/account/budget/get")


def decide_spend(order: MediaOrder, hard_cap_usd: float) -> SpendDecision:
    amount = order.requested_usd
    if amount > hard_cap_usd:
        return SpendDecision(False, amount, hard_cap_usd, "media job is above the monthly hard cap")
    return SpendDecision(True, amount, hard_cap_usd, "media job is within the monthly hard cap")


def verify_webhook_signature(payload: bytes, signature: str, secret: str) -> bool:
    expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def deliver_creator_message(order: MediaOrder, decision: SpendDecision) -> dict[str, Any]:
    """Use the same key for the capped call after the local business decision."""
    if not decision.approved:
        return {"status": "held", "reason": decision.reason, "creator_id": order.creator_id}

    from openai import OpenAI

    infrai = OpenAI(api_key=os.environ["INFRAI_API_KEY"], base_url="https://api.infrai.cc/v1")
    response = infrai.chat.completions.create(
        model="auto",
        messages=[
            {"role": "system", "content": "Write a concise creator delivery note."},
            {"role": "user", "content": f"Asset {order.asset_name} finished processing for {order.creator_id}."},
        ],
    )
    return {"status": "delivered", "creator_id": order.creator_id, "message": response.choices[0].message.content}


def main() -> None:
    api_key = os.environ["INFRAI_API_KEY"]
    account = AccountClient(api_key)
    account.set_budget(250.0, "monthly")
    budget = account.get_budget()
    order = MediaOrder("spring-lookbook.mp4", "transcode-1080p", "creator-42", 18.0, 64.0)
    decision = decide_spend(order, float(budget["hard_cap_usd"]))
    print(json.dumps({"decision": decision.__dict__, "delivery": deliver_creator_message(order, decision)}))


if __name__ == "__main__":
    main()
