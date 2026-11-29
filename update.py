"""يجلب الجديد من المصادر في sources.json ويكتب data.json"""
import json, re, html, urllib.request, datetime as dt
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (makani)", "Accept-Language": "en", "Cookie": "SOCS=CAI"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read(5_000_000)

def channel_id(url):
    m = re.search(r"/channel/(UC[\w-]{22})", url)
    if m: return m.group(1)
    page = fetch(url).decode("utf-8", "ignore")
    m = (re.search(r'<link rel="canonical" href="https://www\.youtube\.com/channel/(UC[\w-]{22})"', page)
         or re.search(r'"externalId":"(UC[\w-]{22})"', page))
    if not m: raise ValueError("channel id not found")
    return m.group(1)

def tag(e): return e.tag.split("}")[-1]

def iso(text):
    if not text: return ""
    try: d = dt.datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    except ValueError:
        try: d = parsedate_to_datetime(text.strip())
        except (ValueError, TypeError): return ""
    if d.tzinfo is None: d = d.replace(tzinfo=dt.timezone.utc)
    return d.astimezone(dt.timezone.utc).isoformat()

def parse(raw, limit):
    out = []
    for e in ET.fromstring(raw).iter():
        if tag(e) not in ("item", "entry"): continue
        title = link = date = vid = ""
        for c in e:
            t = tag(c)
            if t == "title": title = html.unescape("".join(c.itertext())).strip()
            elif t == "link" and c.get("rel", "alternate") == "alternate": link = c.get("href") or (c.text or "").strip()
            elif t in ("pubDate", "published", "date") or (t == "updated" and not date): date = iso(c.text)
            elif t == "videoId": vid = c.text
        if title and link.startswith(("https://", "http://")):
            out.append({"title": title, "url": link, "date": date, "video": vid, "short": "/shorts/" in link})
        if len(out) >= limit: break
    return out

def main():
    sections = json.load(open("sources.json", encoding="utf-8"))
    try: old = json.load(open("data.json", encoding="utf-8"))
    except (OSError, ValueError): old = {}
    ids, items, failed, ok = old.get("ids", {}), [], [], 0
    previous = old.get("items", [])
    for s in sections:
        for kind, group in (("news", s.get("feeds", [])), ("video", s.get("channels", []))):
            for src in group:
                try:
                    url = src["url"]
                    if kind == "video":
                        ids[url] = ids.get(url) or channel_id(url)
                        url = "https://www.youtube.com/feeds/videos.xml?channel_id=" + ids[src["url"]]
                    got = parse(fetch(url), 8 if kind == "news" else 4)
                    if not got: raise ValueError("no items")
                    ok += 1
                    for i in got:
                        i.update(section=s["id"], kind=kind, source=src["name"], lang=src["lang"])
                    items += got
                except Exception as err:
                    failed.append({"name": src["name"], "error": str(err)[:120]})
                    items += [i for i in previous if i["section"] == s["id"] and i["source"] == src["name"]]
                    print("FAILED", src["name"], err)
    items.sort(key=lambda i: i["date"], reverse=True)
    json.dump({"updated": dt.datetime.now(dt.timezone.utc).isoformat(), "items": items, "failed": failed, "ids": ids},
              open("data.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"ok sources: {ok}, failed: {len(failed)}, items: {len(items)}")
    if ok == 0: raise SystemExit("no source could be read")

if __name__ == "__main__":
    main()
