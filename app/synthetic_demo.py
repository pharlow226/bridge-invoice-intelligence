"""Server-side hash-bound authorization for the Administrator synthetic demonstration."""

import hashlib


ADMIN_HASH_ALLOWLIST_AUTHORIZATION = "admin_sha256_allowlist"


def admin_synthetic_demo_authorization(settings, role, document):
    """Authorize only exact server-configured PDF bytes in an Administrator workspace."""
    return admin_synthetic_demo_authorization_from_hashes(
        role, document, getattr(settings, "admin_demo_synthetic_sha256_allowlist", frozenset()),
    )


def admin_synthetic_demo_authorization_from_hashes(role, document, hashes):
    """Internal worker helper; callers must supply hashes from trusted runtime settings."""
    if role != "admin" or not isinstance(document, bytes) or not document:
        return None
    digest = hashlib.sha256(document).hexdigest()
    configured = hashes or ()
    return ADMIN_HASH_ALLOWLIST_AUTHORIZATION if digest in configured else None
