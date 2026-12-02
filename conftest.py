"""Repository-wide pytest setup."""

import os

# Fast password hashing in tests only (production default is 390 000 iterations, SEC-02).
os.environ.setdefault("PASSWORD_HASH_ITERATIONS", "1000")

import insurance_shared.security as _security

_security.PBKDF2_ITERATIONS = int(os.environ["PASSWORD_HASH_ITERATIONS"])
