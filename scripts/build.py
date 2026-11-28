#!/usr/bin/env python3
"""use-this-instead generator.

Source: data/software_alternatives.json (edited by hand).
Output: README.md (English), README.tr.md (Turkish), docs/index.html (embedded data),
        data/meta.json (GitHub cache).

Usage:
  python3 scripts/build.py            # generate READMEs and site from the cache
  python3 scripts/build.py --verify   # refresh stars/license/archive status from the GitHub API
  python3 scripts/build.py --check    # schema check only (CI)

--verify needs the GITHUB_TOKEN environment variable (set automatically in Actions).
"""
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "software_alternatives.json"
META = ROOT / "data" / "meta.json"
SITE_PAGE = ROOT / "docs" / "index.html"
SITE_URL = "https://kaandgnsh.github.io/use-this-instead/"
REPO_URL = "https://github.com/kaandgnsh/use-this-instead"

TAGS = {"self-host", "web", "desktop", "mobile", "cli"}
REPO_RE = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")
STALE_DAYS = 730  # no code pushed for 2 years -> flagged as stale

TEXT = {
    "en": {
        "file": "README.md", "other": ("Türkçe", "README.tr.md"),
        "tagline": "Free and open-source alternatives to paid software.",
        "stats": "{total} alternatives · {cats} categories · {sh} self-hostable · {re} reverse-engineered · {stars} GitHub stars in total",
        "site": "Open the searchable site →",
        "alt": "use-this-instead site: search, category and tag filters",
        "intro": "Every entry is checked against the GitHub API: does the repo exist, how many stars, which license, is it archived, "
                 "when was code last pushed. A GitHub Action refreshes the list every week; no star count is typed by hand.",
        "re_note": "**RE** marks projects built by reverse engineering a paid product's protocol, file format, driver or engine: "
                   "interoperability and clean-room reimplementations. Some need your own copy of the original files (game data, "
                   "a Premium account). Cracks and DRM removal tools are not listed.",
        "legend": "**Legend:** `SH` self-host · `W` web · `D` desktop · `Mob` mobile · `CLI` command line · `RE` reverse-engineered · "
                  "*archived* = development stopped · *stale* = no code for 2 years",
        "toc": "Categories", "back": "back to top",
        "head": "| Instead of | Use | What it does | Stars | License | Type |",
        "archived": "archived", "stale": "stale", "other_lic": "Other",
        "contrib_h": "Contributing",
        "contrib": [
            "1. Add the entry to `data/software_alternatives.json` (`for`, `use`, `repo` or `url`, `desc`, `desc_tr`, `tags`, optional `re`).",
            "2. Run `python3 scripts/build.py --check`, then `python3 scripts/build.py` to regenerate the READMEs and site.",
            "3. Open a pull request. Only openly licensed, usable projects; a paid product's own SDK or CLI is not an alternative.",
            "", "Details: [CONTRIBUTING.md](CONTRIBUTING.md)",
        ],
        "lic_h": "License",
        "lic": "The list and scripts are [MIT](LICENSE) licensed. Listed projects are under their own licenses.",
        "gen": "Generated",
    },
    "tr": {
        "file": "README.tr.md", "other": ("English", "README.md"),
        "tagline": "Ücretli yazılımların yerine kullanabileceğin ücretsiz, açık kaynak alternatifler.",
        "stats": "{total} alternatif · {cats} kategori · {sh} self-host · {re} tersine mühendislik · toplam {stars} GitHub yıldızı",
        "site": "Aranabilir siteyi aç →",
        "alt": "use-this-instead sitesi: arama, kategori ve etiket filtreleri",
        "intro": "Her girdi GitHub API ile doğrulanır: repo gerçekten var mı, kaç yıldızı var, lisansı ne, arşivlendi mi, son kod ne zaman geldi. "
                 "Liste haftada bir GitHub Actions ile kendiliğinden tazelenir; elle yazılmış yıldız sayısı yoktur.",
        "re_note": "**RE**, ücretli bir ürünün protokolü, dosya biçimi, sürücüsü ya da motoru tersine mühendislikle çözülerek yazılmış projeleri "
                   "gösterir: birlikte çalışabilirlik ve temiz oda yeniden yazımları. Bazıları özgün dosyalarının (oyun verisi, Premium hesap) "
                   "senin elinde olmasını ister. Crack ve DRM kaldırma araçları listelenmez.",
        "legend": "**İşaretler:** `SH` self-host · `W` web · `D` masaüstü · `Mob` mobil · `CLI` komut satırı · `RE` tersine mühendislik · "
                  "*arşiv* = geliştirme durdu · *durgun* = 2 yıldır kod gelmedi",
        "toc": "Kategoriler", "back": "başa dön",
        "head": "| Yerine | Kullan | Ne işe yarar | Yıldız | Lisans | Tür |",
        "archived": "arşiv", "stale": "durgun", "other_lic": "Diğer",
        "contrib_h": "Katkı",
        "contrib": [
            "1. Girdiyi `data/software_alternatives.json` içine ekle (`for`, `use`, `repo` ya da `url`, `desc`, `desc_tr`, `tags`, isteğe bağlı `re`).",
            "2. `python3 scripts/build.py --check` ile denetle, `python3 scripts/build.py` ile README'leri ve siteyi üret.",
            "3. Pull request aç. Yalnız açık lisanslı ve kullanılabilir projeler; ücretli ürünün kendi SDK/CLI'si alternatif sayılmaz.",
            "", "Ayrıntı: [CONTRIBUTING.tr.md](CONTRIBUTING.tr.md)",
        ],
        "lic_h": "Lisans",
        "lic": "Liste ve betikler [MIT](LICENSE) lisanslıdır. Adı geçen projeler kendi lisanslarına tabidir.",
        "gen": "Son üretim",
    },
}


