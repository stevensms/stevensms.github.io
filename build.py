#!/usr/bin/env python3
"""Build the alternate vending-machine homepage at /vending/ (static file, Jekyll copies it as-is).

The main site (/, /writing/, /works/, /about/) is Jekyll: see _config.yml, _layouts/, _data/works.json.
The old card-grid portal is archived under themes/portal (git tag theme-portal-v1).
Only direct links and the legacy /?theme=vending URL open this page.

The catalog is generated from _data/works.json (groups / items / status) — the one source
of truth shared with the main site; the vending page keeps no copy of its own. "featured"
belongs to the main homepage and is ignored here.

The shelf is fixed hardware: three shelves (groups A/B/C) of three numbered cells (1/2/3)
addressed by the 3x3 keypad, so an item must use an unused code A1..C3 with "group" set to
the same letter. Anything that cannot fit — unknown code, duplicate cell, extra group,
unknown pkg/status — is a hard build error; nothing is ever dropped silently.

Links: on a local dev server (localhost / file://) work links point at
https://stevensms.github.io/ because the sub-sites are separate repositories and are not
checked out locally; in production the page keeps its plain relative paths.
"""
import json, html, pathlib, re, sys

ROOT = pathlib.Path(__file__).parent
DATA_FILE = ROOT / "_data" / "works.json"
SHELF = ("A", "B", "C")                     # keypad letters = the three shelves
CELLS = ("1", "2", "3")                     # keypad digits = the three numbered cells
BEHAVIOR = ("try", "demo", "show", "soon")  # statuses the machine knows how to vend

try:  # deterministic messages (incl. Chinese item names) even when stdout/stderr are piped,
    sys.stdout.reconfigure(encoding="utf-8")  # where the locale may not be UTF-8 (e.g. Windows)
    sys.stderr.reconfigure(encoding="utf-8")
except (AttributeError, ValueError, OSError):
    pass

