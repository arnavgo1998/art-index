"""Download pictures for cover mock-ups: each argument is name=URL or name=met:ID. Saves to out/."""
import json
import os
import sys
import time
import urllib.request

UA = {"User-Agent": "art-index (github.com/arnavgo1998/art-index)", "AIC-User-Agent": "art-index (github.com/arnavgo1998/art-index)"}
os.makedirs("out", exist_ok=True)
for arg in sys.argv[1:]:
    name, src = arg.split("=", 1)
    try:
        if src.startswith("met:"):
            with urllib.request.urlopen(urllib.request.Request(
                    f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{src[4:]}", headers=UA), timeout=60) as r:
                src = json.load(r)["primaryImage"]
        with urllib.request.urlopen(urllib.request.Request(src, headers=UA), timeout=120) as r:
            data = r.read()
        open(f"out/{name}.jpg", "wb").write(data)
        print("ok", name, len(data))
    except Exception as e:  # noqa: BLE001
        print("fail", name, e)
    time.sleep(1)
