#!/usr/bin/env python3
"""Import the broad catalog from open data sources into data/catalog.json.

Sources (attribution in NOTICE.md):
  - awesome-selfhosted-data  (CC BY-SA 3.0)   self-hosted software
  - F-Droid index-v2         (app metadata)    Android apps
  - Flathub AppStream        (per-app metadata) Linux desktop apps
  - Homebrew formulae API    (BSD-2-Clause)    command-line tools

Usage:
  python3 scripts/import_sources.py               # download sources, write data/catalog.json
  python3 scripts/import_sources.py --from DIR    # use files already in DIR
                                                  # (selfhosted.tar.gz, fdroid.json, flathub.xml.gz, brew.json)

Only free/open-source projects with a reachable source repository are kept. Entries already in the curated
list (data/software_alternatives.json) are skipped. Archive status and stars are added later by build.py --verify.
"""
import gzip
import io
import json
import re
import sys
import tarfile
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CURATED = ROOT / "data" / "software_alternatives.json"
OUT = ROOT / "data" / "catalog.json"

SOURCES = {
    "selfhosted.tar.gz": "https://codeload.github.com/awesome-selfhosted/awesome-selfhosted-data/tar.gz/refs/heads/master",
    "fdroid.json": "https://f-droid.org/repo/index-v2.json",
    "flathub.xml.gz": "https://dl.flathub.org/repo/appstream/x86_64/appstream.xml.gz",
    "brew.json": "https://formulae.brew.sh/api/formula.json",
}

# Code forges whose URLs we accept as a source repository when the project is not on GitHub.
FORGES = ("gitlab.com/", "codeberg.org/", "git.sr.ht/", "sr.ht/", "invent.kde.org/", "gitlab.gnome.org/",
          "salsa.debian.org/", "framagit.org/", "bitbucket.org/", "sourceforge.net/projects/", "gitlab.freedesktop.org/",
          "git.disroot.org/", "gitea.com/", "notabug.org/", "git.savannah.gnu.org/", "gitlab.e.foundation/")
GITHUB_RE = re.compile(r"^https?://(?:www\.)?github\.com/([A-Za-z0-9._-]+)/([A-Za-z0-9._-]+?)(?:\.git)?(?:[/#?].*)?$")
ALT_RE = re.compile(r"\s*\((?:an? )?(?:open[- ]source |self[- ]hosted |free |FOSS )?alternatives? to ([^)]+)\)", re.I)
SKIP_OWNERS = {"sponsors", "orgs", "topics", "apps", "features", "marketplace", "settings"}