def load():
    return json.loads(DATA.read_text(encoding="utf-8"))


def validate(data):
    """Return schema errors as a list; empty list means valid."""
    errors, seen_ids, seen = [], set(), set()
    for cat in data["categories"]:
        for k in ("title", "title_tr"):
            if not cat.get(k):
                errors.append(f"{cat['id']}: missing '{k}'")
            elif "İ" in cat[k]:
                errors.append(f"{cat['id']}: 'İ' in {k} breaks GitHub anchors")
        if cat["id"] in seen_ids:
            errors.append(f"duplicate category id: {cat['id']}")
        seen_ids.add(cat["id"])
        for it in cat["items"]:
            where = f"{cat['id']}/{it.get('use', '?')}"
            for key in ("for", "use", "desc", "desc_tr", "tags"):
                if not it.get(key):
                    errors.append(f"{where}: missing '{key}'")
            repo, url = it.get("repo", ""), it.get("url", "")
            if not repo and not url:
                errors.append(f"{where}: needs 'repo' or 'url'")
            if repo and not REPO_RE.match(repo):
                errors.append(f"{where}: invalid repo '{repo}'")
            if url and not url.startswith("https://"):
                errors.append(f"{where}: url must be https")
            bad = set(it.get("tags", [])) - TAGS
            if bad:
                errors.append(f"{where}: unknown tags {sorted(bad)}")
            if "re" in it and it["re"] is not True:
                errors.append(f"{where}: 're' must be true or omitted")
            key = (cat["id"], (repo or url).lower())
            if key in seen:
                errors.append(f"{where}: duplicate source in category")
            seen.add(key)
    return errors


