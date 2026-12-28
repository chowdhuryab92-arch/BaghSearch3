#!/usr/bin/env python3
"""Apple-এর অফিসিয়াল Search API থেকে অ্যাপের তথ্য ইনডেক্সে রাখে (মিনিটে ২০-এর কম কল)।"""
import json, os, time, urllib.parse, urllib.request
import store

TERMS = "bangladesh,bangla,bkash,nagad,education,news,quran,jobs,health,facebook,instagram,x twitter,whatsapp,messenger,telegram,imo,youtube,tiktok,snapchat,linkedin".split(",")

def run(terms=TERMS):
    added, country = 0, os.environ.get("BAGH_APP_COUNTRY", "us")
    for i, t in enumerate(terms):
        if i: time.sleep(3.5)
        url = "https://itunes.apple.com/search?" + urllib.parse.urlencode({"term": t, "country": country, "entity": "software", "limit": 15})
        try:
            with urllib.request.urlopen(url, timeout=15) as r: rows = json.load(r).get("results", [])
        except (OSError, ValueError) as e:
            print("অ্যাপ আনা যায়নি:", t, e); continue
        for a in rows:
            link = (a.get("trackViewUrl") or "").split("?")[0]
            if link:
                added += store.add_page(link, f"{a.get('trackName', '')} — App Store অ্যাপ",
                    f"{a.get('sellerName', '')} · {a.get('primaryGenreName', '')} · {a.get('description', '')[:600]}", src="appstore")
    print(f"📱 নতুন অ্যাপ: {added}")
    return added

if __name__ == "__main__":
    run()
