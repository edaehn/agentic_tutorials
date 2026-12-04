# redact_logs

`redact_logs.py` reads a log and writes it back with two changes. An API key shaped like `sk-` followed by 20 or more letters or digits becomes `[REDACTED_API_KEY]`. An email address becomes `[USER_HASH_…]`, eight hex characters from an HMAC of the address.

The patterns are from [The digital butler or Trojan horse?](https://daehnhardt.com/blog/2026/03/27/your-digital-butler-or-a-leaky-sieve/). The post shows the function. This folder adds the command around it.

## What you need

Python 3.9 or newer. Nothing outside the standard library.

Set `AUDIT_HASH_SALT` to a long random string and keep it. The same address with the same salt always produces the same hash, so you can still see that one sender appears five times. A different salt produces a different hash. If the variable is missing, or still set to `change-me-in-prod`, the script stops and writes nothing.

## Run it

```bash
export AUDIT_HASH_SALT="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"

python3 redact_logs.py audit.log
python3 redact_logs.py audit.log -o audit.redacted.log
python3 redact_logs.py < audit.log > audit.redacted.log
```

Store the salt somewhere other than the log. Lose the salt and the hashes cannot be matched to later runs.

## What it leaves alone

It does not look for every kind of secret. A key that does not start with `sk-`, a phone number, and a name all pass through. The post's own advice still holds: a dedicated detector such as Presidio belongs in a production pipeline, in front of this filter. This script is the small version, for a log you are about to keep.
