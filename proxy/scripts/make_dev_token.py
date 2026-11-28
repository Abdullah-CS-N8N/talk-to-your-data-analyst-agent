"""Generate an HS256 dev JWT for testing user A / user B with curl."""

import os
import sys
import time

import jwt


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python scripts/make_dev_token.py <user_id>", file=sys.stderr)
        sys.exit(1)

    user_id = sys.argv[1]
    secret = os.getenv("SUPABASE_JWT_SECRET", "").strip()
    if not secret:
        print("Error: SUPABASE_JWT_SECRET is not set.", file=sys.stderr)
        sys.exit(1)

    now = int(time.time())
    payload = {
        "sub": user_id,
        "aud": "authenticated",
        "iat": now,
        "exp": now + 3600,
    }
    token = jwt.encode(payload, secret, algorithm="HS256")
    print(token)


if __name__ == "__main__":
    main()
