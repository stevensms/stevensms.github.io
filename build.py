#!/usr/bin/env python3
"""Build Steven's homepage. Shared content (CATS/ITEMS) lives here; each look is a theme under themes/.

  /          -> themes/portal  (default)
  /vending/  -> themes/vending (saved vending-machine look)
The switch button in each theme remembers the choice in localStorage (key: steven-theme).
"""
import json, html, pathlib, sys

ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))

SVG = {
"carton": '''<svg viewBox="0 0 100 130" aria-hidden="true"><path d="M22 44 50 24 78 44V126H22Z" fill="#2f9e58"/><path d="M22 44 50 24V126H22Z" fill="#000" opacity=".08"/><rect x="36" y="15" width="28" height="11" fill="#22803f"/><circle cx="50" cy="84" r="22" fill="#fff3d6"/><path d="M30 95q20-15 40 0Z" fill="#f2c14e"/><path d="M50 92q3-13-2-24" stroke="#6b3e1e" stroke-width="3" fill="none" stroke-linecap="round"/><path d="M48 68q-10-2-14 6M48 68q10-4 14 4M48 68q-4-8-12-8M48 68q6-8 13-6" stroke="#2f9e58" stroke-width="3" fill="none" stroke-linecap="round"/><path d="M30 100q5-3 10 0t10 0 10 0 10 0" stroke="#3b82c4" stroke-width="2.5" fill="none" stroke-linecap="round"/></svg>''',
"fishcan": '''<svg viewBox="0 0 100 130" aria-hidden="true"><rect x="27" y="26" width="46" height="100" rx="6" fill="#1d63c9"/><rect x="33" y="33" width="5" height="84" rx="2.5" fill="#fff" opacity=".2"/><ellipse cx="50" cy="27" rx="23" ry="5" fill="#d3d9e1"/><ellipse cx="50" cy="27" rx="16" ry="3" fill="#aab3bf"/><rect x="27" y="119" width="46" height="7" rx="3.5" fill="#97a1ad"/><path d="M38 74q12-13 24 0-12 13-24 0Z" fill="#ffd23f"/><path d="M61 74l9-7v14Z" fill="#ffd23f"/><circle cx="43.5" cy="72" r="1.8" fill="#14213d"/><path d="M41 96q4-4 8 0-4 4-8 0ZM49 96l3-2.5v5ZM53 104q4-4 8 0-4 4-8 0ZM61 104l3-2.5v5Z" fill="#a8dcff"/><circle cx="62" cy="58" r="2" fill="none" stroke="#a8dcff" stroke-width="1.2"/><circle cx="66" cy="52" r="1.4" fill="none" stroke="#a8dcff" stroke-width="1.2"/></svg>''',
"dinobag": '''<svg viewBox="0 0 100 130" aria-hidden="true"><path d="M20 24l5-5 5 5 5-5 5 5 5-5 5 5 5-5 5 5 5-5 5 5 5-5 5 5Q87 75 80 124l-5 5-5-5-5 5-5-5-5 5-5-5-5 5-5-5-5 5-5-5-5 5-5-5Q13 75 20 24Z" fill="#f28c1b"/><path d="M24 32h52" stroke="#c96a08" stroke-width="3"/><circle cx="70" cy="56" r="5" fill="#ffe066"/><g fill="#2d5a27"><ellipse cx="50" cy="82" rx="20" ry="11"/><ellipse cx="72" cy="86" rx="6.5" ry="5"/><path d="M35 75l3-7 3 7ZM43 72l3-7 3 7ZM51 71l3-7 3 7ZM59 73l3-7 3 7Z"/><rect x="38" y="88" width="5.5" height="11" rx="2"/><rect x="56" y="88" width="5.5" height="11" rx="2"/><circle cx="16.5" cy="78" r="5"/></g><path d="M31 84Q22 86 18 80" stroke="#2d5a27" stroke-width="4.5" fill="none" stroke-linecap="round"/><circle cx="74" cy="84.5" r="1.3" fill="#fff"/></svg>''',
"freecan": '''<svg viewBox="0 0 100 130" aria-hidden="true"><rect x="27" y="26" width="46" height="100" rx="6" fill="#0e9f74"/><rect x="33" y="33" width="5" height="84" rx="2.5" fill="#fff" opacity=".2"/><ellipse cx="50" cy="27" rx="23" ry="5" fill="#d3d9e1"/><ellipse cx="50" cy="27" rx="16" ry="3" fill="#aab3bf"/><rect x="27" y="119" width="46" height="7" rx="3.5" fill="#97a1ad"/><rect x="27" y="56" width="46" height="46" fill="#0a7d5b"/><text class="free-days" x="50" y="83" text-anchor="middle" font-size="20" fill="#fff">----</text><text x="50" y="97" text-anchor="middle" font-size="9" fill="#c9f7e4" class="can-sub">DAYS FREE</text></svg>''',
"toolbox": '''<svg viewBox="0 0 100 130" aria-hidden="true"><rect x="24" y="22" width="52" height="104" rx="3" fill="#ffcf33"/><rect x="68" y="22" width="8" height="104" fill="#000" opacity=".1"/><path d="M24 30h52" stroke="#e0a800" stroke-width="2"/><circle cx="47" cy="68" r="17" fill="#fff8e1" stroke="#1d2a5b" stroke-width="3"/><path d="M47 54l5 14h-10Z" fill="#d42a2f"/><path d="M47 82l5-14h-10Z" fill="#1d2a5b"/><circle cx="47" cy="68" r="2" fill="#fff8e1"/><text class="box-word" x="47" y="113" text-anchor="middle" font-size="22" fill="#1d2a5b">AI</text></svg>''',
"blister": '''<svg viewBox="0 0 100 130" aria-hidden="true"><rect x="20" y="20" width="60" height="106" rx="4" fill="#1b2740"/><rect x="42" y="25" width="16" height="5" rx="2.5" fill="#0b1120"/><image href="../img/imagestudio.webp" x="27" y="38" width="46" height="46" preserveAspectRatio="xMidYMid slice"/><rect x="25" y="36" width="50" height="50" rx="6" fill="#fff" fill-opacity=".1" stroke="#fff" stroke-opacity=".55" stroke-width="1.5"/><path d="M30 41q8-3 14 0" stroke="#fff" stroke-opacity=".7" stroke-width="2" fill="none" stroke-linecap="round"/><text class="box-word" x="50" y="104" text-anchor="middle" font-size="10" fill="#ffd23f">IMAGE STUDIO</text><g transform="rotate(-12 66 94)"><rect x="54" y="86" width="26" height="13" rx="2" fill="#d42a2f"/><text x="67" y="96" text-anchor="middle" font-size="9" fill="#fff" class="cn">演示</text></g></svg>''',
"clockbox": '''<svg viewBox="0 0 100 130" aria-hidden="true"><rect x="22" y="26" width="56" height="100" rx="4" fill="#1a1a2e"/><rect x="70" y="26" width="8" height="100" fill="#000" opacity=".18"/><circle cx="48" cy="66" r="21" fill="#0f1020" stroke="#2b2d52" stroke-width="2"/><path d="M48 45a21 21 0 0 1 21 21" stroke="#6bcb77" stroke-width="6" fill="none"/><path d="M69 66a21 21 0 0 1-12 19" stroke="#4d96ff" stroke-width="6" fill="none"/><path d="M57 85a21 21 0 0 1-23-4" stroke="#9b59b6" stroke-width="6" fill="none"/><path d="M34 81a21 21 0 0 1-7-15" stroke="#e74c3c" stroke-width="6" fill="none"/><path d="M48 66l9-12" stroke="#ff4757" stroke-width="2.5" stroke-linecap="round"/><circle cx="48" cy="66" r="2.5" fill="#ff4757"/><text class="box-word" x="48" y="112" text-anchor="middle" font-size="11" fill="#00d4ff">24H SHIFT</text></svg>''',
"thermo": '''<svg viewBox="0 0 100 130" aria-hidden="true"><rect x="22" y="22" width="56" height="104" rx="5" fill="#141414"/><rect x="22" y="22" width="56" height="10" rx="5" fill="#eab308"/><rect x="43" y="40" width="14" height="58" rx="7" fill="#262626" stroke="#3a3a3a" stroke-width="1.5"/><rect x="46.5" y="62" width="7" height="38" rx="3.5" fill="#f97316"/><circle cx="50" cy="104" r="10" fill="#f97316" stroke="#262626" stroke-width="3"/><path d="M60 48h6M60 58h4M60 68h6M60 78h4M60 88h6" stroke="#eab308" stroke-width="1.6"/><text class="box-word" x="50" y="124" text-anchor="middle" font-size="9" fill="#eab308">GOLDENHEAT</text></svg>''',
}

