import base64
import binascii
import re
from urllib.parse import urlsplit
from cryptography.hazmat.primitives.asymmetric import ec
from requests import Session


PUSH_HOSTS = {"fcm.googleapis.com", "updates.push.services.mozilla.com", "web.push.apple.com", "wns2-par02p.notify.windows.com"}


def validate_subscription(payload):
    endpoint = payload.get("endpoint")
    keys = payload.get("keys")
    if not isinstance(endpoint, str) or not 1 <= len(endpoint) <= 2048 or not isinstance(keys, dict):
        raise ValueError("Invalid browser subscription.")
    try:
        url = urlsplit(endpoint)
        host = url.hostname or ""
        if (
            url.scheme != "https" or (host not in PUSH_HOSTS and not host.endswith(".notify.windows.com"))
            or url.username is not None or url.password is not None
            or url.port not in (None, 443) or not url.path or url.fragment
        ):
            raise ValueError

        def decode(key):
            value = keys.get(key)
            if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", value):
                raise ValueError
            return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))

        public_key = decode("p256dh")
        if len(public_key) != 65 or len(decode("auth")) != 16:
            raise ValueError
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), public_key)
    except (ValueError, binascii.Error):
        raise ValueError("Invalid or unsupported browser subscription.") from None
    return {"endpoint": endpoint, "keys": {"p256dh": keys["p256dh"], "auth": keys["auth"]}}


class _PushSession(Session):
    def request(self, method, url, **kwargs):
        kwargs["allow_redirects"] = False
        return super().request(method, url, **kwargs)


def send_issue_push(subscription, private_key, subject):
    from pywebpush import WebPushException, webpush

    with _PushSession() as session:
        try:
            response = webpush(
                subscription_info=subscription,
                data="new_issue",
                vapid_private_key=private_key,
                vapid_claims={"sub": subject},
                ttl=3600,
                timeout=5,
                requests_session=session,
            )
        except WebPushException as error:
            return error.response.status_code if error.response is not None else 0
    return response.status_code
