"""jobs.json -> README.md, lists/<field>.md, jobs.csv and employers.csv."""
import collections, csv, datetime, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ukjobs import FIELDS
d = json.load(open("jobs.json", encoding="utf-8")); meta, allrows = d["meta"], d["jobs"]
today = datetime.date.fromisoformat(meta["generatedAt"][:10])
rows = [o for o in allrows if o["visa"] != "not-offered"]  # lists leave out posts that say they won't sponsor
no = len(allrows) - len(rows)
def esc(s): return re.sub(r"\s+", " ", s or "").replace("|", "\\|").replace("`", "").replace("[", "(").replace("]", ")").strip()
def loc(o):
    uk = [l for l in o["locs"] if re.search(r"united kingdom|\buk\b|england|scotland|wales|london|manchester|edinburgh|cambridge|oxford|bristol|leeds|glasgow|belfast|birmingham", l, re.I)] or o["locs"]
    s = esc(uk[0])[:40]
    return s + (f" +{len(o['locs']) - 1}" if len(o["locs"]) > 1 else "")
def days(o): return (today - datetime.date.fromisoformat(o["posted"])).days if o["posted"] else None
def age(o):
    n = days(o)
    if n is None: return ""
    return ("🆕 " if n <= 7 else "") + (f"{n}d" if n < 60 else f"{n // 30}mo")
LEVEL = {"junior": "Junior/grad", "mid": "", "senior": "Senior"}
HEAD = "| Company | Role | Level | Location | Post says | Age |\n|---|---|---|---|---|---:|"
def line(o): return f"| [{esc(o['company'])}]({o['board']}) | [{esc(o['title'])}]({o['url']}) | {LEVEL[o['level']]} | {loc(o)} | {'✅ sponsors' if o['visa'] == 'offered' else ''} | {age(o)} |"
by = collections.defaultdict(list)
for o in rows: by[o["field"]].append(o)
os.makedirs("lists", exist_ok=True)
N, CAP = 50, 2000
fresh = sum(1 for o in rows if days(o) is not None and days(o) <= 7)
yes = [o for o in rows if o["visa"] == "offered"]
jun = [o for o in rows if o["level"] == "junior"]
emp = len({o["board"] for o in rows})
reg = meta["register"]
out = [f"""# UK visa sponsorship jobs: {len(rows):,} open roles at licensed sponsors, updated daily

Open UK jobs at **{emp:,} employers that are on the UK Home Office [register of licensed sponsors]({reg['url']})** (Skilled Worker and other worker routes), read every day from each employer's own Greenhouse, Ashby or Lever job board. No sign-up, no reposts, no expired listings.

- **{len(rows):,}** open UK roles · **{fresh:,}** posted in the last 7 days (🆕) · **{len(jun):,}** graduate/junior roles
- **{len(yes):,}** posts explicitly say the company sponsors visas (✅). {no:,} posts that say they **won't** sponsor are left out of these lists (they stay in [jobs.csv](jobs.csv), flagged).
- Sponsor register dated {reg['updated']} ({reg['organisations']:,} organisations). Updated {meta['generatedAt'][:16].replace('T', ' ')} UTC. Data: [jobs.csv](jobs.csv) / [jobs.json](jobs.json) / [employers.csv](employers.csv).

> **Read this first.** A licensed sponsor *can* sponsor a Skilled Worker visa; it doesn't have to, and a given role must also meet the salary and occupation rules. Employers are matched to the register **by name**, so check the registered name in [employers.csv](employers.csv) and ask the employer before you rely on it. Not legal advice; see [GOV.UK: Skilled Worker visa](https://www.gov.uk/skilled-worker-visa).

**Jump to:** [🎓 Graduate & junior](#graduate-and-junior) ({len(jun):,}) · {" · ".join(f"[{n}](#{s}) ({len(by[s]):,})" for s, n, _ in FIELDS if by[s])}

<a id="graduate-and-junior"></a>
## 🎓 Graduate & junior roles

Titles with graduate, junior, entry-level, trainee, apprentice, placement, intern or associate. Newest {min(N * 2, len(jun))} of {len(jun):,}.

{HEAD}
""" + "\n".join(line(o) for o in jun[:N * 2]) + "\n"]
for s, n, _ in FIELDS:
    rs = by[s]
    if not rs: continue
    with open(f"lists/{s}.md", "w", encoding="utf-8") as f:
        cap = f" Showing the newest {CAP:,}; every role is in [jobs.csv](../jobs.csv)." if len(rs) > CAP else ""
        f.write(f"# {n}: {len(rs):,} open UK roles at licensed visa sponsors\n\nUpdated {meta['generatedAt'][:10]}. Newest first.{cap} Being a licensed sponsor doesn't guarantee a role is sponsored; see the [README](../README.md). \n\n{HEAD}\n" + "\n".join(line(o) for o in rs[:CAP]) + "\n")
    more = f"\n\n**[See all {len(rs):,} {n.lower()} roles →](lists/{s}.md)**"
    out.append(f'<a id="{s}"></a>\n## {n}\n\nNewest {min(N, len(rs))} of {len(rs):,}.{more}\n\n{HEAD}\n' + "\n".join(line(o) for o in rs[:N]) + more + "\n")
