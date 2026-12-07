import hashlib
import hmac

from src.media_spend_cap import MediaOrder, decide_spend, verify_webhook_signature


def test_media_order_is_held_at_the_cap_before_creator_delivery():
    order = MediaOrder("checkout-video.mp4", "transcode-1080p", "creator-7", 30.0, 75.0)

    decision = decide_spend(order, hard_cap_usd=100.0)

    assert decision.approved is False
    assert decision.requested_usd == 105.0
    assert decision.reason == "media job is above the monthly hard cap"


def test_webhook_signature_is_verified_with_registered_secret():
    payload = b'{"event":"video.job.completed"}'
    signature = hmac.new(b"creator-secret", payload, hashlib.sha256).hexdigest()

    assert verify_webhook_signature(payload, signature, "creator-secret") is True