CATS = [("A", "游戏", "给孩子做的小游戏"), ("B", "工具", "自己天天在用的小工具"), ("C", "AI 实验", "AI 驱动的产品，放的是演示版")]
ITEMS = [
    dict(code="A1", cover="animal-island", short="动物岛", name="动物岛小侦探", pkg="carton", href="games/animal-island/", status="try",
         desc="20 关四种玩法：恐龙接桥、鱼群规律、小鸟住窝、松鼠分松果。"),
    dict(code="A2", cover="fish-game", short="大鱼吃小鱼", name="大鱼吃小鱼", pkg="fishcan", href="games/fish-game/", status="try",
         desc="小朋友设计的游戏。和印鱼伙伴找小鱼、躲大鱼，挑战吃满 110 条。"),
    dict(code="A3", cover="jurassic", short="绿甲龙", name="绿甲龙群龙大战", pkg="dinobag", href="games/jurassic-ankylosaurus/", status="try",
         desc="吃蕨草和黄金果，躲进草丛，用尾锤反击。四档难度。"),
    dict(code="B1", cover="smoke", short="自由计时", name="自由计时器", pkg="freecan", href="smoke/", status="try",
         desc="从 2023 年 9 月 21 日起，一秒一秒往上数。罐子上就是今天的天数。",
         pdesc="从 2023 年 9 月 21 日起，一秒一秒往上数。今天是第 <span class=\"free-days\">1,194</span> 天。"),
    dict(code="B2", cover="growth", short="AI 工具导航", name="AI 工具导航", pkg="toolbox", href="growth/", status="try",
         desc="做出海网站时常用的 AI 与建站工具，一页看完。"),
    dict(code="B3", cover="shift", short="排班时钟", name="排班时钟 ShiftClock", pkg="clockbox", href="shift/", status="demo",
         desc="24 小时圆形排班图，一眼看出现在谁在班。原本是 Chrome 插件，这里用示例数据。"),
    dict(code="C1", cover="imagestudio", short="图片工作室", name="图片工作室 Image Studio", pkg="blister", href="imagestudio/", status="demo",
         desc="一句话生成一幅画。演示版不会真的生成，会从样品图里挑一张给你。"),
    dict(code="C2", cover="heat", short="GoldenHeat", name="GoldenHeat 投资温度计", pkg="thermo", href="heat/", status="demo",
         desc="月线趋势、美林时钟、估值百分位放在一个面板。演示版是某一天的数据快照，不构成投资建议。"),
    dict(code="C3", short="补货中", name="补货中", pkg=None, href="", status="soon", desc="下一件正在做，过几天再来看看。"),
]
STATUS = {"try": "可试用", "demo": "演示版", "show": "仅展示", "soon": "补货中"}