# Ordered (substring, category) rules over lowercased source categories/tags; first match wins.
# Specific app types first; broad container categories (Network, System, Utility…) last.
RULES = [
    ('game helper', 'oyun'),
    ('administrative-utilities', 'oyun'),
    ('emulator', 'oyun'),
    ('game', 'games'),
    ('puzzle', 'games'),
    ('dice', 'games'),
    ('visual novel', 'games'),
    ('simulation', 'games'),
    ('password', 'parola'),
    ('2fa', 'parola'),
    ('identity', 'parola'),
    ('authentication', 'parola'),
    ('vpn', 'ag'),
    ('proxy', 'ag'),
    ('firewall', 'ag'),
    ('dns', 'ag'),
    ('web-servers', 'backend'),
    ('security', 'guvenlik'),
    ('encryption', 'guvenlik'),
    ('vault', 'guvenlik'),
    ('video_surveillance', 'ev'),
    ('backup', 'yedek'),
    ('archiving-and', 'yedek'),
    ('video-conferencing', 'konferans'),
    ('voice & video', 'konferans'),
    ('communication---sip', 'konferans'),
    ('social', 'sosyal'),
    ('forum', 'sosyal'),
    ('email', 'eposta'),
    ('mail', 'eposta'),
    ('alarm', 'utility'),
    ('clock', 'utility'),
    ('timer', 'utility'),
    ('stopwatch', 'utility'),
    ('calendar', 'eposta'),
    ('contact', 'eposta'),
    ('chat', 'iletisim'),
    ('messag', 'iletisim'),
    ('irc', 'iletisim'),
    ('xmpp', 'iletisim'),
    ('communication', 'iletisim'),
    ('phone & sms', 'phone'),
    ('push', 'izleme'),
    ('feed', 'notlar'),
    ('news', 'notlar'),
    ('bookmark', 'notlar'),
    ('note', 'notlar'),
    ('knowledge', 'notlar'),
    ('pastebin', 'notlar'),
    ('wiki', 'cms'),
    ('file transfer', 'bulut'),
    ('file-transfer', 'bulut'),
    ('filetransfer', 'bulut'),
    ('cloud storage', 'bulut'),
    ('p2p', 'bulut'),
    ('media-streaming', 'medya'),
    ('photo-galler', 'medya'),
    ('gallery', 'medya'),
    ('podcast', 'medya'),
    ('audiobook', 'reading'),
    ('ebook', 'reading'),
    ('e-book', 'reading'),
    ('reading', 'reading'),
    ('player', 'medya'),
    ('radio', 'medya'),
    ('tv', 'medya'),
    ('cast', 'medya'),
    ('lyrics', 'medya'),
    ('camera', 'medya'),
    ('download', 'internet'),
    ('audiovideoediting', 'video'),
    ('3dgraphics', '3d'),
    ('music', 'ses'),
    ('midi', 'ses'),
    ('recorder', 'ses'),
    ('ambient', 'ses'),
    ('draw', 'grafik'),
    ('photography', 'grafik'),
    ('wallpaper', 'phone'),
    ('icon pack', 'phone'),
    ('theming', 'phone'),
    ('viewer', 'grafik'),
    ('generative-ai', 'ai'),
    ('ai chat', 'ai'),
    ('speech', 'ai'),
    ('text to speech', 'ai'),
    ('ocr', 'ofis'),
    ('translation', 'yerel'),
    ('localization', 'yerel'),
    ('wordprocessor', 'ofis'),
    ('spreadsheet', 'ofis'),
    ('presentation', 'ofis'),
    ('document', 'ofis'),
    ('writing', 'ofis'),
    ('task', 'proje'),
    ('project', 'proje'),
    ('time-tracking', 'proje'),
    ('time tracker', 'proje'),
    ('habit', 'proje'),
    ('schedule', 'proje'),
    ('booking', 'proje'),
    ('ticketing', 'iletisim'),
    ('e-commerce', 'cms'),
    ('finance', 'is'),
    ('money', 'is'),
    ('wallet', 'is'),
    ('market', 'is'),
    ('inventory', 'is'),
    ('customer-relationship', 'is'),
    ('human-resources', 'is'),
    ('resource-planning', 'is'),
    ('recipe', 'is'),
    ('shopping', 'is'),
    ('manufacturing', 'is'),
    ('agriculture', 'is'),
    ('analytics', 'izleme'),
    ('status', 'izleme'),
    ('dashboard', 'ev'),
    ('internet-of-things', 'ev'),
    ('remote controller', 'ev'),
    ('self-hosting-solutions', 'ev'),
    ('automation', 'nocode'),
    ('low-code', 'nocode'),
    ('polls', 'nocode'),
    ('content-management', 'cms'),
    ('blogging', 'cms'),
    ('static-site', 'cms'),
    ('url-shorteners', 'backend'),
    ('search-engines', 'internet'),
    ('database', 'backend'),
    ('faas', 'backend'),
    ('feature-toggle', 'backend'),
    ('api-management', 'backend'),
    ('continuous-integration', 'git-ci'),
    ('code & forge', 'git-ci'),
    ('texteditor', 'editor'),
    ('text editor', 'editor'),
    ('ide', 'editor'),
    ('testing', 'editor'),
    ('conference-management', 'nocode'),
    ('maps', 'maps'),
    ('navigation', 'maps'),
    ('location', 'maps'),
    ('public transport', 'maps'),
    ('travel', 'maps'),
    ('weather', 'maps'),
    ('health', 'health'),
    ('fitness', 'health'),
    ('workout', 'health'),
    ('diet', 'health'),
    ('medic', 'health'),
    ('meditation', 'health'),
    ('mental', 'health'),
    ('sports', 'health'),
    ('wellbeing', 'health'),
    ('science', 'bilim'),
    ('education', 'bilim'),
    ('math', 'bilim'),
    ('engineering', 'bilim'),
    ('electronics', 'bilim'),
    ('learning', 'bilim'),
    ('datavisualization', 'bilim'),
    ('genealogy', 'bilim'),
    ('library', 'reading'),
    ('religion', 'utility'),
    ('webbrowser', 'internet'),
    ('browser', 'internet'),
    ('keyboard', 'phone'),
    ('launcher', 'phone'),
    ('app store', 'phone'),
    ('app manager', 'phone'),
    ('notification', 'phone'),
    ('battery', 'phone'),
    ('flashlight', 'phone'),
    ('volume', 'phone'),
    ('filetools', 'sistem'),
    ('file manager', 'sistem'),
    ('calculator', 'utility'),
    ('unit', 'utility'),
    ('network', 'ag'),
    ('remote access', 'ag'),
    ('remoteaccess', 'ag'),
    ('connectivity', 'ag'),
    ('media', 'medya'),
    ('audio', 'ses'),
    ('video', 'video'),
    ('graphics', 'grafik'),
    ('office', 'ofis'),
    ('monitor', 'izleme'),
    ('development', 'editor'),
    ('internet', 'internet'),
    ('system', 'sistem'),
    ('settings', 'sistem'),
    ('utility', 'utility'),
]

