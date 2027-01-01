"""Open UK jobs at employers on the UK Home Office register of licensed sponsors -> jobs.json + sponsors.json.
1) downloads the latest Worker and Temporary Worker sponsor register (gov.uk, Open Government Licence v3.0);
2) matches its organisation names to the employer job boards in dougal-paw/ats-job-boards (boards.csv);
3) reads every matched board's public Greenhouse / Ashby / Lever API and keeps roles located in the UK.
Needs visa.py from ats-job-boards on PYTHONPATH. Usage: python scripts/ukjobs.py --boards boards.csv [--limit N]"""
import csv, collections, datetime, io, json, os, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
import visa  # dougal-paw/ats-job-boards scripts/visa.py

UA = {"User-Agent": "uk-visa-sponsor-jobs (+https://github.com/dougal-paw/uk-visa-sponsor-jobs)"}
REGISTER_PAGE = "https://www.gov.uk/api/content/government/publications/register-of-licensed-sponsors-workers"
LIST = {"greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true",
        "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}",
        "lever": "https://api.lever.co/v0/postings/{}?mode=json",
        "lever-eu": "https://api.eu.lever.co/v0/postings/{}?mode=json"}
HERE = os.path.dirname(os.path.abspath(__file__))
COMMON = {w.strip() for w in open(os.path.join(HERE, "common-words.txt"), encoding="utf-8") if w.strip()}
SUFFIX = re.compile(r"\b(limited|ltd|plc|llp|lp|llc|inc|incorporated|corp|corporation|co|company|group|holdings?|uk|gb|great britain|united kingdom|europe|emea|international|global|technologies|technology|tech|services|solutions|the|t a|trading as|bv|gmbh|sa|sas|ag|ab|pty|pte)\b")
# Generic one-word names that collide with unrelated registered sponsors.
BLOCK = {"titan", "grand", "healthcare", "wing", "bubble", "nexus", "astra", "affinity", "elite", "enable", "apex", "metron",
         "arcturus", "jellyfish", "harmony", "pulse", "summit", "vertex", "zenith", "horizon", "phoenix", "atlas", "orbit", "nova",
         "odyssey", "toast", "evergreen", "tudor", "amity", "hercules", "armada", "zeta", "laurel", "wasabi", "ramp", "nucleus", "duvo",
         "cirrus", "prima", "ripple", "maven", "cognition", "nous", "kinship", "stellar", "outset", "natter", "concentric", "hyde", "tempo", "lattice", "metropolis", "harness", "codal", "pylon", "flipper", "juicebox", "cresta", "acumen"}

def get(url, raw=False):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
                b = r.read()
                return b if raw else json.loads(b)
        except Exception as e:
            if getattr(e, "code", None) == 404: return None
            time.sleep(2 + 3 * attempt)
    return None

def norm(s):
    s = re.sub(r"\(.*?\)", " ", (s or "").lower().replace("&", " and "))
    s = re.sub(r"[^a-z0-9 ]", " ", s.replace(".", ""))
    return re.sub(r"\s+", " ", SUFFIX.sub(" ", s)).strip()

def register():
    page = get(REGISTER_PAGE)
    att = next(a for a in page["details"]["attachments"] if (a.get("url") or "").endswith(".csv"))
    rows = list(csv.DictReader(io.StringIO(get(att["url"], raw=True).decode("utf-8-sig"))))
    by = collections.defaultdict(list)
    for r in rows:
        r = {k.strip(): (v or "").strip() for k, v in r.items()}
        n = norm(r["Organisation Name"])
        if n: by[n].append(r)
    return by, {"url": att["url"], "updated": page.get("public_updated_at", "")[:10], "organisations": len({r["Organisation Name"].strip() for r in rows})}

def matchable(n):
    if len(n) < 4 or n in BLOCK: return False
    return " " in n or n not in COMMON  # one-word names must not be a common English word

FIELDS = [("healthcare", "Healthcare and care", r"nurs|\bcare\b|carer|health ?care|clinical|clinician|physio|pharmac|doctor|\bgp\b|medical|dental|midwi|therap|support worker|social work"),
          ("software-engineering", "Software engineering", r"software|developer|\bswe\b|full[- ]?stack|front[- ]?end|back[- ]?end|\bdevops|\bsre\b|site reliability|platform engineer|mobile|\bios\b|android|infrastructure|security|embedded|firmware|cloud|\bqa\b|test"),
          ("data-and-ai", "Data, ML and AI", r"\bdata\b|machine learning|\bml\b|\bai\b|analytics|analyst|research scien|applied scien|computer vision|\bllm|deep learning|quant"),
          ("engineering-and-hardware", "Engineering and hardware", r"hardware|electrical|mechanical|aerospace|manufactur|robotic|\brf\b|asic|fpga|semiconductor|structural|civil|chemical|systems engineer|engineer"),
          ("product-and-design", "Product and design", r"product|design|\bux\b|\bui\b|creative"),
          ("finance-legal-and-people", "Finance, legal and people", r"financ|accounting|accountant|\bfp&a|\btax\b|audit|treasury|payroll|legal|counsel|lawyer|solicitor|paralegal|compliance|risk|people|\bhr\b|human resources|talent|recruit"),
          ("sales-and-customer", "Sales and customer success", r"sales|account (executive|manager|director)|business development|\bbdr\b|\bsdr\b|customer|client|support|solutions? (consultant|architect)|partnership"),
          ("marketing-and-communications", "Marketing and communications", r"marketing|brand|content|communications|\bpr\b|social media|seo|growth|copywrit|editor|journalis"),
          ("operations-and-other", "Operations and other", r".")]
