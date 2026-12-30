import os
import tempfile
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import jwt

# throwaway keys and database, set before the app is imported
tmp = Path(tempfile.mkdtemp())
key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
(tmp / "private.pem").write_bytes(key.private_bytes(
    serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
    serialization.NoEncryption()))
(tmp / "public.pem").write_bytes(key.public_key().public_bytes(
    serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
os.environ["DATABASE_URL"] = f"sqlite:///{tmp}/test.db"
os.environ["JWT_PRIVATE_KEY_PATH"] = str(tmp / "private.pem")
os.environ["JWT_PUBLIC_KEY_PATH"] = str(tmp / "public.pem")

from app.services import security  # noqa: E402


def test_password_is_hashed_and_verified():
    hashed = security.hash_password("s3cret-pass")
    assert hashed != "s3cret-pass"
    assert security.verify_password("s3cret-pass", hashed)
    assert not security.verify_password("wrong", hashed)


def test_token_carries_user_id():
    token = security.create_access_token(42)
    payload = jwt.decode(token, security.PUBLIC_KEY, algorithms=["RS256"])
    assert payload["sub"] == "42"