# Broad container categories: their mapping is only a fallback when the name/description says nothing clearer.
GENERIC = {"network", "remote access", "remoteaccess", "connectivity", "media", "audio", "video", "graphics", "office",
           "monitor", "development", "internet", "system", "settings", "utility", "player", "viewer", "miscellaneous",
           "timer", "clock", "alarm", "stopwatch", "calculator"}

# Ordered (regex, category) rules over "name + description"; first match wins. Used when the source category is
# missing or generic. Order resolves ambiguity: e.g. "game server" -> gaming tools before "game" -> games,
# "docker image" -> DevOps before "image" -> graphics.
TEXT_RULES = [(re.compile(p, re.I), c) for p, c in [
    (r"\b(terminal emulators?|termux)\b", "cli"),
    (r"\b(emulators?|game servers?|game launchers?|minecraft launcher|mod managers?|steam|proton-ge|wine prefix\w*)\b", "oyun"),
    (r"\b(games?|puzzles?|roguelike|arcade|chess|sudoku|solitaire|platformer|rpg|tetris|minesweeper|crossword|doom)\b", "games"),
    (r"\b(llms?|large language models?|ai agents?|coding agents?|mcp|chatgpt|openai|ollama|gpt|machine learning|"
     r"neural|stable diffusion|whisper|speech[- ]to[- ]text|text[- ]to[- ]speech|ai[- ]powered|\bai\b)", "ai"),
    (r"\b(passwords?|2fa|totp|one[- ]time passwords?|authenticator|keepass|bitwarden|passkeys?)\b", "parola"),
    (r"\b(backups?|snapshots?|disaster recovery|data recovery|undelete)\b", "yedek"),
    (r"\b(screenshots?|screen ?recorder|screen recording|screencast\w*|screen capture|livestream\w*|obs studio)\b", "kayit"),
    (r"\b(3d|cad|meshes|blender|stl|slicer|voxel)\b", "3d"),
    (r"\b(diagrams?|whiteboard|wireframes?|mockups?|ui design|icons?|fonts?|typefaces?|colou?r picker|palettes?)\b", "tasarim"),
    (r"\b(e-?books?|epub|comics?|manga|audiobooks?|book reader|reading list|kindle|kobo|bible|quran)\b", "reading"),
    (r"\b(mastodon|fediverse|activitypub|lemmy|reddit|twitter|bluesky|social network\w*|forums?)\b", "sosyal"),
    (r"\b(video ?calls?|video conferenc\w*|webrtc|voip|sip (client|server|phone|protocol))\b", "konferans"),
    (r"\b(e-?mails?|imap|smtp|mailbox|calendars?|caldav|carddav|contacts)\b", "eposta"),
    (r"\b(chat|messag\w*|messenger|irc|xmpp|matrix|telegram|slack|discord|whatsapp)\b", "iletisim"),
    (r"\b(git|github|gitlab|commits?|ci/cd|continuous integration|pull requests?|code review)\b", "git-ci"),
    (r"\b(kubernetes|k8s|kubectl|helm|docker|containers?|terraform|ansible|aws|azure|gcp|google cloud|"
     r"serverless|infrastructure as code|deployments?|devops|cloudformation|nomad|podman|clusters?)\b", "devops"),
    (r"\b(databases?|sql|postgres\w*|mysql|mariadb|sqlite|redis|mongodb|orm|graphql|elasticsearch|kafka|"
     r"message queue|key-value)\b", "backend"),
    (r"\b(monitor\w*|metrics|observability|log (management|aggregation|analysis|shipper|viewer|files?)|logging|tracing|"
     r"prometheus|grafana|uptime|alerting)\b", "izleme"),
    (r"\b(compilers?|interpreters?|programming languages?|language server|lsp|runtimes?|package managers?|"
     r"dependency manager|build (system|tool)s?|linters?|formatters?|static analysis|type ?checker|debuggers?|"
     r"transpil\w*|webassembly|wasm|repl|version manager|test runner|testing framework|unit tests?|bytecode|"
     r"build automation|test automation)\b", "lang"),
    (r"\b(security|vulnerabilit\w*|malware|antivirus|encrypt\w*|decrypt\w*|pentest\w*|penetration|exploits?|"
     r"forensics?|fuzz(ing|er)|secrets?|tracker blocker|ad ?block\w*|firewall)\b", "guvenlik"),
    (r"\b(videos?|ffmpeg|subtitles?|transcod\w*|youtube|movies?|iptv)\b", "video"),
    (r"\b(audio|music|sound|mp3|flac|synth\w*|midi|podcasts?|radio|songs?|playlists?|equali[sz]er)\b", "ses"),
    (r"\b(images?|photos?|photograph\w*|pictures?|svg|png|jpe?g|gif|raster|drawing|paint\w*|pixel|camera|wallpapers?)\b", "grafik"),
    (r"\b(pdf|spreadsheets?|csv|documents?|office|word processor|presentations?|slides|latex|markdown|ocr|typesetting)\b", "ofis"),
    (r"\b(sync\w*|file sharing|share files|file transfer|s3|webdav|cloud storage|nextcloud|dropbox|torrents?|"
     r"bittorrent|p2p)\b", "bulut"),
    (r"\b(notes|note-taking|notebooks?|knowledge base|bookmarks?|rss|atom feeds?|feed readers?|journal|diary|"
     r"flashcards?|wiki|outliner)\b", "notlar"),
    (r"\b(tasks|task (manager|list|tracker)s?|to-?do\w*|kanban|project management|time track\w*|habits?|pomodoro|"
     r"productivity)\b", "proje"),
    (r"\b(financ\w*|budget\w*|expenses?|invoices?|accounting|banking|cryptocurrenc\w*|bitcoin|blockchain|"
     r"ethereum|wallets?|stocks?|inventory|crm|erp|recipes?|shopping)\b", "is"),
    (r"\b(fitness|workouts?|gym|exercises?|health|diet|calories|meditat\w*|sleep tracker|medication|period tracker)\b", "health"),
    (r"\b(maps?|gps|navigation|weather|public transport|transit|travel|geocod\w*|openstreetmap|osm)\b", "maps"),
    (r"\b(translat\w*|locali[sz]ation|i18n|dictionar\w*|language learning)\b", "yerel"),
    (r"\b(home assistant|smart home|home automation|iot|mqtt|zigbee|network video recorder|sensors?)\b", "ev"),
    (r"\b(shells?|terminals?|tmux|bash|zsh|fish|prompts?|tui|command-line interface|cli)\b", "cli"),
    (r"\b(automation|workflows?|no-code|low-code|form builder|surveys?|polls?)\b", "nocode"),
    (r"\b(static site|blog\w*|cms|website builder|e-?commerce|online store)\b", "cms"),
    (r"\b(browsers?|download manager|downloader|web scrap\w*|scrapers?|crawlers?|search engine)\b", "internet"),
    (r"\b(math\w*|scien\w*|physics|chemistry|astronom\w*|statistic\w*|calculator|educat\w*|learn\w*|quiz\w*|"
     r"genealog\w*|electronics?|circuits?|ham radio|sdr|bioinformatic\w*|geometry|chess engine)\b", "bilim"),
    (r"\b(editors?|ide|vim|neovim|emacs|vscode|code search|diff|snippets?|api client|http client|regex|json|yaml|"
     r"toml|xml|code generator|source code)\b", "editor"),
    (r"\b(android|keyboard|launcher|widgets?|sms|dialer|icon pack|lock ?screen|notifications?)\b", "phone"),
    (r"\b(clock|timer|alarm|stopwatch|unit convert\w*|qr ?codes?|barcodes?|flashlight|counter)\b", "utility"),
    (r"\b(network\w*|dns|ssh|https?|tcp|udp|proxy|vpn|wireguard|ip address\w*|ping|ports?|wi-?fi|bluetooth|"
     r"remote desktop|vnc|rdp|curl|netflow|packets?)\b", "ag"),
    (r"\b(disks?|filesystems?|file systems?|partitions?|process(es)?|cpu|memory|ram|kernel|boot\w*|usb|systemd|"
     r"dotfiles|clipboard|window manager|desktop environment|file manager|files?|director(y|ies)|archives?|"
     r"compress\w*|zip|tar)\b", "sistem"),
]]

