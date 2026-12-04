#!/usr/bin/env python3
"""Replace API keys and hash email addresses in a log.

Reads a file, or standard input, and writes the redacted text to standard
output. AUDIT_HASH_SALT must be set. The same address with the same salt
always produces the same short hash.

The patterns are from the digital-butler post. A missing salt stops the
script, rather than hashing every address with a shared placeholder.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import os
import re
import sys
from pathlib import Path

SECRET_PATTERNS = [
    (r"sk-[A-Za-z0-9]{20,}", "[REDACTED_API_KEY]"),
]
EMAIL_PATTERN = r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
PLACEHOLDER_SALT = "change-me-in-prod"
AUDIT_HASH_SALT = b""


def load_salt() -> bytes:
    salt = os.environ.get("AUDIT_HASH_SALT", "")
    if not salt or salt == PLACEHOLDER_SALT:
        sys.exit(
            "AUDIT_HASH_SALT is not set. "
            "Refusing to hash addresses with a shared placeholder."
        )
    return salt.encode()


def pseudonymize_email(match: re.Match) -> str:
    email = match.group(0).lower().encode()
    digest = hmac.new(AUDIT_HASH_SALT, email, hashlib.sha256).hexdigest()[:8]
    return f"[USER_HASH_{digest}]"


def redact_sensitive(text: str) -> str:
    redacted = text
    for pattern, replacement in SECRET_PATTERNS:
        redacted = re.sub(pattern, replacement, redacted)
    redacted = re.sub(EMAIL_PATTERN, pseudonymize_email, redacted)
    return redacted


def main() -> int:
    global AUDIT_HASH_SALT
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", nargs="?", type=Path, help="log file (default: stdin)")
    parser.add_argument("-o", "--output", type=Path, help="write here instead of stdout")
    args = parser.parse_args()

    AUDIT_HASH_SALT = load_salt()
    if args.path is None:
        text = sys.stdin.read()
    else:
        text = args.path.read_text(encoding="utf-8", errors="replace")
    redacted = redact_sensitive(text)
    if args.output is None:
        sys.stdout.write(redacted)
    else:
        args.output.write_text(redacted, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