SVG = {
"board": '''<svg viewBox="0 0 100 130" aria-hidden="true"><rect x="20" y="24" width="60" height="102" rx="5" fill="#4262ce"/><path d="M70 24h5q5 0 5 5v92q0 5-5 5h-5Z" fill="#2a439b"/><rect x="26" y="42" width="38" height="42" rx="4" fill="#e5edff"/><path d="M32 77V64h7v13Zm10 0V50h7v27Zm10 0V57h7v20Z" fill="#4262ce"/><path d="M42 77V50h7v27Z" fill="#ef9538"/><text class="box-word" x="45" y="107" text-anchor="middle" font-size="14" fill="#fff">RANK</text></svg>''',
"carton": '''<svg viewBox="0 0 100 130" aria-hidden="true"><path d="M22 44 50 24 78 44V126H22Z" fill="#2f9e58"/><path d="M22 44 50 24V126H22Z" fill="#000" opacity=".08"/><rect x="36" y="15" width="28" height="11" fill="#22803f"/><circle cx="50" cy="84" r="22" fill="#fff3d6"/><path d="M30 95q20-15 40 0Z" fill="#f2c14e"/><path d="M50 92q3-13-2-24" stroke="#6b3e1e" stroke-width="3" fill="none" stroke-linecap="round"/><path d="M48 68q-10-2-14 6M48 68q10-4 14 4M48 68q-4-8-12-8M48 68q6-8 13-6" stroke="#2f9e58" stroke-width="3" fill="none" stroke-linecap="round"/><path d="M30 100q5-3 10 0t10 0 10 0 10 0" stroke="#3b82c4" stroke-width="2.5" fill="none" stroke-linecap="round"/></svg>''',
"fishcan": '''<svg viewBox="0 0 100 130" aria-hidden="true"><rect x="27" y="26" width="46" height="100" rx="6" fill="#1d63c9"/><rect x="33" y="33" width="5" height="84" rx="2.5" fill="#fff" opacity=".2"/><ellipse cx="50" cy="27" rx="23" ry="5" fill="#d3d9e1"/><ellipse cx="50" cy="27" rx="16" ry="3" fill="#aab3bf"/><rect x="27" y="119" width="46" height="7" rx="3.5" fill="#97a1ad"/><path d="M38 74q12-13 24 0-12 13-24 0Z" fill="#ffd23f"/><path d="M61 74l9-7v14Z" fill="#ffd23f"/><circle cx="43.5" cy="72" r="1.8" fill="#14213d"/><path d="M41 96q4-4 8 0-4 4-8 0ZM49 96l3-2.5v5ZM53 104q4-4 8 0-4 4-8 0ZM61 104l3-2.5v5Z" fill="#a8dcff"/><circle cx="62" cy="58" r="2" fill="none" stroke="#a8dcff" stroke-width="1.2"/><circle cx="66" cy="52" r="1.4" fill="none" stroke="#a8dcff" stroke-width="1.2"/></svg>''',
"dinobag": '''<svg viewBox="0 0 100 130" aria-hidden="true"><path d="M20 24l5-5 5 5 5-5 5 5 5-5 5 5 5-5 5 5 5-5 5 5 5-5 5 5Q87 75 80 124l-5 5-5-5-5 5-5-5-5 5-5-5-5 5-5-5-5 5-5-5-5 5-5-5Q13 75 20 24Z" fill="#f28c1b"/><path d="M24 32h52" stroke="#c96a08" stroke-width="3"/><circle cx="70" cy="56" r="5" fill="#ffe066"/><g fill="#2d5a27"><ellipse cx="50" cy="82" rx="20" ry="11"/><ellipse cx="72" cy="86" rx="6.5" ry="5"/><path d="M35 75l3-7 3 7ZM43 72l3-7 3 7ZM51 71l3-7 3 7ZM59 73l3-7 3 7Z"/><rect x="38" y="88" width="5.5" height="11" rx="2"/><rect x="56" y="88" width="5.5" height="11" rx="2"/><circle cx="16.5" cy="78" r="5"/></g><path d="M31 84Q22 86 18 80" stroke="#2d5a27" stroke-width="4.5" fill="none" stroke-linecap="round"/><circle cx="74" cy="84.5" r="1.3" fill="#fff"/></svg>''',
"freecan": '''<svg viewBox="0 0 100 130" aria-hidden="true"><rect x="27" y="26" width="46" height="100" rx="6" fill="#0e9f74"/><rect x="33" y="33" width="5" height="84" rx="2.5" fill="#fff" opacity=".2"/><ellipse cx="50" cy="27" rx="23" ry="5" fill="#d3d9e1"/><ellipse cx="50" cy="27" rx="16" ry="3" fill="#aab3bf"/><rect x="27" y="119" width="46" height="7" rx="3.5" fill="#97a1ad"/><rect x="27" y="56" width="46" height="46" fill="#0a7d5b"/><text class="free-days" x="50" y="83" text-anchor="middle" font-size="20" fill="#fff">----</text><text x="50" y="97" text-anchor="middle" font-size="9" fill="#c9f7e4" class="can-sub">DAYS FREE</text></svg>''',
"toolbox": '''<svg viewBox="0 0 100 130" aria-hidden="true"><rect x="24" y="22" width="52" height="104" rx="3" fill="#ffcf33"/><rect x="68" y="22" width="8" height="104" fill="#000" opacity=".1"/><path d="M24 30h52" stroke="#e0a800" stroke-width="2"/><circle cx="47" cy="68" r="17" fill="#fff8e1" stroke="#1d2a5b" stroke-width="3"/><path d="M47 54l5 14h-10Z" fill="#d42a2f"/><path d="M47 82l5-14h-10Z" fill="#1d2a5b"/><circle cx="47" cy="68" r="2" fill="#fff8e1"/><text class="box-word" x="47" y="113" text-anchor="middle" font-size="22" fill="#1d2a5b">AI</text></svg>''',
"blister": '''<svg viewBox="0 0 100 130" aria-hidden="true"><rect x="20" y="20" width="60" height="106" rx="4" fill="#1b2740"/><rect x="42" y="25" width="16" height="5" rx="2.5" fill="#0b1120"/><image href="../img/imagestudio.webp" x="27" y="38" width="46" height="46" preserveAspectRatio="xMidYMid slice"/><rect x="25" y="36" width="50" height="50" rx="6" fill="#fff" fill-opacity=".1" stroke="#fff" stroke-opacity=".55" stroke-width="1.5"/><path d="M30 41q8-3 14 0" stroke="#fff" stroke-opacity=".7" stroke-width="2" fill="none" stroke-linecap="round"/><text class="box-word" x="50" y="104" text-anchor="middle" font-size="10" fill="#ffd23f">IMAGE STUDIO</text><g transform="rotate(-12 66 94)"><rect x="54" y="86" width="26" height="13" rx="2" fill="#d42a2f"/><text x="67" y="96" text-anchor="middle" font-size="9" fill="#fff" class="cn">演示</text></g></svg>''',
"clockbox": '''<svg viewBox="0 0 100 130" aria-hidden="true"><rect x="22" y="26" width="56" height="100" rx="4" fill="#1a1a2e"/><rect x="70" y="26" width="8" height="100" fill="#000" opacity=".18"/><circle cx="48" cy="66" r="21" fill="#0f1020" stroke="#2b2d52" stroke-width="2"/><path d="M48 45a21 21 0 0 1 21 21" stroke="#6bcb77" stroke-width="6" fill="none"/><path d="M69 66a21 21 0 0 1-12 19" stroke="#4d96ff" stroke-width="6" fill="none"/><path d="M57 85a21 21 0 0 1-23-4" stroke="#9b59b6" stroke-width="6" fill="none"/><path d="M34 81a21 21 0 0 1-7-15" stroke="#e74c3c" stroke-width="6" fill="none"/><path d="M48 66l9-12" stroke="#ff4757" stroke-width="2.5" stroke-linecap="round"/><circle cx="48" cy="66" r="2.5" fill="#ff4757"/><text class="box-word" x="48" y="112" text-anchor="middle" font-size="11" fill="#00d4ff">24H SHIFT</text></svg>''',
"thermo": '''<svg viewBox="0 0 100 130" aria-hidden="true"><rect x="22" y="22" width="56" height="104" rx="5" fill="#141414"/><rect x="22" y="22" width="56" height="10" rx="5" fill="#eab308"/><rect x="43" y="40" width="14" height="58" rx="7" fill="#262626" stroke="#3a3a3a" stroke-width="1.5"/><rect x="46.5" y="62" width="7" height="38" rx="3.5" fill="#f97316"/><circle cx="50" cy="104" r="10" fill="#f97316" stroke="#262626" stroke-width="3"/><path d="M60 48h6M60 58h4M60 68h6M60 78h4M60 88h6" stroke="#eab308" stroke-width="1.6"/><text class="box-word" x="50" y="124" text-anchor="middle" font-size="9" fill="#eab308">GOLDENHEAT</text></svg>''',
}