NEW_CATEGORIES = [
    ("games", "Games", "Oyunlar"),
    ("internet", "Browsers & internet", "Tarayıcılar ve internet"),
    ("maps", "Maps, travel & weather", "Harita, seyahat ve hava durumu"),
    ("health", "Health & fitness", "Sağlık ve spor"),
    ("phone", "Mobile system & customization", "Mobil sistem ve kişiselleştirme"),
    ("utility", "Utilities", "Yardımcı araçlar"),
    ("cli", "Terminal & shell utilities", "Terminal ve kabuk araçları"),
    ("lang", "Programming languages & build tools", "Programlama dilleri ve derleme araçları"),
    ("devops", "Cloud, containers & DevOps", "Bulut, konteyner ve DevOps"),
    ("reading", "Books, comics & reading", "Kitap, çizgi roman ve okuma"),
]


def classify(labels, default, name="", desc=""):
    """Source category first when it is specific; otherwise name/description keywords; otherwise the fallback."""
    low = [l.lower() for l in labels]
    fallback = default
    for needle, cat in RULES:
        if any(needle in l for l in low):
            if needle not in GENERIC:
                return cat
            fallback = cat
            break
    text = f"{name} {desc}"
    for rx, cat in TEXT_RULES:
        if rx.search(text):
            return cat
    return fallback