def coil():
    loops = "".join(f'<ellipse cx="{x}" cy="12" rx="5.5" ry="9" transform="rotate(18 {x} 12)"/>' for x in range(-12, 130, 10))
    return f'<svg class="coil" viewBox="0 0 110 24" preserveAspectRatio="none" aria-hidden="true"><g>{loops}</g></svg>'

def slot(it):
    e = html.escape
    tag = "a" if it["href"] else "button"
    attrs = f'href="../{it["href"]}"' if it["href"] else 'type="button"'
    pkg = f'<span class="pkg">{SVG[it["pkg"]]}</span>' if it["pkg"] else '<span class="pkg empty"></span>'
    return (f'<{tag} class="slot s-{it["status"]}" {attrs} data-code="{it["code"]}" '
            f'aria-label="{it["code"]} {e(it["name"])}，{STATUS[it["status"]]}">'
            f'{pkg}{coil()}'
            f'<span class="tag"><b>{it["code"]}</b><span class="tname">{e(it["short"])}</span>'
            f'<i class="st st-{it["status"]}">{STATUS[it["status"]]}</i></span></{tag}>')

rows = "".join(f'<div class="row" role="group" aria-label="{c[1]}"><span class="rowlab" aria-hidden="true">{c[0]} · {c[1]}</span>' + "".join(slot(i) for i in ITEMS[r*3:r*3+3]) + '</div>' for r, c in enumerate(CATS))
data = {i["code"]: {k: i[k] for k in ("name", "desc", "href", "status")} for i in ITEMS}
cats = [{"code": c[0], "name": c[1], "note": c[2]} for c in CATS]

# ---------- theme: vending (served at /vending/) ----------
tpl = (ROOT / "themes/vending/template.html").read_text()
out = tpl.replace("{{ROWS}}", rows).replace("{{DATA}}", json.dumps(data, ensure_ascii=False)).replace("{{CATS}}", json.dumps(cats, ensure_ascii=False))
(ROOT / "vending").mkdir(exist_ok=True)
(ROOT / "vending/index.html").write_text(out)
print("vending/index.html", len(out))

# ---------- theme: portal (default, served at /) ----------
import themes.portal.render as portal
out = portal.render(ROOT, CATS, ITEMS, STATUS)
(ROOT / "index.html").write_text(out)
print("index.html", len(out))