def die(msg):
    sys.exit("build.py: " + msg)


def esc(x):
    return html.escape(str(x), quote=True)


def js(obj):
    # JSON for an inline <script>: escape "<" so a "</script>" inside data cannot break out.
    return json.dumps(obj, ensure_ascii=False).replace("<", "\\u003c")


def load_works():
    try:
        doc = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        die(f"{DATA_FILE.name} not found: {DATA_FILE}")
    except json.JSONDecodeError as exc:
        die(f"{DATA_FILE.name} is not valid JSON: {exc}")
    groups, items, status = doc.get("groups"), doc.get("items"), doc.get("status")
    if not isinstance(groups, list) or not isinstance(items, list) or not isinstance(status, dict):
        die('_data/works.json needs "groups" (list), "items" (list) and "status" (map)')
    return groups, items, status


def validate(groups, items, status):
    """Fixed shelf: 3 rows (A/B/C) x 3 numbered cells; refuse anything that cannot fit."""
    keys = [g.get("key") for g in groups]
    if keys != list(SHELF):
        die(f'"groups" must be exactly {"/".join(SHELF)} in this order, got {keys} — the machine has three shelves')
    for g in groups:
        if not str(g.get("name") or "").strip():
            die(f'group {g.get("key")}: missing "name"')
    seen = {}
    for it in items:
        code = it.get("code")
        where = f'item "{code}"' if code else "item without a code"
        if not (isinstance(code, str) and len(code) == 2 and code[0] in SHELF and code[1] in CELLS):
            die(f"{where}: unsupported code — the 3x3 shelf only takes A1..C3 "
                "(letter A/B/C + number 1/2/3); remove the item or extend the machine, nothing is dropped silently")
        if code in seen:
            die(f'{where}: cell {code} is already taken by "{seen[code].get("name")}"')
        seen[code] = it
        if str(it.get("group") or "") != code[0]:
            die(f'{where}: "group" must be "{code[0]}" to match the code')
        st = it.get("status")
        if not isinstance(st, str) or st not in status or not str(status[st] or "").strip():
            die(f'{where}: status "{st}" needs a label in "_data/works.json" -> "status"')
        if st not in BEHAVIOR:
            die(f'{where}: the machine only knows {" / ".join(BEHAVIOR)} — "{st}" has no vending behavior')
        for field in ("name", "desc"):
            if not str(it.get(field) or "").strip():
                die(f'{where}: missing "{field}"')
        href = str(it.get("href") or "")
        if href and (href.startswith((".", "/")) or ":" in href):
            die(f'{where}: href must be a plain relative path like "games/animal-island/", got "{href}"')
        if not href and st in ("try", "demo"):
            die(f'{where}: status "{st}" opens a site, so "href" is required')
        pkg = str(it.get("pkg") or "")
        if pkg and pkg not in SVG:
            die(f'{where}: unknown pkg "{pkg}" (known: {", ".join(sorted(SVG))})')
        if not pkg and st != "soon":
            die(f'{where}: only a restocking ("soon") cell may have an empty pkg')

