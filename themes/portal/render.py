"""Portal theme: plain white personal-portfolio page with category sections and cover cards."""
import html, json

SWITCH_ICON = '<svg viewBox="0 0 20 20" aria-hidden="true"><rect x="4" y="2.5" width="12" height="15" rx="2" fill="none" stroke="currentColor" stroke-width="1.6"/><rect x="6.5" y="5" width="7" height="6" rx="1" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M7 14.5h6" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>'
ARROW = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M5 11 11 5M6 5h5v5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>'
GH = '<svg viewBox="0 0 16 16" aria-hidden="true"><path fill="currentColor" d="M8 0a8 8 0 0 0-2.53 15.59c.4.07.55-.17.55-.38v-1.33c-2.23.48-2.7-1.07-2.7-1.07-.36-.92-.89-1.17-.89-1.17-.73-.5.05-.49.05-.49.8.06 1.23.83 1.23.83.72 1.22 1.88.87 2.33.66.07-.52.28-.87.5-1.07-1.78-.2-3.65-.89-3.65-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82a7.6 7.6 0 0 1 4 0c1.53-1.03 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.28.82 2.15 0 3.07-1.87 3.75-3.66 3.95.29.25.54.73.54 1.48v2.2c0 .21.15.46.55.38A8 8 0 0 0 8 0Z"/></svg>'

