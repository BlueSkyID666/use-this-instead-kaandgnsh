#!/usr/bin/env python3
"""use-this-instead üreteci.

Kaynak: data/software_alternatives.json (elle düzenlenir).
Üretilen: README.md, docs/index.html (gömülü veri), data/meta.json (GitHub önbelleği).

Kullanım:
  python3 scripts/build.py            # önbellekle README + site verisi üret
  python3 scripts/build.py --verify   # GitHub API'den yıldız/lisans/arşiv bilgisini tazele
  python3 scripts/build.py --check    # yalnız şema denetimi (CI)

--verify için GITHUB_TOKEN ortam değişkeni gerekir (Actions'ta otomatik).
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
README = ROOT / "README.md"
SITE_PAGE = ROOT / "docs" / "index.html"
SITE_URL = "https://kaandgnsh.github.io/use-this-instead/"
REPO_URL = "https://github.com/kaandgnsh/use-this-instead"

TAGS = {"self-host", "web", "masaüstü", "mobil", "cli"}
REPO_RE = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")
STALE_DAYS = 730  # 2 yıldır kod gelmeyen repo "durgun" sayılır


def load():
    return json.loads(DATA.read_text(encoding="utf-8"))


def validate(data):
    """Şema hatalarını liste olarak döndürür; boş liste = geçerli."""
    errors, seen_ids, seen = [], set(), set()
    for cat in data["categories"]:
        if "İ" in cat["title"]:
            errors.append(f"{cat['id']}: başlıkta 'İ' bağlantıyı bozar")
        if cat["id"] in seen_ids:
            errors.append(f"yinelenen kategori id: {cat['id']}")
        seen_ids.add(cat["id"])
        for it in cat["items"]:
            where = f"{cat['id']}/{it.get('use', '?')}"
            for key in ("for", "use", "desc", "tags"):
                if not it.get(key):
                    errors.append(f"{where}: '{key}' eksik")
            repo, url = it.get("repo", ""), it.get("url", "")
            if not repo and not url:
                errors.append(f"{where}: 'repo' ya da 'url' gerekli")
            if repo and not REPO_RE.match(repo):
                errors.append(f"{where}: geçersiz repo '{repo}'")
            if url and not url.startswith("https://"):
                errors.append(f"{where}: url https olmalı")
            bad = set(it.get("tags", [])) - TAGS
            if bad:
                errors.append(f"{where}: bilinmeyen etiket {sorted(bad)}")
            key = (cat["id"], (repo or url).lower())
            if key in seen:
                errors.append(f"{where}: aynı kategoride yinelenen kaynak")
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
    """Tüm GitHub repolarını 50'lik gruplar hâlinde sorgular, meta.json yazar."""
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("GITHUB_TOKEN gerekli (ör. GITHUB_TOKEN=$(gh auth token))")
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
                "license": "Diğer" if lic == "NOASSERTION" else lic,
            }
    renamed = {k: v["name"] for k, v in meta.items() if v["name"].lower() != k.lower()}
    if renamed:
        # Taşınan repoları kaynağa da yaz; yönlendirme bir gün kırılabilir.
        for cat in data["categories"]:
            for it in cat["items"]:
                if it.get("repo") in renamed:
                    it["repo"] = renamed[it["repo"]]
        for old, new in renamed.items():
            meta[new] = meta.pop(old)
        DATA.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    META.write_text(json.dumps(meta, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    for k in missing:
        print(f"BULUNAMADI: {k}")
    for k, v in renamed.items():
        print(f"TAŞINDI: {k} -> {v}")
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
    """Kaynak veriyi site/README için tek düz listeye çevirir."""
    today = datetime.now(timezone.utc).date()
    rows = []
    for cat in data["categories"]:
        for it in cat["items"]:
            m = meta.get(it.get("repo", ""), {})
            pushed = m.get("pushed")
            stale = bool(pushed) and (today - datetime.fromisoformat(pushed).date()).days > STALE_DAYS
            rows.append({
                "cat": cat["id"],
                "for": it["for"],
                "use": it["use"],
                "repo": it.get("repo", ""),
                "url": f"https://github.com/{it['repo']}" if it.get("repo") else it["url"],
                "desc": it["desc"],
                "tags": it["tags"],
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
    # GitHub başlık bağlantısı: küçük harf, boşluk -> '-', noktalama atılır.
    # Başlıklarda "İ" kullanma: GitHub onu "i̇" (birleşik nokta) yapar.
    s = title.lower()
    s = re.sub(r"[^\w\- ]", "", s, flags=re.UNICODE)
    return s.replace(" ", "-")


def render_readme(data, rows):
    total = len(rows)
    by_cat = {}
    for r in rows:
        by_cat.setdefault(r["cat"], []).append(r)
    stars = sum(r["stars"] or 0 for r in rows)
    selfhost = sum("self-host" in r["tags"] for r in rows)
    updated = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    out = [
        '<div align="center">',
        "",
        "# use-this-instead",
        "",
        "**Ücretli yazılımların yerine kullanabileceğin açık kaynak alternatifler.**",
        "",
        f"{total} alternatif · {len(data['categories'])} kategori · {selfhost} self-host · toplam {fmt_stars(stars)} GitHub yıldızı",
        "",
        f"[**Aranabilir siteyi aç →**]({SITE_URL})",
        "",
        f'<a href="{SITE_URL}"><img src="docs/onizleme.png" alt="use-this-instead sitesi: arama, kategori ve etiket filtreleri" width="860"></a>',
        "",
        "</div>",
        "",
        "Her girdi GitHub API ile doğrulanır: repo gerçekten var mı, kaç yıldızı var, lisansı ne, arşivlendi mi, son kod ne zaman geldi. "
        "Liste haftada bir GitHub Actions ile kendiliğinden tazelenir; elle yazılmış yıldız sayısı yoktur.",
        "",
        "**İşaretler:** `SH` self-host · `W` web · `D` masaüstü · `Mob` mobil · `CLI` komut satırı · "
        "*arşiv* = geliştirme durdu · *durgun* = 2 yıldır kod gelmedi",
        "",
        "## Kategoriler",
        "",
    ]
    for cat in data["categories"]:
        out.append(f"- [{cat['title']}](#{anchor(cat['title'])}) — {len(by_cat.get(cat['id'], []))}")
    out.append("")

    short = {"self-host": "SH", "web": "W", "masaüstü": "D", "mobil": "Mob", "cli": "CLI"}
    for cat in data["categories"]:
        items = sorted(by_cat.get(cat["id"], []), key=lambda r: -(r["stars"] or 0))
        out += [f"## {cat['title']}", "", "| Yerine | Kullan | Ne işe yarar | Yıldız | Lisans | Tür |", "|---|---|---|--:|---|---|"]
        for r in items:
            note = " *arşiv*" if r["archived"] else (" *durgun*" if r["stale"] else "")
            kinds = " ".join(f"`{short[t]}`" for t in r["tags"])
            out.append(
                f"| {md_escape(r['for'])} | [**{md_escape(r['use'])}**]({r['url']}){note} | {md_escape(r['desc'])} "
                f"| {fmt_stars(r['stars'])} | {r['license'] or '—'} | {kinds} |"
            )
        out += ["", '<div align="right"><a href="#kategoriler">başa dön</a></div>', ""]

    out += [
        "## Katkı",
        "",
        "1. `data/software_alternatives.json` içine girdiyi ekle (`for`, `use`, `repo` ya da `url`, `desc`, `tags`).",
        "2. `python3 scripts/build.py --check` ile denetle, `python3 scripts/build.py` ile README'yi üret.",
        "3. Pull request aç. Kural: yalnız açık kaynak lisanslı ve gerçekten kullanılabilir projeler; ücretli yazılımın kendi SDK/CLI'si alternatif sayılmaz.",
        "",
        "Ayrıntı: [CONTRIBUTING.md](CONTRIBUTING.md)",
        "",
        "## Lisans",
        "",
        "Liste ve betikler [MIT](LICENSE) lisanslıdır. Adı geçen projeler kendi lisanslarına tabidir.",
        "",
        f"<sub>Son üretim: {updated} · [{REPO_URL}]({REPO_URL})</sub>",
        "",
    ]
    return "\n".join(out)


def build(data):
    meta = json.loads(META.read_text(encoding="utf-8")) if META.exists() else {}
    rows = enrich(data, meta)
    README.write_text(render_readme(data, rows), encoding="utf-8")
    site = {
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "categories": [{"id": c["id"], "title": c["title"]} for c in data["categories"]],
        "items": rows,
    }
    # Veri sayfaya gömülür: ek istek yok, dosyadan açınca da çalışır.
    blob = json.dumps(site, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    page = SITE_PAGE.read_text(encoding="utf-8")
    page, n = re.subn(r'(<script id="veri" type="application/json">).*?(</script>)',
                      lambda m: m.group(1) + blob + m.group(2), page, count=1, flags=re.S)
    if n != 1:
        sys.exit("docs/index.html içinde veri yer tutucusu yok")
    SITE_PAGE.write_text(page, encoding="utf-8")
    print(f"{len(rows)} girdi, {len(data['categories'])} kategori yazıldı")


def self_test():
    bad = {"categories": [{"id": "a", "title": "A", "items": [
        {"for": "X", "use": "Y", "repo": "kötü repo", "desc": "d", "tags": ["uydurma"]},
        {"for": "X", "use": "Z", "desc": "d", "tags": ["web"]},
    ]}]}
    errs = validate(bad)
    assert any("geçersiz repo" in e for e in errs), errs
    assert any("bilinmeyen etiket" in e for e in errs), errs
    assert any("'repo' ya da 'url'" in e for e in errs), errs
    assert anchor("Git barındırma ve CI/CD") == "git-barındırma-ve-cicd"
    assert fmt_stars(15_032_500) == "15M"
    assert fmt_stars(1500) == "1.5k" and fmt_stars(2000) == "2k" and fmt_stars(None) == "—"
    assert anchor("Yapay zekâ ve makine öğrenimi") == "yapay-zekâ-ve-makine-öğrenimi"


if __name__ == "__main__":
    self_test()
    data = load()
    errors = validate(data)
    if errors:
        print("\n".join(errors))
        sys.exit(1)
    if "--check" in sys.argv:
        print("şema geçerli")
        sys.exit(0)
    if "--verify" in sys.argv:
        missing, _ = verify(data)
        if missing and "--strict" in sys.argv:
            sys.exit(1)
    build(data)