def source_key(url):
    """Return ('repo', 'owner/name') for GitHub, ('url', url) for other forges, or None."""
    if not url or not isinstance(url, str):
        return None
    url = url.strip()
    m = GITHUB_RE.match(url)
    if m and m.group(1).lower() not in SKIP_OWNERS:
        return "repo", f"{m.group(1)}/{m.group(2)}"
    if url.startswith("https://") and any(f in url for f in FORGES):
        return "url", url.rstrip("/")
    return None


def clean(text, limit=220):
    text = re.sub(r"\s+", " ", (text or "")).strip()
    text = re.sub(r"[<>]", "", text)  # sources are untrusted; no markup survives
    if len(text) > limit:
        text = text[:limit - 1].rsplit(" ", 1)[0] + "…"
    if text and text[0].islower():
        text = text[0].upper() + text[1:]
    return text


def from_selfhosted(raw):
    import yaml  # noqa: PLC0415
    tar = tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz")
    files = {m.name.split("/", 1)[1]: m for m in tar.getmembers() if m.isfile() and "/" in m.name}
    nonfree = {l["identifier"] for l in yaml.safe_load(tar.extractfile(files["licenses-nonfree.yml"]))}
    out = []
    for name, member in files.items():
        if not (name.startswith("software/") and name.endswith(".yml")):
            continue
        s = yaml.safe_load(tar.extractfile(member))
        if not isinstance(s, dict) or s.get("archived") or set(s.get("licenses") or []) & nonfree:
            continue
        key = source_key(s.get("source_code_url")) or source_key(s.get("website_url"))
        if not key:
            continue
        desc = s.get("description") or ""
        m = ALT_RE.search(desc)
        alt = m.group(1).strip() if m else ""
        out.append({"use": s["name"], key[0]: key[1], "desc": clean(ALT_RE.sub("", desc)),
                    "for": clean(alt, 120), "tags": ["self-host"],
                    "cat": classify(s.get("tags") or [], "ev", s["name"], desc), "src": "awesome-selfhosted"})
    return out