def github_graphql(query, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "use-this-instead-build"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def verify(data):
    """Query all GitHub repos in batches of 50 and write meta.json."""
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("GITHUB_TOKEN is required (e.g. GITHUB_TOKEN=$(gh auth token))")
    repos = sorted({it["repo"] for c in data["categories"] for it in c["items"] if it.get("repo")})
    meta, missing = {}, []
    fields = "nameWithOwner stargazerCount isArchived pushedAt licenseInfo { spdxId }"
    for i in range(0, len(repos), 50):
        chunk = repos[i:i + 50]
        parts = []
        for n, full in enumerate(chunk):
            owner, name = full.split("/")
            parts.append(f'r{n}: repository(owner: {json.dumps(owner)}, name: {json.dumps(name)}) {{ {fields} }}')
        res = github_graphql("query {" + " ".join(parts) + "}", token)
        for n, full in enumerate(chunk):
            node = (res.get("data") or {}).get(f"r{n}")
            if not node:
                missing.append(full)
                continue
            lic = (node.get("licenseInfo") or {}).get("spdxId")
            meta[full] = {
                "name": node["nameWithOwner"],
                "stars": node["stargazerCount"],
                "archived": node["isArchived"],
                "pushed": node["pushedAt"][:10] if node.get("pushedAt") else None,
                "license": "OTHER" if lic == "NOASSERTION" else lic,
            }
    renamed = {k: v["name"] for k, v in meta.items() if v["name"].lower() != k.lower()}
    if renamed:
        # Write moved repos back to the source; redirects can break one day.
        for cat in data["categories"]:
            for it in cat["items"]:
                if it.get("repo") in renamed:
                    it["repo"] = renamed[it["repo"]]
        for old, new in renamed.items():
            meta[new] = meta.pop(old)
        DATA.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    META.write_text(json.dumps(meta, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    for k in missing:
        print(f"NOT FOUND: {k}")
    for k, v in renamed.items():
        print(f"MOVED: {k} -> {v}")
    for k, v in meta.items():
        if v["archived"]:
            print(f"ARCHIVED: {k}")
    return missing, renamed


def fmt_stars(n):
    if n is None:
        return "—"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M".replace(".0M", "M")
    if n >= 1000:
        return f"{n / 1000:.1f}k".replace(".0k", "k")
    return str(n)


def enrich(data, meta):
    """Flatten the source data into one list for the READMEs and site."""
    today = datetime.now(timezone.utc).date()
    rows = []
    for cat in data["categories"]:
        for it in cat["items"]:
            m = meta.get(it.get("repo", ""), {})
            pushed = m.get("pushed")
            stale = bool(pushed) and (today - datetime.fromisoformat(pushed).date()).days > STALE_DAYS
            rows.append({
                "cat": cat["id"],
                "for": it["for"], "for_tr": it.get("for_tr", it["for"]),
                "use": it["use"], "use_tr": it.get("use_tr", it["use"]),
                "desc": it["desc"], "desc_tr": it["desc_tr"],
                "repo": it.get("repo", ""),
                "url": f"https://github.com/{it['repo']}" if it.get("repo") else it["url"],
                "tags": it["tags"],
                "re": it.get("re", False),
                "stars": m.get("stars"),
                "license": m.get("license"),
                "archived": m.get("archived", False),
                "stale": stale,
                "pushed": pushed,
            })
    return rows


def md_escape(s):
    return s.replace("|", "\\|")


def anchor(title):
    # GitHub heading anchor: lowercase, spaces -> '-', punctuation dropped.
    s = re.sub(r"[^\w\- ]", "", title.lower(), flags=re.UNICODE)
    return s.replace(" ", "-")


def render_readme(data, rows, lang):
    t = TEXT[lang]
    sfx = "" if lang == "en" else "_tr"
    title = lambda c: c["title" + sfx]
    by_cat = {}
    for r in rows:
        by_cat.setdefault(r["cat"], []).append(r)
    counts = {
        "total": len(rows), "cats": len(data["categories"]),
        "sh": sum("self-host" in r["tags"] for r in rows), "re": sum(r["re"] for r in rows),
        "stars": fmt_stars(sum(r["stars"] or 0 for r in rows)),
    }
    updated = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    other_name, other_file = t["other"]
    out = [
        f'<p align="right"><b>{"English" if lang == "en" else "Türkçe"}</b> · <a href="{other_file}">{other_name}</a></p>',
        "",
        '<div align="center">', "", "# use-this-instead", "",
        f"**{t['tagline']}**", "",
        t["stats"].format(**counts), "",
        f"[**{t['site']}**]({SITE_URL}{'' if lang == 'en' else '?lang=tr'})", "",
        f'<a href="{SITE_URL}"><img src="docs/onizleme.png" alt="{t["alt"]}" width="860"></a>', "",
        "</div>", "",
        t["intro"], "", t["re_note"], "", t["legend"], "",
        f"## {t['toc']}", "",
    ]
    for cat in data["categories"]:
        out.append(f"- [{title(cat)}](#{anchor(title(cat))}) — {len(by_cat.get(cat['id'], []))}")
    out.append("")

    short = {"self-host": "SH", "web": "W", "desktop": "D", "mobile": "Mob", "cli": "CLI"}
    for cat in data["categories"]:
        items = sorted(by_cat.get(cat["id"], []), key=lambda r: -(r["stars"] or 0))
        out += [f"## {title(cat)}", "", t["head"], "|---|---|---|--:|---|---|"]
        for r in items:
            note = f" *{t['archived']}*" if r["archived"] else (f" *{t['stale']}*" if r["stale"] else "")
            kinds = " ".join(f"`{short[x]}`" for x in r["tags"]) + (" `RE`" if r["re"] else "")
            lic = t["other_lic"] if r["license"] == "OTHER" else (r["license"] or "—")
            out.append(
                f"| {md_escape(r['for' + sfx])} | [**{md_escape(r['use' + sfx])}**]({r['url']}){note} "
                f"| {md_escape(r['desc' + sfx])} | {fmt_stars(r['stars'])} | {lic} | {kinds} |"
            )
        out += ["", f'<div align="right"><a href="#{anchor(t["toc"])}">{t["back"]}</a></div>', ""]

    out += [f"## {t['contrib_h']}", "", *t["contrib"], "", f"## {t['lic_h']}", "", t["lic"], "",
            f"<sub>{t['gen']}: {updated} · [{REPO_URL}]({REPO_URL})</sub>", ""]
    return "\n".join(out)


def build(data):
    meta = json.loads(META.read_text(encoding="utf-8")) if META.exists() else {}
    rows = enrich(data, meta)
    for lang in TEXT:
        (ROOT / TEXT[lang]["file"]).write_text(render_readme(data, rows, lang), encoding="utf-8")
    site = {
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "categories": [{"id": c["id"], "title": c["title"], "title_tr": c["title_tr"]} for c in data["categories"]],
        "items": rows,
    }
    # Data is embedded in the page: no extra request, works from file:// too.
    blob = json.dumps(site, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    page = SITE_PAGE.read_text(encoding="utf-8")
    page, n = re.subn(r'(<script id="veri" type="application/json">).*?(</script>)',
                      lambda m: m.group(1) + blob + m.group(2), page, count=1, flags=re.S)
    if n != 1:
        sys.exit("data placeholder not found in docs/index.html")
    SITE_PAGE.write_text(page, encoding="utf-8")
    print(f"wrote {len(rows)} entries, {len(data['categories'])} categories")


def self_test():
    bad = {"categories": [{"id": "a", "title": "A", "title_tr": "A", "items": [
        {"for": "X", "use": "Y", "repo": "bad repo", "desc": "d", "desc_tr": "d", "tags": ["made-up"]},
        {"for": "X", "use": "Z", "desc": "d", "desc_tr": "d", "tags": ["web"], "re": "yes"},
    ]}]}
    errs = validate(bad)
    assert any("invalid repo" in e for e in errs), errs
    assert any("unknown tags" in e for e in errs), errs
    assert any("needs 'repo' or 'url'" in e for e in errs), errs
    assert any("'re' must be" in e for e in errs), errs
    assert anchor("Git hosting & CI/CD") == "git-hosting--cicd"
    assert anchor("Yapay zekâ ve makine öğrenimi") == "yapay-zekâ-ve-makine-öğrenimi"
    assert fmt_stars(15_032_500) == "15M"
    assert fmt_stars(1500) == "1.5k" and fmt_stars(2000) == "2k" and fmt_stars(None) == "—"


if __name__ == "__main__":
    self_test()
    data = load()
    errors = validate(data)
    if errors:
        print("\n".join(errors))
        sys.exit(1)
    if "--check" in sys.argv:
        print("schema valid")
        sys.exit(0)
    if "--verify" in sys.argv:
        missing, _ = verify(data)
        if missing and "--strict" in sys.argv:
            sys.exit(1)
    build(data)
