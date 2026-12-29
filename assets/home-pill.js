/* Small "← Steven" pill linking back to the homepage. Self-contained; drop into any sub-site:
   <script src="/assets/home-pill.js" defer></script>
   Optional data-pos="bottom-left|bottom-right|top-left|top-right" = preferred corner.
   On load/resize it picks the first corner that doesn't cover a visible control; if every
   corner is busy it shrinks to a 28px "S" badge in the least-crowded corner. */
(function () {
  if (window.top !== window.self) return;
  var s = document.currentScript, pref = (s && s.dataset.pos) || "bottom-left";
  var corners = [pref].concat(["bottom-left", "bottom-right", "top-right", "top-left"].filter(function (c) { return c !== pref; }));
  var css =
    ".sms-home{position:fixed;z-index:2147483000;display:inline-flex;align-items:center;gap:6px;height:30px;padding:0 11px 0 6px;border-radius:999px;" +
    "background:rgba(18,20,24,.6);color:#fff!important;font:500 12.5px/1 -apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif;" +
    "text-decoration:none!important;letter-spacing:.01em;-webkit-backdrop-filter:blur(8px);backdrop-filter:blur(8px);" +
    "box-shadow:0 2px 10px rgba(0,0,0,.18);opacity:.6;transition:opacity .2s,background-color .2s;-webkit-tap-highlight-color:transparent}" +
    ".sms-home:hover,.sms-home:focus-visible{opacity:1;background:rgba(18,20,24,.88)}" +
    ".sms-home:focus-visible{outline:2px solid #fff;outline-offset:2px}" +
    ".sms-home i{display:grid;place-items:center;width:18px;height:18px;border-radius:5px;background:#fff;color:#121418;font:700 11px/1 Arial,sans-serif;font-style:normal}" +
    ".sms-home.mini{padding:0 6px}.sms-home.mini span{display:none}" +
    "@media (hover:none){.sms-home{opacity:.78}}@media print{.sms-home{display:none}}";
  var st = document.createElement("style"); st.textContent = css; document.head.appendChild(st);
  var a = document.createElement("a");
  a.className = "sms-home"; a.href = "/"; a.setAttribute("aria-label", "回到 Steven 的首页");
  a.innerHTML = '<i aria-hidden="true">S</i><span>Steven</span>';

  var CTL = "a,button,input,select,textarea,[role=button],[role=tab],[onclick]";
  function place(c) {
    a.style.top = a.style.bottom = a.style.left = a.style.right = "";
    var v = c.indexOf("top") === 0 ? "top" : "bottom", h = c.indexOf("right") > 0 ? "right" : "left";
    a.style[v] = "max(10px, env(safe-area-inset-" + v + "))";
    a.style[h] = "max(10px, env(safe-area-inset-" + h + "))";
  }
  function hits() {
    var r = a.getBoundingClientRect(), pad = 6, n = 0;
    var els = document.querySelectorAll(CTL);
    for (var i = 0; i < els.length; i++) {
      var e = els[i]; if (e === a || a.contains(e)) continue;
      var b = e.getBoundingClientRect(); if (!b.width || !b.height) continue;
      if (b.left < r.right + pad && b.right > r.left - pad && b.top < r.bottom + pad && b.bottom > r.top - pad) {
        var cs = getComputedStyle(e); if (cs.visibility === "hidden" || +cs.opacity === 0) continue;
        n++;
      }
    }
    return n;
  }
  function choose() {
    a.classList.remove("mini");
    for (var k = 0; k < 2; k++) {
      var best = null, bestN = 1e9;
      for (var i = 0; i < corners.length; i++) {
        place(corners[i]); var n = hits();
        if (n === 0) return;
        if (n < bestN) { bestN = n; best = corners[i]; }
      }
      if (k === 0) { a.classList.add("mini"); } else { place(best); }
    }
  }
  var t; function later() { clearTimeout(t); t = setTimeout(choose, 250); }
  function add() {
    document.body.appendChild(a); choose();
    setTimeout(choose, 1200);                  // after SPAs render
    addEventListener("resize", later);
  }
  document.body ? add() : document.addEventListener("DOMContentLoaded", add);
})();