def from_fdroid(raw):
    data = json.loads(raw)
    out = []
    for pkg in data["packages"].values():
        m = pkg.get("metadata", {})
        key = source_key(m.get("sourceCode"))
        if not key:
            continue
        name = m.get("name") or {}
        summ = m.get("summary") or {}
        en = name.get("en-US") or next(iter(name.values()), "")
        desc = summ.get("en-US") or next(iter(summ.values()), "")
        if not en or not desc:
            continue
        it = {"use": clean(en, 80), key[0]: key[1], "desc": clean(desc), "tags": ["mobile"],
              "cat": classify(m.get("categories") or [], "utility", en, desc), "src": "f-droid"}
        tr = summ.get("tr") or summ.get("tr-TR")
        if tr:
            it["desc_tr"] = clean(tr)
        out.append(it)
    return out


def from_flathub(raw):
    root = ET.fromstring(gzip.decompress(raw))
    xml_lang = "{http://www.w3.org/XML/1998/namespace}lang"
    out = []
    for c in root.iter("component"):
        if c.get("type") not in ("desktop-application", "desktop", "console-application"):
            continue
        lic = (c.findtext("project_license") or "").lower()
        if not lic or "proprietary" in lic or "licenseref" in lic:
            continue
        urls = {u.get("type"): (u.text or "").strip() for u in c.findall("url")}
        key = source_key(urls.get("vcs-browser")) or source_key(urls.get("homepage"))
        if not key:
            continue
        names = [n for n in c.findall("name") if not n.get(xml_lang)]
        summaries = {s.get(xml_lang): s.text for s in c.findall("summary")}
        if not names or not summaries.get(None):
            continue
        cats = [x.text or "" for x in c.findall("categories/category")]
        it = {"use": clean(names[0].text, 80), key[0]: key[1], "desc": clean(summaries[None]), "tags": ["desktop"],
              "cat": classify(cats, "utility", names[0].text, summaries[None]), "src": "flathub"}
        if summaries.get("tr"):
            it["desc_tr"] = clean(summaries["tr"])
        out.append(it)
    return out


LIB_RE = re.compile(r"\b(librar(y|ies)|bindings?|headers?|sdk|api for|framework for|implementation of|"
                    r"toolkit for|plugin for|module for|extension for|wrapper for|interface to)\b", re.I)


def from_homebrew(raw):
    out = []
    for f in json.loads(raw):
        if f.get("deprecated") or f.get("disabled") or "@" in f["name"] or not f.get("license"):
            continue
        desc = f.get("desc") or ""
        if f["name"].startswith("lib") or LIB_RE.search(desc):
            continue
        stable = ((f.get("urls") or {}).get("stable") or {}).get("url")
        key = source_key(f.get("homepage")) or source_key(stable)
        if not key or key[0] != "repo":
            continue
        out.append({"use": f["name"], "repo": key[1], "desc": clean(desc), "tags": ["cli"],
                    "cat": classify([], "cli", f["name"], desc), "src": "homebrew"})
    return out


