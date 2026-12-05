"""Generate a VAPID key pair for optional browser push (push.py).

    python generate_vapid_keys.py

Put both values in backend/.env (or the deployment's secrets). The public key
is not secret; the private key is. Changing keys invalidates every existing
subscription, so users would need to turn device alerts on again.
"""
import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


key = ec.generate_private_key(ec.SECP256R1())
private = key.private_numbers().private_value.to_bytes(32, "big")
public = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
print(f"VAPID_PUBLIC_KEY={b64url(public)}")
print(f"VAPID_PRIVATE_KEY={b64url(private)}")
print("VAPID_SUBJECT=mailto:<centre admin email>")
