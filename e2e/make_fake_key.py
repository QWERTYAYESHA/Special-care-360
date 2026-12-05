import json
import os
import sys

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

path = os.path.join("..", "backend", "serviceAccountKey.json")
if os.path.exists(path):
    sys.exit("serviceAccountKey.json already exists - not overwriting")

key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
pem = key.private_bytes(
    serialization.Encoding.PEM,
    serialization.PrivateFormat.PKCS8,
    serialization.NoEncryption(),
).decode()

data = {
    "type": "service_account",
    "project_id": "demo-special-care-360",
    "private_key_id": "fake-e2e-key",
    "private_key": pem,
    "client_email": "e2e@demo-special-care-360.iam.gserviceaccount.com",
    "client_id": "000000000000000000000",
    "token_uri": "https://oauth2.googleapis.com/token",
}
with open(path, "w") as f:
    json.dump(data, f, indent=2)
print("fake key written (synthetic, gitignored)")