def coil():
    loops = "".join(f'<ellipse cx="{x}" cy="12" rx="5.5" ry="9" transform="rotate(18 {x} 12)"/>' for x in range(-12, 130, 10))
    return f'<svg class="coil" viewBox="0 0 110 24" preserveAspectRatio="none" aria-hidden="true"><g>{loops}</g></svg>'

def slot(it):
    label = esc(LABELS[it["status"]])
    tag = "a" if it["href"] else "button"
    attrs = f'href="../{esc(it["href"])}" data-href="{esc(it["href"])}"' if it["href"] else 'type="button"'
    pkg = f'<span class="pkg">{SVG[it["pkg"]]}</span>' if it["pkg"] else '<span class="pkg empty"></span>'
    return (f'<{tag} class="slot s-{it["status"]}" {attrs} data-code="{it["code"]}" style="grid-column:{it["code"][1]}" '
            f'aria-label="{it["code"]} {esc(it["name"])}，{label}">'
            f'{pkg}{coil()}'
            f'<span class="tag"><b>{it["code"]}</b><span class="tname">{esc(it["short"])}</span>'
            f'<i class="st st-{it["status"]}">{label}</i></span></{tag}>')

# ---------- theme: vending (served at /vending/) ----------
groups, items, status = load_works()
validate(groups, items, status)
LABELS = {k: str(v) for k, v in status.items()}
groups = [{"key": str(g["key"]), "name": str(g["name"]), "note": str(g.get("note") or "")} for g in groups]
items = [{**it, "pkg": str(it.get("pkg") or ""), "href": str(it.get("href") or ""),
          "name": str(it["name"]), "desc": str(it["desc"]), "short": str(it.get("short") or it["name"])} for it in items]

rows = ""
for g in groups:
    shelf = sorted((i for i in items if i["group"] == g["key"]), key=lambda i: i["code"])
    if not shelf:
        continue
    rows += (f'<div class="row" role="group" aria-label="{esc(g["name"])}">'
             f'<span class="rowlab" aria-hidden="true">{esc(g["key"])} · {esc(g["name"])}</span>'
             + "".join(slot(i) for i in shelf) + '</div>')
data = {i["code"]: {k: i[k] for k in ("name", "desc", "href", "status")} for i in items}
cats = [{"code": g["key"], "name": g["name"], "note": g["note"]} for g in groups]

tpl = (ROOT / "themes/vending/template.html").read_text(encoding="utf-8")
PLACEHOLDERS = ("ROWS", "DATA", "CATS", "STATUS", "SOON")
unknown = sorted(set(re.findall(r"\{\{(\w+)\}\}", tpl)) - set(PLACEHOLDERS))
if unknown:
    die(f"themes/vending/template.html has unknown placeholders: {unknown}")
missing = [p for p in PLACEHOLDERS if "{{" + p + "}}" not in tpl]
if missing:
    die(f"themes/vending/template.html is missing placeholders: {missing}")
values = {"ROWS": rows, "DATA": js(data), "CATS": js(cats), "STATUS": js(LABELS),
          "SOON": LABELS.get("soon", "").replace("\\", "\\\\").replace('"', '\\"')}
out = re.sub(r"\{\{(\w+)\}\}", lambda m: values[m.group(1)], tpl)
(ROOT / "vending").mkdir(exist_ok=True)
(ROOT / "vending/index.html").write_text(out, encoding="utf-8")
print("vending/index.html", len(out))
print(f"  {len(groups)} shelves / {len(items)} cells, {sum(1 for i in items if i['status'] == 'soon')} restocking")
