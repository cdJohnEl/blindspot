"""Check that an exported dossier hasn't been changed: python -m app.verify_dossier FILE [SIGNING_KEY]"""
import json
import sys

from .core.exporter import verify

if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    ok = verify(json.load(open(sys.argv[1], encoding="utf-8")), sys.argv[2] if len(sys.argv) > 2 else "")
    print("Valid: the dossier is unchanged." if ok else "INVALID: the dossier was changed or the key is wrong.")
    sys.exit(not ok)