def merge(groups, curated_keys):
    """Deduplicate across sources by repository; earlier sources win, platform tags are unioned."""
    seen, out = {}, []
    for items in groups:
        for it in items:
            k = (it.get("repo") or it.get("url")).lower()
            if k in curated_keys:
                continue
            if k in seen:
                prev = seen[k]
                prev["tags"] = sorted(set(prev["tags"]) | set(it["tags"]))
                for f in ("desc_tr", "for"):
                    if it.get(f) and not prev.get(f):
                        prev[f] = it[f]
                prev["src"] = sorted(set(prev["src"]) | {it["src"]})
                continue
            it = {k2: v for k2, v in it.items() if v}
            it["src"] = [it["src"]]
            seen[k] = it
            out.append(it)
    return sorted(out, key=lambda i: (i["cat"], i["use"].lower()))


def fetch(name, src_dir):
    if src_dir:
        return (Path(src_dir) / name).read_bytes()
    req = urllib.request.Request(SOURCES[name], headers={"User-Agent": "use-this-instead-import"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()


def self_test():
    assert source_key("https://github.com/foo/bar.git") == ("repo", "foo/bar")
    assert source_key("https://github.com/foo/bar/tree/main/x") == ("repo", "foo/bar")
    assert source_key("https://github.com/sponsors/foo") is None
    assert source_key("https://codeberg.org/a/b/") == ("url", "https://codeberg.org/a/b")
    assert source_key("http://example.com/x") is None
    assert classify(["Puzzle Game"], "utility") == "games"
    assert classify(["Password & 2FA"], "utility") == "parola"
    assert classify(["Utility"], "utility", "Key Cutter", "Easily generate passwords") == "parola"
    assert classify([], "cli", "kubectx", "Tool that can switch between kubectl contexts easily") == "devops"
    assert classify([], "cli", "dive", "Tool for exploring each layer in a docker image") == "devops"
    assert classify(["Network", "InstantMessaging"], "utility", "Fractal", "Matrix group messaging app") == "iletisim"
    assert classify([], "cli", "zzz", "Something entirely unrelated") == "cli"
    assert classify(["System"], "utility", "Termux", "Terminal emulator with packages") == "cli"
    assert classify([], "cli", "zf", "Command-line fuzzy finder") == "cli"
    assert classify([], "cli", "witr", "Why is this running?") == "cli"
    assert classify(["Workout"], "utility", "GymMane", "Dark, offline gym log") == "health"
    assert clean("<b>x</b> " + "a " * 200).startswith("Bx") and len(clean("a " * 200)) <= 220
    m = ALT_RE.search("Micro-blog tool (alternative to Twitter, Bluesky).")
    assert m and m.group(1) == "Twitter, Bluesky"


def main():
    self_test()
    src_dir = sys.argv[sys.argv.index("--from") + 1] if "--from" in sys.argv else None
    curated = json.loads(CURATED.read_text(encoding="utf-8"))
    keys = {(i.get("repo") or i.get("url")).lower() for c in curated["categories"] for i in c["items"]}
    groups = [
        from_selfhosted(fetch("selfhosted.tar.gz", src_dir)),
        from_flathub(fetch("flathub.xml.gz", src_dir)),
        from_fdroid(fetch("fdroid.json", src_dir)),
        from_homebrew(fetch("brew.json", src_dir)),
    ]
    for name, g in zip(("awesome-selfhosted", "flathub", "f-droid", "homebrew"), groups):
        print(f"{name}: {len(g)} candidates")
    items = merge(groups, keys)
    OUT.write_text(json.dumps({"items": items}, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(f"catalog: {len(items)} entries (after dedupe and curated overlap)")


if __name__ == "__main__":
    main()