FIELDS = [(s, n, re.compile(r, re.I)) for s, n, r in FIELDS]
def field(t): return next(s for s, _, r in FIELDS if r.search(t))
SENIOR = re.compile(r"\b(senior|sr\.?|staff|principal|lead|head|director|vp|vice president|chief|manager|architect|partner)\b", re.I)
JUNIOR = re.compile(r"\b(graduate|grad|junior|jr\.?|entry[- ]level|early careers?|apprentice|trainee|intern(ship)?|placement|associate)\b", re.I)
def level(t): return "senior" if SENIOR.search(t) else "junior" if JUNIOR.search(t) else "mid"

def jobs(item):
    row, sponsor = item
    ats, slug = row["ats"], row["slug"]
    if ats.startswith("lever"): time.sleep(1)
    data = get(LIST[ats].format(slug))
    if not data: return []
    out = []
    if ats == "greenhouse":
        for j in data.get("jobs", []):
            out.append(dict(title=j.get("title"), url=j.get("absolute_url"), posted=j.get("first_published") or j.get("updated_at"),
                            locs=[(j.get("location") or {}).get("name")] + [o.get("location") or o.get("name") for o in j.get("offices") or []],
                            text=visa.strip(j.get("content"))))
    elif ats == "ashby":
        for j in data.get("jobs", []):
            if not j.get("isListed", True): continue
            out.append(dict(title=j.get("title"), url=j.get("jobUrl"), posted=j.get("publishedAt"),
                            locs=[j.get("location"), ((j.get("address") or {}).get("postalAddress") or {}).get("addressCountry")] + [x.get("location") for x in j.get("secondaryLocations") or []],
                            text=j.get("descriptionPlain") or visa.strip(j.get("descriptionHtml")), remote=j.get("isRemote")))
    else:
        for j in data:
            c = j.get("categories") or {}
            out.append(dict(title=j.get("text"), url=j.get("hostedUrl"),
                            posted=datetime.datetime.utcfromtimestamp(j["createdAt"] / 1000).isoformat() + "Z" if j.get("createdAt") else None,
                            locs=[c.get("location"), j.get("country")] + list(c.get("allLocations") or []),
                            text=" \n".join([j.get("descriptionPlain") or "", j.get("additionalPlain") or ""] + [visa.strip(l.get("content")) for l in j.get("lists") or []]),
                            remote=j.get("workplaceType") == "remote"))
    keep = []
    for o in out:
        o["locs"] = [l for l in dict.fromkeys((x or "").strip() for x in o["locs"]) if l]
        cs = visa.countries(o["locs"])
        if "United Kingdom" not in cs or not o["title"] or not o["url"]: continue
        o["countries"] = sorted(cs)
        o["visa"], o["visa_quote"] = visa.classify(o.pop("text") or "")
        o["company"] = row["company_name"] or slug.replace("-", " ").title()
        o["sponsor"] = sponsor["Organisation Name"]
        o["sponsor_town"] = sponsor["Town/City"]
        o["routes"] = sponsor["routes"]
        o["rating"] = sponsor["rating"]
        o["ats"], o["board"] = ats, row["board_url"]
        o["field"], o["level"] = field(o["title"]), level(o["title"])
        o["posted"] = (o["posted"] or "")[:10]
        o["title"] = re.sub(r"\s+", " ", o["title"]).strip()
        keep.append(o)
    return keep

def main():
    limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else None
    path = sys.argv[sys.argv.index("--boards") + 1] if "--boards" in sys.argv else "boards.csv"
    reg, regmeta = register()
    matched = []
    for r in csv.DictReader(open(path, encoding="utf-8")):
        if r["ats"] not in LIST: continue
        n = norm(r["company_name"] or r["slug"].replace("-", " "))
        if not matchable(n) or n not in reg: continue
        rs = reg[n]
        best = next((x for x in rs if x["Route"] == "Skilled Worker"), rs[0])
        sp = dict(best, routes=sorted({x["Route"] for x in rs}),
                  rating="A" if any("A rating" in x["Type & Rating"] for x in rs) else "B" if any("B rating" in x["Type & Rating"] for x in rs) else "")
        matched.append((r, sp))
    matched = matched[:limit] if limit else matched
    print("matched boards", len(matched), file=sys.stderr)
    res = []
    with ThreadPoolExecutor(6) as ex:
        for x in ex.map(jobs, [m for m in matched if not m[0]["ats"].startswith("lever")]): res += x
    with ThreadPoolExecutor(1) as ex:
        for x in ex.map(jobs, [m for m in matched if m[0]["ats"].startswith("lever")]): res += x
    seen, uniq = set(), []
    for o in res:
        if o["url"] not in seen: seen.add(o["url"]); uniq.append(o)
    uniq.sort(key=lambda o: (o["posted"] or "", o["company"].lower()), reverse=True)
    sponsors = sorted({(o["company"], o["sponsor"], o["sponsor_town"], o["board"]) for o in uniq})
    meta = {"generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "register": regmeta,
            "boardsMatched": len(matched), "employersWithUkJobs": len({s[3] for s in sponsors}), "jobs": len(uniq),
            "byVisa": dict(collections.Counter(o["visa"] or "silent" for o in uniq)),
            "byLevel": dict(collections.Counter(o["level"] for o in uniq))}
    json.dump({"meta": meta, "jobs": uniq}, open("jobs.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(json.dumps(meta))

if __name__ == "__main__":
    main()