PAGE = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Steven · 和 AI 一起做的小东西</title>
<meta name="description" content="Steven 和 AI 一起做的小游戏、小工具和 AI 实验。每一件都能直接打开试用。">
<meta name="theme-color" content="#ffffff">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%23111318'/%3E%3Ctext x='16' y='22.5' font-family='Arial' font-weight='700' font-size='18' text-anchor='middle' fill='%23fff'%3ES%3C/text%3E%3C/svg%3E">
<script>
// Theme memory: if the visitor last chose the vending look, go there (unless ?theme=portal).
(function(){try{var q=new URLSearchParams(location.search).get('theme');if(q){localStorage.setItem('steven-theme',q);}
if((q||localStorage.getItem('steven-theme'))==='vending'){location.replace('vending/');}}catch(e){}})();
</script>
<link rel="preload" href="fonts/notosc.woff2" as="font" type="font/woff2" crossorigin>
<style>
@font-face{font-family:"Geist";src:url(fonts/geist.woff2) format("woff2");font-weight:100 900;font-display:swap}
@font-face{font-family:"Noto Sans SC Sub";src:url(fonts/notosc.woff2) format("woff2");font-weight:100 900;font-display:swap}
:root{
  --bg:#ffffff; --bg-soft:#f6f7f9; --line:#e6e8ec; --line-strong:#d5d9df;
  --ink:#111318; --ink-2:#3d424c; --ink-3:#5f6672;
  --accent:#2b5cd9; --accent-ink:#1f47b0;
  --ok:#0b7a4b; --ok-bg:#e6f5ed; --demo:#1f47b0; --demo-bg:#e9effc;
  --font:"Geist","Noto Sans SC Sub",-apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;
  --ease:cubic-bezier(.16,1,.3,1);
  --r:14px;
}
*{box-sizing:border-box;margin:0;padding:0}
html{background:var(--bg);color:var(--ink);font-family:var(--font);-webkit-text-size-adjust:100%;scroll-behavior:smooth;scroll-padding-top:5rem;scrollbar-color:var(--line-strong) var(--bg)}
::selection{background:#d9e3fb;color:var(--ink)}
::-webkit-scrollbar{width:12px}::-webkit-scrollbar-track{background:var(--bg)}::-webkit-scrollbar-thumb{background:var(--line-strong);border:3px solid var(--bg);border-radius:8px}
body{min-height:100vh;line-height:1.6;font-size:16px;font-feature-settings:"ss01"}
a{color:inherit;text-decoration:none}
:focus-visible{outline:2px solid var(--accent);outline-offset:3px;border-radius:6px}
svg{display:block}
.wrap{max-width:1120px;margin:0 auto;padding:0 clamp(1.1rem,4vw,2rem)}

/* header */
.top{position:sticky;top:0;z-index:10;background:rgba(255,255,255,.88);backdrop-filter:saturate(1.6) blur(12px);-webkit-backdrop-filter:saturate(1.6) blur(12px);border-bottom:1px solid transparent;transition:border-color .2s}
.top.scrolled{border-bottom-color:var(--line)}
.top .wrap{display:flex;align-items:center;gap:1.5rem;height:3.75rem}
.brand{display:flex;align-items:center;gap:.6rem;font-weight:650;font-size:1rem;letter-spacing:-.01em}
.brand i{display:grid;place-items:center;width:1.75rem;height:1.75rem;border-radius:7px;background:var(--ink);color:#fff;font-style:normal;font-size:.9rem;font-weight:700}
.nav{display:flex;gap:.25rem;margin-left:auto}
.nav a{padding:.4rem .7rem;border-radius:8px;font-size:.92rem;color:var(--ink-2);transition:background .15s,color .15s}
.nav a:hover{background:var(--bg-soft);color:var(--ink)}
.switch{display:inline-flex;align-items:center;gap:.45rem;height:2.25rem;padding:0 .8rem;border:1px solid var(--line-strong);border-radius:9px;background:#fff;font:inherit;font-size:.88rem;color:var(--ink-2);cursor:pointer;transition:border-color .15s,color .15s,box-shadow .15s}
.switch svg{width:1.05rem;height:1.05rem}
.switch:hover{border-color:var(--ink-3);color:var(--ink);box-shadow:0 2px 6px -2px rgba(17,19,24,.12)}

/* intro */
.intro{padding-top:clamp(3.5rem,9vw,6.5rem);padding-bottom:clamp(2rem,5vw,3rem)}
.intro h1{font-size:clamp(2.2rem,5.6vw,3.9rem);line-height:1.08;letter-spacing:-.035em;font-weight:700;max-width:14em;text-wrap:balance}
.intro p{margin-top:1.1rem;max-width:36em;font-size:clamp(1.02rem,1.6vw,1.15rem);color:var(--ink-2);line-height:1.7}
.filters{display:flex;flex-wrap:wrap;gap:.5rem;margin-top:2rem}
.chip{display:inline-flex;align-items:center;gap:.45rem;height:2.25rem;padding:0 .95rem;border-radius:999px;border:1px solid var(--line-strong);background:#fff;font:inherit;font-size:.9rem;color:var(--ink-2);cursor:pointer;transition:all .15s}
.chip b{font-weight:500;font-variant-numeric:tabular-nums;color:var(--ink-3);font-size:.8rem}
.chip:hover{border-color:var(--ink-3);color:var(--ink)}
.chip[aria-pressed="true"]{background:var(--ink);border-color:var(--ink);color:#fff}
.chip[aria-pressed="true"] b{color:#c4c8d0}

/* sections */
.sec{padding:clamp(1.75rem,4vw,2.75rem) 0;border-top:1px solid var(--line)}
.sec[hidden]{display:none}
.sec-head{display:flex;align-items:baseline;justify-content:space-between;gap:1rem;margin-bottom:1.4rem}
.sec-head h2{font-size:clamp(1.3rem,2.4vw,1.6rem);letter-spacing:-.02em;font-weight:650}
.sec-head p{color:var(--ink-3);font-size:.92rem}
.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:clamp(1rem,2.2vw,1.5rem)}

.card{position:relative;display:flex;flex-direction:column;border:1px solid var(--line);border-radius:var(--r);background:#fff;overflow:hidden;transition:transform .35s var(--ease),box-shadow .35s var(--ease),border-color .2s}
.cover{position:relative;aspect-ratio:16/10;background:var(--bg-soft);overflow:hidden;border-bottom:1px solid var(--line)}
.cover img{width:100%;height:100%;object-fit:cover;display:block;transition:transform .6s var(--ease)}
.body{display:flex;flex-direction:column;gap:.45rem;padding:1rem 1.1rem 1.15rem;flex:1}
.title{display:flex;align-items:center;justify-content:space-between;gap:.75rem}
.title h3{font-size:1.05rem;font-weight:620;letter-spacing:-.01em;line-height:1.35}
.title h3 a::after{content:"";position:absolute;inset:0;border-radius:var(--r)}
.go{flex:none;width:1.75rem;height:1.75rem;display:grid;place-items:center;border-radius:50%;color:var(--ink-3);border:1px solid var(--line);transition:all .25s var(--ease)}
.go svg{width:.9rem;height:.9rem}
.desc{font-size:.92rem;color:var(--ink-2);line-height:1.65}
.free-days{font-variant-numeric:tabular-nums;font-weight:600;color:var(--ink)}
.meta{margin-top:auto;padding-top:.5rem;display:flex;gap:.5rem;align-items:center}
.badge{display:inline-flex;align-items:center;gap:.35rem;height:1.5rem;padding:0 .55rem;border-radius:6px;font-size:.78rem;font-weight:550}
.badge::before{content:"";width:.4rem;height:.4rem;border-radius:50%;background:currentColor}
.b-try{color:var(--ok);background:var(--ok-bg)}
.b-demo{color:var(--demo);background:var(--demo-bg)}
.path{font-size:.78rem;color:var(--ink-3);font-variant-numeric:tabular-nums}
@media (hover:hover){
  .card:hover{transform:translateY(-3px);border-color:var(--line-strong);box-shadow:0 14px 30px -14px rgba(17,19,24,.22),0 3px 8px -4px rgba(17,19,24,.08)}
  .card:hover .cover img{transform:scale(1.035)}
  .card:hover .go{background:var(--ink);border-color:var(--ink);color:#fff}
}
.card:has(a:focus-visible){outline:2px solid var(--accent);outline-offset:3px}
.card a:focus-visible{outline:none}

/* about + footer */
.about{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.4fr);gap:clamp(1.5rem,5vw,4rem);padding-top:clamp(2.5rem,6vw,4rem);padding-bottom:clamp(2.5rem,6vw,4rem);border-top:1px solid var(--line)}
.about h2{font-size:clamp(1.3rem,2.4vw,1.6rem);letter-spacing:-.02em;font-weight:650}
.about p{color:var(--ink-2);max-width:38em}
.about p+p{margin-top:.8rem}
.about a{color:var(--accent-ink);text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:3px}
footer{border-top:1px solid var(--line);padding:1.5rem 0 2.5rem;font-size:.85rem;color:var(--ink-3)}
footer .wrap{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:1rem}
footer .links{display:flex;gap:1rem;align-items:center}
footer .links a{display:inline-flex;align-items:center;gap:.35rem}
footer .links a:hover{color:var(--ink)}
footer .links svg{width:1rem;height:1rem}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}

@media (max-width:900px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media (max-width:640px){
  .nav{display:none}
  .switch{margin-left:auto}
  .grid{grid-template-columns:1fr}
  .sec-head{flex-direction:column;gap:.15rem}
  .about{grid-template-columns:1fr;gap:.8rem}
}
@media (prefers-reduced-motion:reduce){html{scroll-behavior:auto}*,*::before,*::after{transition:none!important;animation:none!important}}
</style>
</head>
<body>
<header class="top" id="top">
  <div class="wrap">
    <a class="brand" href="./" aria-label="Steven 首页"><i aria-hidden="true">S</i>Steven</a>
    <nav class="nav" aria-label="分类">{{NAV}}</nav>
    <button class="switch" type="button" data-theme-to="vending" title="切换到售货机版"><span>售货机版</span>{{SWITCH_ICON}}<i class="sr">切换到售货机版</i></button>
  </div>
</header>

<main>
  <section class="intro wrap">
    <h1>和 AI 一起做的小东西</h1>
    <p>你好，我是 Steven。白天上班，晚上和 AI 一起做小游戏、小工具和实验。这里每一件都能直接打开，不用登录，也不收集数据。</p>
    <div class="filters" role="group" aria-label="按分类筛选">{{CHIPS}}</div>
  </section>

  <div class="wrap" id="works">{{SECTIONS}}</div>

  <section class="about wrap" id="about">
    <h2>关于</h2>
    <div>
      <p>这里的作品都是我和 AI 一起写的：给孩子的小游戏、自己天天在用的工具、做到一半的 AI 产品。标「演示版」的需要后端，这里放的是不连后端的样子，看得到界面、点得动流程。</p>
      <p>有想法或者发现哪里坏了，可以去 <a href="https://github.com/stevensms">GitHub</a> 找我。</p>
    </div>
  </section>
</main>

<footer>
  <div class="wrap">
    <span>© 2026 Steven · 纯静态，托管在 GitHub Pages</span>
    <span class="links"><a href="https://github.com/stevensms">{{GH}}GitHub</a><button class="switch" type="button" data-theme-to="vending"><span>换成售货机版</span>{{SWITCH_ICON}}<i class="sr">切换到售货机版</i></button></span>
  </div>
</footer>

<script>
const START = new Date("2023-09-21T11:00:00+08:00");
document.querySelectorAll(".free-days").forEach(t => t.textContent = Math.floor((Date.now() - START) / 864e5).toLocaleString("en-US"));

document.querySelectorAll("[data-theme-to]").forEach(b => b.addEventListener("click", () => {
  try { localStorage.setItem("steven-theme", b.dataset.themeTo); } catch (e) {}
  location.href = "vending/";
}));

const bar = document.getElementById("top");
const onScroll = () => bar.classList.toggle("scrolled", scrollY > 8);
addEventListener("scroll", onScroll, { passive: true }); onScroll();

const chips = [...document.querySelectorAll(".chip")], secs = [...document.querySelectorAll(".sec")];
function filter(cat){
  chips.forEach(c => c.setAttribute("aria-pressed", String(c.dataset.cat === cat)));
  secs.forEach(s => s.hidden = !(cat === "all" || s.dataset.cat === cat));
}
chips.forEach(c => c.addEventListener("click", () => filter(c.dataset.cat)));
document.querySelectorAll(".nav a").forEach(a => a.addEventListener("click", () => filter("all")));
</script>
</body>
</html>
'''


def render(root, cats, items, status):
    e = html.escape
    live = [i for i in items if i["status"] != "soon" and i.get("href")]
    by_cat = {c[0]: [i for i in live if i["code"][0] == c[0]] for c in cats}
    ids = {"A": "games", "B": "tools", "C": "ai"}

    nav = "".join(f'<a href="#{ids[c[0]]}">{e(c[1])}</a>' for c in cats if by_cat[c[0]])
    chips = f'<button class="chip" type="button" data-cat="all" aria-pressed="true">全部 <b>{len(live)}</b></button>' + "".join(
        f'<button class="chip" type="button" data-cat="{ids[c[0]]}" aria-pressed="false">{e(c[1])} <b>{len(by_cat[c[0]])}</b></button>'
        for c in cats if by_cat[c[0]])

    def card(i):
        desc = i.get("pdesc") or e(i["desc"])
        badge = f'<span class="badge b-{i["status"]}">{status[i["status"]]}</span>'
        return (f'<article class="card"><div class="cover"><img src="img/covers/{i["cover"]}.webp" alt="" width="800" height="500" loading="lazy" decoding="async"></div>'
                f'<div class="body"><div class="title"><h3><a href="{i["href"]}">{e(i["name"])}</a></h3><span class="go" aria-hidden="true">{ARROW}</span></div>'
                f'<p class="desc">{desc}</p><div class="meta">{badge}<span class="path">/{i["href"]}</span></div></div></article>')

    sections = "".join(
        f'<section class="sec" id="{ids[c[0]]}" data-cat="{ids[c[0]]}" aria-labelledby="h-{ids[c[0]]}">'
        f'<div class="sec-head"><h2 id="h-{ids[c[0]]}">{e(c[1])}</h2><p>{e(c[2])}</p></div>'
        f'<div class="grid">{"".join(card(i) for i in by_cat[c[0]])}</div></section>'
        for c in cats if by_cat[c[0]])

    return (PAGE.replace("{{NAV}}", nav).replace("{{CHIPS}}", chips).replace("{{SECTIONS}}", sections)
            .replace("{{SWITCH_ICON}}", SWITCH_ICON).replace("{{GH}}", GH))
