from datetime import datetime, timedelta, timezone
import secrets, jwt
from pwdlib import PasswordHash
from app.core.config import settings
password_hash = PasswordHash.recommended()
def hash_password(value): return password_hash.hash(value)
def verify_password(value, hashed): return password_hash.verify(value, hashed)
def create_token(user_id):
    exp = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_minutes)
    return jwt.encode({"sub": str(user_id), "exp": exp}, settings.secret_key, algorithm="HS256")
def csrf_token(): return secrets.token_urlsafe(32)
