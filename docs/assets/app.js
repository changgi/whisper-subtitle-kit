/* whisper-subtitle-kit docs — 자막 스튜디오
   demo.json(실제 포맷 모듈 출력)을 읽어 재생·포맷 전환·복사/내려받기를 제공한다. */

(function () {
  "use strict";

  var MIME = { srt: "application/x-subrip", vtt: "text/vtt", md: "text/markdown", html: "text/html" };
  var state = { data: null, format: "srt", t: 0, playing: false, raf: 0, last: 0, idx: -1 };

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = text;
    return n;
  }

  function hhmmss(sec) {
    var s = Math.max(0, Math.floor(sec));
    var h = Math.floor(s / 3600);
    var m = Math.floor((s % 3600) / 60);
    var r = s % 60;
    function p(n) { return (n < 10 ? "0" : "") + n; }
    return p(h) + ":" + p(m) + ":" + p(r);
  }

  function formatText(fmt) {
    var f = state.data.formats;
    if (fmt === "html") return f.html_preview + "\n…";
    return f[fmt] || "";
  }

  function renderCues() {
    var host = document.getElementById("cuelist");
    if (!host || !state.data) return;
    host.textContent = "";
    state.data.segments.forEach(function (s, i) {
      var li = el("li");
      var b = el("button");
      b.type = "button";
      b.setAttribute("aria-current", String(state.idx === i));
      b.appendChild(el("time", "", hhmmss(s.start)));
      b.appendChild(el("span", "", s.text));
      b.addEventListener("click", function () {
        seek(s.start + 0.01);
      });
      li.appendChild(b);
      host.appendChild(li);
    });
  }

  function renderOutput() {
    var out = document.getElementById("out");
    var name = document.getElementById("outname");
    if (!out || !state.data) return;
    out.textContent = formatText(state.format);
    if (name) {
      name.textContent = "lecture-ai-records-01." + (state.format === "html" ? "html" : state.format);
    }
    Array.prototype.forEach.call(document.querySelectorAll(".tab"), function (t) {
      t.setAttribute("aria-selected", String(t.dataset.fmt === state.format));
    });
  }

  function updateClock() {
    var clock = document.getElementById("clock");
    var bar = document.getElementById("bar");
    var total = state.data.segments.length
      ? state.data.segments[state.data.segments.length - 1].end
      : 1;
    if (clock) clock.textContent = hhmmss(state.t) + " / " + hhmmss(total);
    if (bar) bar.style.width = Math.min(100, (state.t / total) * 100) + "%";
  }

  function syncIndex() {
    if (!state.data) return;
    var segs = state.data.segments;
    var idx = -1;
    for (var i = 0; i < segs.length; i++) {
      if (state.t >= segs[i].start && state.t < segs[i].end) { idx = i; break; }
    }
    if (idx !== state.idx) {
      state.idx = idx;
      Array.prototype.forEach.call(document.querySelectorAll("#cuelist button"), function (b, i) {
        b.setAttribute("aria-current", String(i === idx));
        if (i === idx) {
          var host = document.getElementById("cuelist");
          if (host && b.offsetTop < host.scrollTop) host.scrollTop = b.offsetTop - 8;
          else if (host && b.offsetTop + b.offsetHeight > host.scrollTop + host.clientHeight) {
            host.scrollTop = b.offsetTop + b.offsetHeight - host.clientHeight + 8;
          }
        }
      });
    }
  }

  function tick(now) {
    if (!state.playing) return;
    var dt = state.last ? (now - state.last) / 1000 : 0;
    state.last = now;
    state.t += dt;
    var total = state.data.segments[state.data.segments.length - 1].end;
    if (state.t >= total) {
      state.t = total;
      stop();
    }
    updateClock();
    syncIndex();
    state.raf = requestAnimationFrame(tick);
  }

  function play() {
    if (!state.data) return;
    state.playing = true;
    state.last = 0;
    var btn = document.getElementById("play");
    if (btn) btn.setAttribute("aria-label", "일시정지"), btn.innerHTML = pauseIcon();
    state.raf = requestAnimationFrame(tick);
  }

  function stop() {
    state.playing = false;
    state.last = 0;
    cancelAnimationFrame(state.raf);
    var btn = document.getElementById("play");
    if (btn) btn.setAttribute("aria-label", "재생"), btn.innerHTML = playIcon();
  }

  function seek(t) {
    state.t = Math.max(0, t);
    updateClock();
    syncIndex();
  }

  function playIcon() {
    return '<svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>';
  }

  function pauseIcon() {
    return '<svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M7 5h4v14H7zM13 5h4v14h-4z"/></svg>';
  }

  function copy() {
    var text = formatText(state.format);
    navigator.clipboard.writeText(text).then(function () {
      var out = document.getElementById("out");
      if (!out) return;
      out.style.borderColor = "var(--lime)";
      setTimeout(function () { out.style.borderColor = ""; }, 700);
    });
  }

  function download() {
    var ext = state.format === "html" ? "html" : state.format;
    var body = state.format === "html" ? state.data.formats.html_preview : formatText(state.format);
    var blob = new Blob([body], { type: MIME[ext] || "text/plain" });
    var a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "lecture-ai-records-01." + ext;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
  }

  function renderQA() {
    var host = document.getElementById("qa");
    var m = state.data.metrics;
    if (!host || !m) return;
    var rows = [
      { label: "자막 수", value: m.count, unit: "개", ok: true },
      { label: "총 길이", value: m.duration, unit: "초", ok: true },
      { label: "초당 글자(CPS)", value: m.cps_max, unit: "최대", ok: m.cps_max <= 20 },
      { label: "한 줄 최대", value: m.chars_max, unit: "자", ok: m.chars_max <= 42 },
    ];
    host.textContent = "";
    rows.forEach(function (r) {
      var card = el("div", "qa__card" + (r.ok ? " pass" : ""));
      card.appendChild(el("dt", "", r.label));
      var dd = el("dd");
      dd.appendChild(document.createTextNode(String(r.value)));
      dd.appendChild(el("small", "", r.unit));
      card.appendChild(dd);
      host.appendChild(card);
    });
    var foot = document.getElementById("qafoot");
    if (foot) {
      foot.textContent = "CPS " + m.cps_avg + " 평균 · 한 줄 평균 " + m.chars_avg + "자 · " +
        "간격 최소 " + m.gap_min + "초 · 20자/초 초과 " + m.over_20_chars_per_sec + "건 · " +
        "42자 초과 " + m.over_42_chars + "건";
    }
  }

  function renderMeta() {
    var title = document.getElementById("doctitle");
    var badge = document.getElementById("badge");
    if (title && state.data) title.textContent = state.data.meta.source;
    if (badge && state.data) {
      badge.textContent = "실측 " + state.data.metrics.count + "자막 · " + state.data.meta.language;
      badge.classList.add("is-live");
    }
  }

  function boot(data) {
    state.data = data;
    renderMeta();
    renderCues();
    renderOutput();
    renderQA();
    updateClock();
  }

  function fail() {
    var out = document.getElementById("out");
    if (out) {
      out.textContent = "데모 데이터를 불러오지 못했습니다. docs/data/demo.json 이 필요합니다 —\n" +
        "저장소에서 python3 scripts/build_demo_data.py 로 다시 만들 수 있습니다.";
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    var y = document.getElementById("year");
    if (y) y.textContent = String(new Date().getFullYear());

    var playBtn = document.getElementById("play");
    if (playBtn) {
      playBtn.innerHTML = playIcon();
      playBtn.addEventListener("click", function () {
        if (state.playing) stop();
        else play();
      });
    }

    Array.prototype.forEach.call(document.querySelectorAll(".tab"), function (t) {
      t.addEventListener("click", function () {
        state.format = t.dataset.fmt;
        renderOutput();
      });
    });

    var cp = document.getElementById("copy");
    if (cp) cp.addEventListener("click", copy);
    var dl = document.getElementById("download");
    if (dl) dl.addEventListener("click", download);

    fetch("data/demo.json", { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(boot)
      .catch(fail);
  });
})();