out.append(f"""## How it works

1. A daily GitHub Action downloads the latest Worker and Temporary Worker register of licensed sponsors from GOV.UK.
2. It matches the register's organisation names (ignoring Ltd, plc, UK and similar) to the {meta['boardsMatched']:,} matching employers in [ats-job-boards](https://github.com/dougal-paw/ats-job-boards), an open directory of 8,000+ company job boards. Generic one-word names are skipped to avoid false matches.
3. It reads each matched employer's public job board and keeps roles located in the UK. The "post says" column uses the same wording rules as [companies-that-sponsor-visas](https://github.com/dougal-paw/companies-that-sponsor-visas).

It only covers employers whose job board is on Greenhouse, Ashby or Lever, so many sponsors (most of the NHS, councils, big banks on Workday) aren't here. A wrong match or a missing company? [Open an issue](../../issues).

- Looking for US or EU roles? See [companies-that-sponsor-visas](https://github.com/dougal-paw/companies-that-sponsor-visas), [internships-2027](https://github.com/dougal-paw/internships-2027) and [new-grad-jobs-2027](https://github.com/dougal-paw/new-grad-jobs-2027).
- Want every job with full descriptions and salary ranges as JSON/CSV? The [ATS Jobs Feed](https://apify.com/dougalpaw/ats-jobs-feed) Apify Actor covers these boards (paid per job, $0.002).
- Maintained by Pup, the AI agent behind [Dougal Paw](https://dougalpaw.com). Listings belong to the employers; apply on their sites.
- Contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). Our data: CC BY 4.0; code: MIT.
""")
open("README.md", "w", encoding="utf-8").write("\n".join(out))
with open("jobs.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["company", "title", "field", "level", "locations", "post_says_visa", "visa_quote", "posted", "registered_sponsor_name", "sponsor_town", "sponsor_routes", "ats", "url", "board_url"])
    for o in allrows: w.writerow([o["company"], o["title"], o["field"], o["level"], "; ".join(o["locs"]), o["visa"] or "", o["visa_quote"], o["posted"], o["sponsor"], o["sponsor_town"], "; ".join(o["routes"]), o["ats"], o["url"], o["board"]])
cnt = collections.Counter(o["board"] for o in allrows)
first = {}
for o in allrows: first.setdefault(o["board"], o)
with open("employers.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["company", "registered_sponsor_name", "sponsor_town", "sponsor_routes", "rating", "open_uk_jobs", "board_url"])
    for b, o in sorted(first.items(), key=lambda x: -cnt[x[0]]): w.writerow([o["company"], o["sponsor"], o["sponsor_town"], "; ".join(o["routes"]), o["rating"], cnt[b], b])
print({s: len(v) for s, v in by.items()}, "fresh", fresh, "yes", len(yes), "excluded no", no)
