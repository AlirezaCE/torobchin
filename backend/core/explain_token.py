"""Signed "explain tokens".

/api/build and /api/upgrade put the explanation facts of their cards into a
token signed with DJANGO_SECRET_KEY. /api/explain only accepts such a token, so
nobody can send their own text to our paid LLM. Tokens expire after 1 hour.
"""
from django.core import signing

SALT = "torobchin-explain"
MAX_AGE_SECONDS = 60 * 60


def make_explain_token(kind: str, facts: list) -> str:
    return signing.dumps({"kind": kind, "facts": facts}, salt=SALT, compress=True)


def read_explain_token(token: str) -> dict | None:
    """Return {"kind": ..., "facts": [...]} or None if the token is fake,
    modified, expired or malformed."""
    try:
        data = signing.loads(token, salt=SALT, max_age=MAX_AGE_SECONDS)
    except signing.BadSignature:  # SignatureExpired is a subclass of BadSignature
        return None
    if not isinstance(data, dict):
        return None
    if data.get("kind") not in ("build", "upgrade"):
        return None
    if not isinstance(data.get("facts"), list):
        return None
    return data
