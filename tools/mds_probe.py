"""Look at what the Museum Data Service extract token returns: totals, which museums, which fields.

Reads the token from the MDS_TOKEN environment variable (a repository secret) and never prints it.
"""
import collections
import json
import os
import sys
import urllib.parse
import urllib.request

tok = os.environ.get("MDS_TOKEN", "").strip()
if not tok:
    sys.exit("MDS_TOKEN is not set")
url = "https://api.museumdata.uk/api/v1/extract?" + urllib.parse.urlencode({"resume": tok})
orgs, types, images = collections.Counter(), collections.Counter(), collections.Counter()
seen = 0
for batch in range(int(sys.argv[1]) if len(sys.argv) > 1 else 5):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "art-index (github.com/arnavgo1998/art-index)"}),
                                timeout=120) as r:
        d = json.load(r)
    if batch == 0:
        print("STATS", json.dumps(d.get("stats")), "has_next", d.get("has_next"))
    recs = d.get("data") or []
    for rec in recs:
        seen += 1
        orgs[(rec.get("@admin") or {}).get("data_source", {}).get("organisation")] += 1

        def walk(units, path=""):
            for u in units or []:
                t = u.get("type")
                types[t] += 1
                if t and ("image" in t or "media" in t or "uri" in t or "url" in t) and "value" in u:
                    images[t] += 1
                walk(u.get("units"), t)
        walk((rec.get("@document") or {}).get("units"))
        if seen in (1, 300):
            print("SAMPLE", json.dumps(rec, ensure_ascii=False)[:3000])
    if not d.get("has_next") or not d.get("next_url"):
        break
    url = d["next_url"]
print("SEEN", seen)
print("ORGS", orgs.most_common(30))
print("TYPES", types.most_common(80))
print("IMAGE-ISH", images.most_common(20))
