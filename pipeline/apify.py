"""Apify with more than one key: the first key that works is used, the next one only when a key is refused or out of credit."""
import re
import requests
from . import config

NO_CREDIT = "monthly usage"      # Apify's wording when the free credit is used up
_dead = set()                    # keys that failed in this run (their position, never the key itself)


def post(url, params, body, timeout):
    """(response, headers) from the first key Apify accepts, or (last refusal or None, None) if none is accepted."""
    last = None
    for n, token in enumerate(config.APIFY_TOKENS, 1):
        if n in _dead:
            continue
        head = {"Authorization": f"Bearer {token}"}
        r = requests.post(url, params=params, headers=head, json=body, timeout=timeout)
        if r.status_code in (401, 402, 403) or (r.status_code >= 400 and NO_CREDIT in r.text):
            why = "is out of credit" if NO_CREDIT in r.text else f"was refused ({r.status_code})"
            back = re.findall(r"until ([^.\"]+)", r.text)
            print(f"[apify] key {n} {why}{' until ' + back[0] if back else ''}", flush=True)
            _dead.add(n)
            last = r
            continue
        print(f"[apify] using key {n} of {len(config.APIFY_TOKENS)}", flush=True)
        return r, head
    return last, None
