#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SHOTLAB SEO static generator.

Reads RECIPES / RECIPE_META / MODELS from index.html (single source of truth),
mirrors the JavaScript model-prompt converters in Python, and generates:

  recipes/{id}.html            100 individual SEO landing pages
  recipes/index.html           directory of all techniques
  guides/models-2026.html      2026 AI video model comparison guide
  assets/seo.css               shared deep-dark cinematic stylesheet
  posters/{id}.jpg             video poster frames (ffmpeg)
  sitemap.xml / robots.txt

Re-run after adding or editing recipes in index.html:
    python3 build_seo.py
"""
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from html import escape as esc
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASE = "https://handonghyeok966-eng.github.io/ai-video-recipes"
LASTMOD = "2026-12-23"
SITE_NAME = "SHOTLAB"

# ---------------------------------------------------------------------------
# 1. Minimal JavaScript object-literal parser (RECIPES / MODELS in index.html)
# ---------------------------------------------------------------------------


class JSLiteral:
    def __init__(self, src, pos=0):
        self.s = src
        self.i = pos
        self.n = len(src)

    def ws(self):
        while self.i < self.n:
            c = self.s[self.i]
            if c in " \t\r\n":
                self.i += 1
            elif self.s.startswith("//", self.i):
                j = self.s.find("\n", self.i)
                self.i = self.n if j < 0 else j + 1
            elif self.s.startswith("/*", self.i):
                j = self.s.find("*/", self.i)
                self.i = self.n if j < 0 else j + 2
            else:
                break

    def parse_value(self):
        self.ws()
        c = self.s[self.i]
        if c == "{":
            return self.parse_object()
        if c == "[":
            return self.parse_array()
        if c in "'\"":
            return self.parse_string()
        m = re.match(r"-?\d+(?:\.\d+)?", self.s[self.i:])
        if m:
            self.i += m.end()
            return float(m.group(0)) if "." in m.group(0) else int(m.group(0))
        m = re.match(r"[A-Za-z_$][A-Za-z0-9_$]*", self.s[self.i:])
        if m:
            self.i += m.end()
            word = m.group(0)
            if word == "true":
                return True
            if word == "false":
                return False
            if word in ("null", "undefined"):
                return None
            return word
        raise ValueError(f"Unsupported literal at {self.i}: {self.s[self.i:self.i+30]!r}")

    def parse_string(self):
        quote = self.s[self.i]
        self.i += 1
        out = []
        while self.i < self.n:
            c = self.s[self.i]
            if c == "\\":
                self.i += 1
                e = self.s[self.i]
                if e == "n":
                    out.append("\n")
                elif e == "t":
                    out.append("\t")
                elif e == "r":
                    out.append("\r")
                elif e == "u":
                    out.append(chr(int(self.s[self.i + 1:self.i + 5], 16)))
                    self.i += 4
                elif e == "x":
                    out.append(chr(int(self.s[self.i + 1:self.i + 3], 16)))
                    self.i += 2
                else:
                    out.append(e)
                self.i += 1
            elif c == quote:
                self.i += 1
                return "".join(out)
            else:
                out.append(c)
                self.i += 1
        raise ValueError("Unterminated string literal")

    def parse_array(self):
        self.i += 1  # [
        arr = []
        while True:
            self.ws()
            if self.s[self.i] == "]":
                self.i += 1
                return arr
            arr.append(self.parse_value())
            self.ws()
            if self.s[self.i] == ",":
                self.i += 1
            elif self.s[self.i] == "]":
                self.i += 1
                return arr
            else:
                raise ValueError(f"Expected , or ] at {self.i}")

    def parse_object(self):
        self.i += 1  # {
        obj = {}
        while True:
            self.ws()
            if self.s[self.i] == "}":
                self.i += 1
                return obj
            c = self.s[self.i]
            if c in "'\"":
                key = self.parse_string()
            else:
                m = re.match(r"[A-Za-z_$][A-Za-z0-9_$]*", self.s[self.i:])
                if not m:
                    raise ValueError(f"Bad key at {self.i}: {self.s[self.i:self.i+30]!r}")
                key = m.group(0)
                self.i += m.end()
            self.ws()
            if self.s[self.i] != ":":
                raise ValueError(f"Expected : at {self.i}")
            self.i += 1
            obj[key] = self.parse_value()
            self.ws()
            if self.s[self.i] == ",":
                self.i += 1
            elif self.s[self.i] == "}":
                self.i += 1
                return obj
            else:
                raise ValueError(f"Expected , or }} at {self.i}")


def extract_js_literal(html, name):
    m = re.search(r"const\s+" + re.escape(name) + r"\s*=\s*([\[{])", html)
    if not m:
        raise ValueError(f"{name} not found in index.html")
    return JSLiteral(html, m.start(1)).parse_value()


# ---------------------------------------------------------------------------
# 2. Data loading (RECIPES + RECIPE_META + MODELS from index.html)
# ---------------------------------------------------------------------------


def load_data():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    recipes = extract_js_literal(html, "RECIPES")
    models = extract_js_literal(html, "MODELS")
    affiliate = extract_js_literal(html, "AFFILIATE_LINKS")
    packs = extract_js_literal(html, "PACKS")
    anchor = "const RECIPE_META = "
    if anchor not in html:
        raise ValueError("RECIPE_META not found in index.html")
    pos = html.index(anchor) + len(anchor)
    meta, _ = json.JSONDecoder().raw_decode(html, pos)
    for r in recipes:
        rid = (r.get("mp4") or "").replace(".mp4", "")
        r["id"] = rid
        m2 = meta.get(rid, {})
        for k, v in m2.items():
            r[k] = v
    missing = [r["id"] for r in recipes if not meta.get(r["id"])]
    if missing:
        raise ValueError(f"RECIPE_META missing for: {missing}")
    return recipes, models, affiliate, packs


# ---------------------------------------------------------------------------
# 3-b. Monetization helpers (affiliate slots + niche prompt packs)
# ---------------------------------------------------------------------------

TOOL_PATTERNS = [
    ("veo", r"veo"),
    ("kling", r"kling"),
    ("runway", r"runway|act-two"),
    ("seedance", r"seedance|dreamina"),
    ("hailuo", r"hailuo"),
    ("wan", r"wan\s*3"),
    ("comfy", r"wan\s*2|comfyui"),
]

MODEL_AFFILIATE_PATTERNS = [
    (r"^Veo", "veo"),
    (r"^Kling", "kling"),
    (r"^Seedance", "seedance"),
    (r"^Runway", "runway"),
    (r"^Wan\s*3", "wan"),
    (r"^Wan\s*2", "comfy"),
    (r"^Hailuo", "hailuo"),
]


def recommended_tool_key(r, affiliate):
    feat = r.get("feature", "")
    best, best_idx = None, len(feat) + 1
    for key, pat in TOOL_PATTERNS:
        m = re.search(pat, feat, re.I)
        if m and key in affiliate and m.start() < best_idx:
            best, best_idx = key, m.start()
    return best or "runway"


def model_tool_key(name, affiliate):
    for pat, key in MODEL_AFFILIATE_PATTERNS:
        if re.search(pat, name or "") and key in affiliate:
            return key
    return None


def affiliate_cta_html(key, affiliate, id_prefix="cta"):
    cfg = affiliate.get(key) or affiliate["runway"]
    sub = "제휴 링크 · 새 창에서 열림" if cfg.get("affiliate") else "공식 사이트로 이동 · 새 창에서 열림"
    active = "true" if cfg.get("affiliate") else "false"
    return (
        f'<a class="cta-affiliate" id="{id_prefix}" href="{esc(cfg["url"])}" target="_blank" '
        f'rel="sponsored noopener noreferrer" data-affiliate-slot="{esc(cfg["slot"])}" data-affiliate-active="{active}">'
        f'<span class="cta-affiliate-main"><span class="cta-affiliate-label">이 기법 바로 만들기</span>'
        f'<span class="cta-affiliate-tool" id="{id_prefix}-tool">{esc(cfg["model"])} · {esc(cfg["tool"])}</span>'
        f'<span class="cta-affiliate-arrow">→</span></span>'
        f'<span class="cta-affiliate-sub" id="{id_prefix}-sub">{esc(sub)}</span></a>'
    )


# ---------------------------------------------------------------------------
# 3. Model prompt converters (mirror of index.html JS)
# ---------------------------------------------------------------------------

MODEL_TABS = [
    {"id": "base", "label": "기본", "tip": "기존 T2V/I2V 프롬프트예요. 모델 탭을 누르면 각 모델 전용 문법으로 즉시 변환됩니다."},
    {"id": "veo", "label": "Veo 3.1", "tip": "자연스러운 영문 문장 + 카메라 무빙 + 끝에 Audio: 로 환경음·효과음·대사를 적으면 네이티브 오디오가 동기화돼요."},
    {"id": "kling", "label": "Kling 3.0", "tip": "Start with [시작 프레임/피사체], then [카메라 움직임] to reveal [끝 프레임/변화] 구조가 공식 권장형이에요."},
    {"id": "runway", "label": "Runway Gen-4.5", "tip": "간결한 영화 용어로 무빙을 못 박고 locked-off / progressive reveal로 제어 범위를 명확히 지정하세요."},
    {"id": "seedance", "label": "Seedance 2.5", "tip": "0-3s: 타임라인 + (배경음악) + <효과음> + {대사·내레이션} 마크업을 그대로 붙여 넣으면 돼요."},
    {"id": "hailuo", "label": "Hailuo", "tip": "[Push in], [Pan left] 같은 대괄호 카메라 명령어를 맨 앞에 두면 Hailuo가 무빙을 정확히 따라가요."},
]


def cap_first(s):
    return s[:1].upper() + s[1:] if s else s


def trim_period(s):
    return re.sub(r"\.+$", "", str(s or "").strip())


def to_i2v_prompt(r):
    first = (r.get("prompt") or "").split(",")[0].strip()
    first = re.sub(r"\.$", "", first).lower()
    return (
        f"The camera performs a {first} while keeping the subject appearance, "
        "lighting, and background consistent with the first frame."
    )


def build_ctx(r):
    return {
        "id": r.get("id", "custom"),
        "prompt": trim_period(r.get("prompt")) + ".",
        "move": r.get("move") or "a smooth controlled camera move",
        "lightText": " + ".join(r.get("light") or []) or "cinematic lighting",
        "lensText": " + ".join(r.get("lens") or []) or "cinematic lens",
        "audio": r.get("audio") or "soft ambient room tone, subtle cinematic atmosphere",
        "bgm": r.get("bgm") or "minimal ambient music",
        "sfx": r.get("sfx") or "subtle whoosh and room tone",
        "start": r.get("start") or "the opening frame with the subject clearly placed",
        "reveal": r.get("reveal") or "the final frame with the camera move completed",
        "hailuo": r.get("hailuo") or "Static",
        "lockedOff": bool(r.get("lockedOff")),
        "line": r.get("line") or "",
        "ratio": r.get("ratio") or "",
    }


def convert_prompt(model, ctx):
    if model == "veo":
        p = f"{ctx['prompt']} Audio: {ctx['audio']}."
        if ctx["ratio"] == "9:16":
            p += " Shot in 9:16 vertical framing."
        return p
    if model == "kling":
        return f"Start with {ctx['start']}, then {ctx['move']} to reveal {ctx['reveal']}."
    if model == "runway":
        ctrl = ("Locked-off axis with progressive reveal" if ctx["lockedOff"]
                else "Progressive reveal with precise camera control")
        return f"{ctx['prompt']} Camera: {ctx['move']}. {ctrl}, single controlled take, no cuts."
    if model == "seedance":
        line = ctx["line"] or "무대사 (내레이션 생략 가능)"
        return (
            f"0-3s: {ctx['prompt']}\n"
            "3-5s: Slow settle on the final frame, motion eases to a stop.\n"
            f"({ctx['bgm']})\n"
            f"<{ctx['sfx']}>\n"
            f"{{{line}}}"
        )
    if model == "hailuo":
        return f"[{ctx['hailuo']}] {ctx['prompt']} {cap_first(ctx['move'])}."
    return ctx["prompt"]


def all_prompts(r):
    ctx = build_ctx(r)
    out = {"base": {"t2v": r["prompt"], "i2v": to_i2v_prompt(r)}}
    for t in MODEL_TABS:
        if t["id"] != "base":
            out[t["id"]] = convert_prompt(t["id"], ctx)
    return out


def ratio_label(r):
    if r.get("ratio") == "9:16":
        return "9:16 쇼츠"
    if r.get("ratio") == "16:9":
        return "16:9"
    return "16:9·9:16 공통"


def tags_html(r):
    parts = [
        f'<span class="dp-tag ratio{" vertical" if r.get("ratio") == "9:16" else ""}">{esc(ratio_label(r))}</span>'
    ]
    for x in r.get("light", []):
        parts.append(f'<span class="dp-tag">💡 {esc(x)}</span>')
    for x in r.get("lens", []):
        parts.append(f'<span class="dp-tag">🔭 {esc(x)}</span>')
    if r.get("mood"):
        parts.append(f'<span class="dp-tag">🎭 {esc(r["mood"])}</span>')
    return "".join(parts)


def related_recipes(r, recipes, n=4):
    def score(o):
        s = 0
        if o.get("cat") == r.get("cat"):
            s += 2
        if o.get("mood") == r.get("mood"):
            s += 2
        s += len(set(o.get("light", [])) & set(r.get("light", [])))
        s += len(set(o.get("lens", [])) & set(r.get("lens", [])))
        if o.get("ratio") == r.get("ratio"):
            s += 0.5
        return s

    others = [o for o in recipes if o["id"] != r["id"]]
    others.sort(key=lambda o: (-score(o), recipes.index(o)))
    return others[:n]


# ---------------------------------------------------------------------------
# 4. Shared stylesheet
# ---------------------------------------------------------------------------

SEO_CSS = r"""
:root {
  --bg: #08090c; --bg-elev: #0e1015; --surface: #12151c; --surface-hover: #171b24;
  --surface-2: #1c212c; --line: rgba(255,255,255,.08); --line-strong: rgba(255,255,255,.16);
  --text: #f5f6f8; --text-sub: #a1a8b8; --text-mute: #6b7280;
  --amber: #f59e0b; --amber-bright: #fbbf24; --amber-soft: rgba(245,158,11,.13);
  --cyan: #38bdf8; --cyan-soft: rgba(56,189,248,.12);
  --green: #34d399; --green-soft: rgba(52,211,153,.12);
  --radius: 14px; --max-w: 1200px;
}
* { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
html { background: var(--bg); color: var(--text); scroll-behavior: smooth; }
body {
  margin: 0; min-height: 100vh; background: var(--bg); color: var(--text);
  font-family: 'Pretendard', -apple-system, BlinkMacSystemFont, sans-serif;
  line-height: 1.55; -webkit-font-smoothing: antialiased; overflow-x: hidden;
}
a { color: inherit; }
.mono { font-family: 'JetBrains Mono', ui-monospace, monospace; }
button { font-family: inherit; }

/* Nav */
.seo-nav {
  position: sticky; top: 0; z-index: 50; height: 58px;
  background: rgba(8,9,12,.86); backdrop-filter: blur(18px) saturate(160%);
  border-bottom: 1px solid var(--line);
}
.seo-nav-inner {
  max-width: var(--max-w); height: 100%; margin: 0 auto; padding: 0 20px;
  display: flex; align-items: center; justify-content: space-between; gap: 14px;
}
.brand { display: flex; align-items: center; gap: 9px; text-decoration: none; font-weight: 700; flex-shrink: 0; }
.brand-mark {
  width: 27px; height: 27px; border-radius: 8px; display: grid; place-items: center;
  background: linear-gradient(135deg, #f59e0b, #ea580c); color: #08090c; font-size: 11px;
  box-shadow: 0 0 18px rgba(245,158,11,.35);
}
.brand-name { font-family: 'Space Grotesk', 'Pretendard', sans-serif; font-size: 15.5px; letter-spacing: .04em; }
.brand-tag {
  font-family: 'JetBrains Mono', monospace; font-size: 10px; color: var(--text-mute);
  border: 1px solid var(--line); border-radius: 5px; padding: 2px 6px;
}
.seo-nav-links { display: flex; align-items: center; gap: 4px; overflow-x: auto; scrollbar-width: none; }
.seo-nav-links::-webkit-scrollbar { display: none; }
.seo-nav-links a {
  text-decoration: none; color: var(--text-sub); font-size: 12.5px; font-weight: 500;
  padding: 7px 10px; border-radius: 8px; white-space: nowrap;
}
.seo-nav-links a:hover, .seo-nav-links a.cur { color: var(--text); background: rgba(255,255,255,.05); }

.seo-main { max-width: var(--max-w); margin: 0 auto; padding: 18px 20px 60px; }
.crumb {
  display: flex; flex-wrap: wrap; gap: 8px; align-items: center;
  font-size: 12px; color: var(--text-mute); margin-bottom: 14px;
}
.crumb a { color: var(--text-sub); text-decoration: none; }
.crumb a:hover { color: var(--amber-bright); }
.crumb span.sep { opacity: .5; }

/* Hero */
.seo-hero {
  display: grid; grid-template-columns: 1.1fr .9fr; gap: 22px;
  background: var(--surface); border: 1px solid var(--line); border-radius: 18px;
  padding: 16px; margin-bottom: 18px;
}
@media (max-width: 860px) { .seo-hero { grid-template-columns: 1fr; } }
.seo-media { border-radius: 12px; overflow: hidden; background: #050608; border: 1px solid var(--line); aspect-ratio: 16/9; }
.seo-media video { width: 100%; height: 100%; object-fit: cover; display: block; }
.seo-hero-info { padding: 8px 8px 6px 4px; display: flex; flex-direction: column; gap: 10px; }
.shot-cat { align-self: flex-start; font-size: 11px; font-weight: 600; color: var(--text-sub); background: rgba(255,255,255,.06); padding: 3px 8px; border-radius: 6px; }
.seo-hero h1 { margin: 0; font-size: clamp(24px, 3.2vw, 34px); font-weight: 700; letter-spacing: -.025em; line-height: 1.18; }
.seo-en { font-family: 'JetBrains Mono', monospace; font-size: 11px; color: var(--amber-bright); letter-spacing: .04em; margin-top: -4px; }
.tags { display: flex; flex-wrap: wrap; gap: 5px; }
.dp-tag {
  font-size: 11px; padding: 3px 8px; border-radius: 6px;
  background: rgba(255,255,255,.05); border: 1px solid var(--line); color: var(--text-sub); white-space: nowrap;
}
.dp-tag.ratio { color: var(--cyan); border-color: rgba(56,189,248,.3); background: var(--cyan-soft); }
.dp-tag.ratio.vertical { color: var(--amber-bright); border-color: rgba(245,158,11,.35); background: var(--amber-soft); }
.seo-hero-info p { margin: 0; color: #cbd2df; font-size: 14px; }
.hero-acts { display: flex; flex-wrap: wrap; gap: 8px; margin-top: auto; }
.btn-primary, .btn-secondary {
  display: inline-flex; align-items: center; justify-content: center; gap: 6px;
  height: 38px; padding: 0 15px; border-radius: 9px; font-size: 13px; font-weight: 700;
  text-decoration: none; cursor: pointer; border: 1px solid transparent;
}
.btn-primary { background: var(--amber); color: #08090c; }
.btn-primary:hover { filter: brightness(1.08); }
.btn-secondary { border-color: var(--line-strong); background: var(--surface-2); color: var(--text); font-weight: 600; }
.btn-secondary:hover { border-color: var(--amber); color: var(--amber-bright); }

/* Layout */
.seo-grid { display: grid; grid-template-columns: 1.25fr .75fr; gap: 18px; align-items: start; }
@media (max-width: 920px) { .seo-grid { grid-template-columns: 1fr; } }
.seo-col { display: flex; flex-direction: column; gap: 16px; min-width: 0; }
.seo-card {
  background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius);
  padding: 18px;
}
.seo-card h2 {
  margin: 0 0 10px; font-size: 15px; font-weight: 700; letter-spacing: -.01em;
  display: flex; align-items: center; gap: 8px;
}
.seo-card h2::before { content: ''; width: 4px; height: 14px; border-radius: 2px; background: var(--amber); }
.seo-card p { margin: 0; color: #cbd2df; font-size: 13.5px; }
.seo-card .muted { color: var(--text-sub); font-size: 12.5px; }
.tip-card { background: var(--amber-soft); border-color: rgba(245,158,11,.3); }
.tip-card p { color: #fde68a; }

/* Prompt tabs */
.mode-row { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 10px; }
.mode-toggle { display: inline-flex; border: 1px solid var(--line-strong); background: var(--bg-elev); border-radius: 8px; padding: 3px; gap: 3px; }
.mode-btn {
  border: none; background: transparent; color: var(--text-sub);
  font-family: 'JetBrains Mono', monospace; font-size: 11.5px; font-weight: 600;
  padding: 5px 12px; border-radius: 6px; cursor: pointer;
}
.mode-btn.active { background: var(--amber); color: #08090c; }
.model-tabs { display: flex; gap: 5px; overflow-x: auto; scrollbar-width: none; padding-bottom: 3px; margin-bottom: 10px; }
.model-tabs::-webkit-scrollbar { display: none; }
.model-tab {
  flex-shrink: 0; height: 31px; padding: 0 12px; border-radius: 8px;
  border: 1px solid var(--line); background: var(--bg-elev); color: var(--text-sub);
  font-family: 'JetBrains Mono', monospace; font-size: 11px; font-weight: 600; cursor: pointer; white-space: nowrap;
}
.model-tab:hover { border-color: var(--line-strong); color: var(--text); }
.model-tab.active { background: var(--amber); border-color: var(--amber); color: #08090c; }
.prompt-box {
  margin: 0; background: #07080b; border: 1px solid var(--line-strong); border-radius: 11px;
  padding: 14px 15px; font-family: 'JetBrains Mono', monospace; font-size: 12.5px;
  line-height: 1.65; color: #f8fafc; white-space: pre-wrap; word-break: break-word;
  min-height: 100px;
}
.model-tip { margin-top: 8px; font-size: 12px; color: var(--text-sub); display: flex; gap: 7px; align-items: flex-start; line-height: 1.5; }
.model-tip b { color: var(--amber-bright); font-family: 'JetBrains Mono', monospace; font-size: 10.5px; flex-shrink: 0; padding-top: 1px; }
.prompt-acts { display: flex; gap: 8px; margin-top: 12px; }
.prompt-acts .btn-primary { flex: 1; }

/* Related */
.rel-list { display: flex; flex-direction: column; gap: 8px; }
.rel-item {
  display: grid; grid-template-columns: 104px 1fr; gap: 10px; align-items: center;
  text-decoration: none; background: var(--bg-elev); border: 1px solid var(--line);
  border-radius: 10px; padding: 7px; transition: border-color .14s, background .14s;
}
.rel-item:hover { border-color: var(--amber); background: var(--surface-hover); }
.rel-thumb { aspect-ratio: 16/9; border-radius: 6px; overflow: hidden; background: #050608; }
.rel-thumb img { width: 100%; height: 100%; object-fit: cover; display: block; }
.rel-item strong { display: block; font-size: 13px; color: var(--text); }
.rel-item span { font-size: 10.5px; color: var(--text-mute); font-family: 'JetBrains Mono', monospace; }
.link-list { display: flex; flex-direction: column; gap: 8px; }
.link-list a {
  display: flex; justify-content: space-between; align-items: center; gap: 8px;
  text-decoration: none; font-size: 12.5px; color: var(--amber-bright);
  border: 1px dashed rgba(245,158,11,.4); border-radius: 9px; padding: 9px 11px;
}
.link-list a:hover { background: var(--amber-soft); border-style: solid; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; }
.chip {
  display: inline-flex; align-items: center; height: 28px; padding: 0 10px; border-radius: 99px;
  border: 1px solid var(--line); background: transparent; color: var(--text-sub);
  font-size: 11.5px; text-decoration: none;
}
.chip:hover { border-color: var(--amber); color: var(--amber-bright); }
.chip.cur { background: var(--amber); border-color: var(--amber); color: #08090c; font-weight: 700; }

/* Directory & guide */
.dir-head { margin: 6px 0 18px; }
.dir-head h1 { margin: 0 0 8px; font-size: clamp(24px, 3.4vw, 34px); letter-spacing: -.025em; }
.dir-head p { margin: 0 0 12px; color: var(--text-sub); font-size: 14px; max-width: 760px; }
.dir-sec { margin-bottom: 26px; }
.dir-sec h2 { font-size: 19px; margin: 0 0 4px; display: flex; align-items: baseline; gap: 10px; }
.dir-sec h2 small { font-family: 'JetBrains Mono', monospace; font-size: 11px; color: var(--text-mute); font-weight: 500; }
.dir-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; margin-top: 12px; }
@media (max-width: 980px) { .dir-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 620px) { .dir-grid { grid-template-columns: 1fr; } }
.dir-card {
  display: flex; flex-direction: column; text-decoration: none; background: var(--surface);
  border: 1px solid var(--line); border-radius: var(--radius); overflow: hidden;
  transition: transform .16s, border-color .16s, box-shadow .16s;
}
.dir-card:hover { transform: translateY(-2px); border-color: rgba(245,158,11,.55); box-shadow: 0 16px 36px rgba(0,0,0,.45); }
.dir-thumb { aspect-ratio: 16/9; background: #050608; overflow: hidden; border-bottom: 1px solid var(--line); position: relative; }
.dir-thumb img { width: 100%; height: 100%; object-fit: cover; display: block; }
.dir-thumb .badge { position: absolute; top: 8px; left: 8px; font-family: 'JetBrains Mono', monospace; font-size: 9.5px; font-weight: 700; padding: 2px 7px; border-radius: 5px; background: rgba(8,9,12,.78); color: var(--amber-bright); border: 1px solid rgba(245,158,11,.42); }
.dir-body { padding: 12px 13px 13px; display: flex; flex-direction: column; gap: 6px; flex: 1; }
.dir-body h3 { margin: 0; font-size: 15px; }
.dir-body .en { font-family: 'JetBrains Mono', monospace; font-size: 10px; color: var(--text-mute); }
.dir-body p { margin: 0; font-size: 12.5px; color: #c8cfdc; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.dir-body .more { margin-top: auto; padding-top: 8px; font-size: 11.5px; color: var(--amber-bright); }
.table-wrap { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); overflow-x: auto; margin-bottom: 18px; }
table.cmp { width: 100%; border-collapse: collapse; min-width: 900px; font-size: 13px; }
table.cmp th {
  text-align: left; padding: 12px 14px; font-family: 'JetBrains Mono', monospace;
  font-size: 11px; font-weight: 600; letter-spacing: .04em; color: var(--text-mute);
  background: rgba(255,255,255,.02); border-bottom: 1px solid var(--line); white-space: nowrap;
}
table.cmp td { padding: 13px 14px; border-bottom: 1px solid var(--line); color: #d6dce8; vertical-align: top; }
table.cmp tr:last-child td { border-bottom: none; }
table.cmp td strong { color: var(--text); }
.m-badge { display: inline-block; font-size: 10.5px; font-weight: 600; padding: 2px 7px; border-radius: 5px; background: var(--amber-soft); color: var(--amber-bright); white-space: nowrap; }
.m-badge.ok { background: var(--green-soft); color: var(--green); }
.m-badge.warn { background: rgba(244,63,94,.14); color: #f43f5e; }
.guide-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; margin-bottom: 18px; }
@media (max-width: 780px) { .guide-grid { grid-template-columns: 1fr; } }
.grammar-sample { margin: 0; background: #07080b; border: 1px solid var(--line); border-radius: 9px; padding: 10px 11px; font-family: 'JetBrains Mono', monospace; font-size: 11px; color: #e2e8f0; white-space: pre-wrap; word-break: break-word; line-height: 1.6; }

/* Affiliate / tool CTA (6순위 수익화 동선) */
.cta-affiliate {
  display: flex; flex-direction: column; gap: 3px;
  padding: 11px 13px; border-radius: 11px; text-decoration: none;
  background: linear-gradient(135deg, rgba(245,158,11,.18), rgba(234,88,12,.1));
  border: 1px solid rgba(245,158,11,.55); color: var(--text); transition: all .15s;
}
.cta-affiliate:hover { border-color: var(--amber-bright); background: linear-gradient(135deg, rgba(245,158,11,.28), rgba(234,88,12,.16)); }
.cta-affiliate-main { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; font-size: 13.5px; font-weight: 700; }
.cta-affiliate-label { color: var(--amber-bright); }
.cta-affiliate-tool { color: var(--text); }
.cta-affiliate-arrow { margin-left: auto; color: var(--amber-bright); font-family: 'JetBrains Mono', monospace; }
.cta-affiliate-sub { font-size: 10.5px; color: var(--text-mute); }
.cta-affiliate-sm { padding: 9px 11px; margin-top: 10px; }
.cta-affiliate-sm .cta-affiliate-main { font-size: 12.5px; }
.prompt-acts + .cta-affiliate { margin-top: 10px; }
.btn-tool {
  display: inline-flex; align-items: center; gap: 4px; margin-top: 9px;
  padding: 6px 11px; border-radius: 8px; font-size: 11.5px; font-weight: 700;
  text-decoration: none; color: var(--amber-bright);
  border: 1px solid rgba(245,158,11,.5); background: var(--amber-soft);
}
.btn-tool:hover { background: var(--amber); color: #08090c; }
.affiliate-note { font-size: 11px; color: var(--text-mute); line-height: 1.6; }
.seo-affiliate-note { max-width: var(--max-w); margin: 10px auto 0; padding-top: 10px; border-top: 1px solid var(--line); }

.seo-footer { border-top: 1px solid var(--line); background: #06070a; padding: 22px 20px; }
.seo-footer-inner { max-width: var(--max-w); margin: 0 auto; display: flex; flex-wrap: wrap; gap: 12px; justify-content: space-between; font-size: 12px; color: var(--text-mute); }
.seo-footer a { color: var(--text-sub); text-decoration: none; margin-right: 12px; }
.seo-footer a:hover { color: var(--amber-bright); }

.toast {
  position: fixed; bottom: 24px; left: 50%; transform: translateX(-50%) translateY(16px);
  background: #f5f6f8; color: #08090c; padding: 9px 16px; border-radius: 99px;
  font-size: 13px; font-weight: 600; box-shadow: 0 12px 32px rgba(0,0,0,.45);
  opacity: 0; pointer-events: none; transition: all .2s ease; z-index: 200;
}
.toast.show { opacity: 1; transform: translateX(-50%) translateY(0); }
@media (max-width: 680px) {
  .brand-tag { display: none; }
  .seo-main { padding: 14px 14px 44px; }
  .seo-hero { padding: 12px; }
}
"""

# ---------------------------------------------------------------------------
# 5. HTML templates
# ---------------------------------------------------------------------------


def head_html(*, title, desc, canonical, og_image=None, og_type="article", extra_jsonld=None, depth="../"):
    og = f"""
<meta property="og:type" content="{esc(og_type)}">
<meta property="og:site_name" content="{SITE_NAME}">
<meta property="og:locale" content="ko_KR">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(canonical)}">"""
    if og_image:
        og += f"""
<meta property="og:image" content="{esc(og_image)}">
<meta property="og:image:width" content="640">
<meta property="og:image:height" content="360">"""
    tw = f"""
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(desc)}">"""
    if og_image:
        tw += f"""
<meta name="twitter:image" content="{esc(og_image)}">"""
    jsonld = ""
    if extra_jsonld:
        blob = json.dumps(extra_jsonld, ensure_ascii=False).replace("</", "<\\/")
        jsonld = f'\n<script type="application/ld+json">\n{blob}\n</script>'
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{esc(canonical)}">
{og.strip()}
{tw.strip()}
<meta name="theme-color" content="#08090c">
<link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;600;700&family=JetBrains+Mono:wght@400;500;600;700&display=swap">
<link rel="stylesheet" href="{depth}assets/seo.css">{jsonld}
</head>"""


def nav_html(kind):
    if kind == "guide":
        links = [
            ("../index.html", "레시피 라이브러리", False),
            ("../recipes/index.html", "전체 기법", False),
            ("models-2026.html", "모델 비교 가이드", True),
        ]
    elif kind == "recipes_index":
        links = [
            ("../index.html", "레시피 라이브러리", False),
            ("index.html", "전체 기법", True),
            ("../guides/models-2026.html", "모델 비교 가이드", False),
        ]
    else:  # recipe detail
        links = [
            ("../index.html", "레시피 라이브러리", False),
            ("index.html", "전체 기법", False),
            ("../guides/models-2026.html", "모델 비교 가이드", False),
        ]
    nav_parts = []
    for href, label, cur in links:
        cls = ' class="cur"' if cur else ''
        nav_parts.append(f'<a href="{href}"{cls}>{esc(label)}</a>')
    nav_a = "".join(nav_parts)
    return f"""<header class="seo-nav">
  <div class="seo-nav-inner">
    <a class="brand" href="../index.html">
      <span class="brand-mark" aria-hidden="true">▶</span>
      <span class="brand-name">SHOTLAB</span>
      <span class="brand-tag">2026.12</span>
    </a>
    <nav class="seo-nav-links" aria-label="사이트 메뉴">{nav_a}</nav>
  </div>
</header>"""


def footer_html(kind):
    if kind == "guide":
        links = [
            ("../index.html", "레시피 라이브러리"),
            ("../recipes/index.html", "전체 기법 100선"),
            ("../sitemap.xml", "사이트맵"),
        ]
    elif kind == "recipes_index":
        links = [
            ("../index.html", "레시피 라이브러리"),
            ("../guides/models-2026.html", "모델 비교 가이드"),
            ("../sitemap.xml", "사이트맵"),
        ]
    else:
        links = [
            ("../index.html", "레시피 라이브러리"),
            ("index.html", "전체 기법 100선"),
            ("../guides/models-2026.html", "모델 비교 가이드"),
            ("../sitemap.xml", "사이트맵"),
        ]
    a = "".join(f'<a href="{href}">{esc(label)}</a>' for href, label in links)
    note = (
        '<p class="affiliate-note seo-affiliate-note">'
        '<strong style="color:var(--text-sub);font-weight:600;">제휴 고지</strong> · '
        '외부 AI 영상 툴 링크(이 기법 바로 만들기 →)는 현재 각 서비스의 공식 사이트로 연결되며, '
        '제휴(어필리에이트) 프로그램 승인 후 제휴 링크로 전환될 수 있습니다. '
        '전환 시 버튼에 제휴 표시를 함께 안내합니다.</p>'
    )
    return f"""<footer class="seo-footer">
  <div class="seo-footer-inner">
    <span><strong style="color:var(--text);">SHOTLAB</strong> · AI 영상 연출 레시피 라이브러리 (2026.12)</span>
    <span>{a}</span>
  </div>
  {note}
</footer>"""


MODEL_KEYS = ["Veo 3.1", "Kling 3.0", "Runway", "Seedance 2.5", "Wan 3.0", "Wan 2.2", "Hailuo", "Act-Two", "ComfyUI"]


def recommended_models(r):
    feat = r.get("feature", "")
    return [m for m in MODEL_KEYS if m.lower() in feat.lower()]


def recipe_page(r, recipes, affiliate, packs):
    rid = r["id"]
    title = f"{r['title']} AI 영상 프롬프트 — {r['en']} | SHOTLAB"
    need_clean = r["need"].strip().strip('"').strip("'")
    desc = (
        f"{r['title']}({r['en']}) 연출법: {need_clean}. "
        f"조명 {', '.join(r.get('light', []))} · 렌즈 {', '.join(r.get('lens', []))} · 무드 {r.get('mood', '')} · {ratio_label(r)}. "
        "Veo 3.1·Kling 3.0·Runway Gen-4.5·Seedance 2.5·Hailuo 모델별 프롬프트와 실패 방지 팁, 실사 AI 클립 예시."
    )
    if len(desc) > 300:
        desc = desc[:297].rstrip() + "..."
    canonical = f"{BASE}/recipes/{rid}.html"
    og_image = f"{BASE}/posters/{rid}.jpg"
    rel = related_recipes(r, recipes)

    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "SHOTLAB", "item": f"{BASE}/"},
                    {"@type": "ListItem", "position": 2, "name": "전체 기법", "item": f"{BASE}/recipes/"},
                    {"@type": "ListItem", "position": 3, "name": r["title"], "item": canonical},
                ],
            },
            {
                "@type": "VideoObject",
                "name": f"{r['title']} — {r['en']} AI 영상 예시",
                "description": desc,
                "thumbnailUrl": [og_image],
                "uploadDate": "2026-12-23T00:00:00+09:00",
                "contentUrl": f"{BASE}/{rid}.mp4",
                "encodingFormat": "video/mp4",
                "width": 1280,
                "height": 720,
                "duration": "PT3S",
                "inLanguage": "ko-KR",
                "publisher": {"@type": "Organization", "name": "SHOTLAB", "url": f"{BASE}/"},
            },
            {
                "@type": "HowTo",
                "name": f"{r['title']} AI 영상 생성 방법",
                "description": f"{r['title']} 기법으로 {r['cat']} 장면을 생성하는 3단계 가이드",
                "totalTime": "PT10M",
                "step": [
                    {
                        "@type": "HowToStep",
                        "position": 1,
                        "name": "장면·키프레임 준비",
                        "text": f"{need_clean}. 피사체·배경 레퍼런스와 시작(끝) 프레임 이미지를 준비합니다.",
                    },
                    {
                        "@type": "HowToStep",
                        "position": 2,
                        "name": "모델별 프롬프트 복사·생성",
                        "text": f"Veo 3.1·Kling 3.0·Runway Gen-4.5·Seedance 2.5·Hailuo 탭에서 {r['title']} 프롬프트를 복사해 붙여넣고 생성합니다. 추천 툴: {r['feature']}",
                    },
                    {
                        "@type": "HowToStep",
                        "position": 3,
                        "name": "실패 방지 팁으로 보정",
                        "text": r["tip"],
                    },
                ],
            },
            {
                "@type": "TechArticle",
                "headline": title,
                "description": desc,
                "inLanguage": "ko-KR",
                "datePublished": "2026-12-23",
                "dateModified": LASTMOD,
                "author": {"@type": "Organization", "name": "SHOTLAB"},
                "publisher": {"@type": "Organization", "name": "SHOTLAB", "url": f"{BASE}/"},
                "mainEntityOfPage": canonical,
                "about": {"@type": "Thing", "name": r["title"]},
            },
        ],
    }

    prompts = all_prompts(r)
    labels = {t["id"]: t["label"] for t in MODEL_TABS}
    tips = {t["id"]: t["tip"] for t in MODEL_TABS}
    data_json = json.dumps(prompts, ensure_ascii=False).replace("</", "<\\/")
    labels_json = json.dumps(labels, ensure_ascii=False).replace("</", "<\\/")
    tips_json = json.dumps(tips, ensure_ascii=False).replace("</", "<\\/")

    rec_key = recommended_tool_key(r, affiliate)
    aff_json = json.dumps(affiliate, ensure_ascii=False).replace("</", "<\\/")
    cta_block = affiliate_cta_html(rec_key, affiliate)
    pack_blocks = []
    for p in packs:
        if r["id"] in p["ids"]:
            pids = ",".join(p["ids"])
            pack_blocks.append(
                f'<section class="seo-card pack-banner">'
                f'<h2>니치 프롬프트 팩</h2>'
                f'<p>이 기법은 <strong>{esc(p["title"])}</strong>에 포함되어 있어요. {esc(p["desc"])}</p>'
                f'<a class="cta-affiliate cta-affiliate-sm" href="../index.html#deck={pids}">'
                f'<span class="cta-affiliate-main"><span class="cta-affiliate-label">{esc(p["title"])}</span>'
                f'<span class="cta-affiliate-tool">{len(p["ids"])}컷 덱으로 열기</span>'
                f'<span class="cta-affiliate-arrow">→</span></span>'
                f'<span class="cta-affiliate-sub">메인 라이브러리에서 팩 전체 프롬프트를 한 번에 확인</span></a>'
                f'</section>'
            )
    pack_html = "".join(pack_blocks)

    tabs = "".join(
        f'<button class="model-tab{" active" if t["id"] == "base" else ""}" data-model="{t["id"]}">{esc(t["label"])}</button>'
        for t in MODEL_TABS
    )
    rec_models = recommended_models(r)
    rec_html = "".join(f'<span class="dp-tag">{esc(x)}</span>' for x in rec_models) or '<span class="dp-tag">모델 공통</span>'

    rel_html = "".join(
        f"""<a class="rel-item" href="{o['id']}.html">
          <span class="rel-thumb"><img src="../posters/{o['id']}.jpg" alt="{esc(o['title'])} 미리보기" loading="lazy" width="320" height="180"></span>
          <span><strong>{esc(o['title'])}</strong><span>{esc(o['en'])} · {esc(o.get('mood', ''))}</span></span>
        </a>"""
        for o in rel
    )

    html = f"""{head_html(title=title, desc=desc, canonical=canonical, og_image=og_image, og_type="video.other", extra_jsonld=jsonld)}
<body>
{nav_html("recipe")}
<main class="seo-main">
  <nav class="crumb" aria-label="breadcrumb">
    <a href="../index.html">SHOTLAB</a><span class="sep">/</span>
    <a href="index.html">전체 기법</a><span class="sep">/</span>
    <span>{esc(r['title'])}</span>
  </nav>

  <section class="seo-hero">
    <div class="seo-media">
      <video src="../{rid}.mp4" poster="../posters/{rid}.jpg" autoplay loop muted playsinline controls preload="metadata"></video>
    </div>
    <div class="seo-hero-info">
      <span class="shot-cat">{esc(r['cat'])}</span>
      <h1>{esc(r['title'])}</h1>
      <div class="seo-en">{esc(r['en'])}</div>
      <div class="tags">{tags_html(r)}</div>
      <p>{esc(r['need'])}</p>
      <div class="hero-acts">
        <a class="btn-primary" href="#prompt-tabs">모델별 프롬프트 보기 ↓</a>
        <a class="btn-secondary" href="../index.html#deck={rid}">샷 리스트에 담기</a>
        <a class="btn-secondary" href="../index.html">전체 라이브러리</a>
      </div>
    </div>
  </section>

  <div class="seo-grid">
    <div class="seo-col">
      <section class="seo-card">
        <h2>언제 쓰나</h2>
        <p>{esc(r['need'])}</p>
      </section>
      <section class="seo-card">
        <h2>어느 툴 기능 위치</h2>
        <p>{esc(r['feature'])}</p>
      </section>
      <section class="seo-card" id="prompt-tabs">
        <h2>모델별 전용 프롬프트</h2>
        <div class="mode-row" id="mode-row">
          <div class="mode-toggle" id="mode-toggle">
            <button class="mode-btn active" data-mode="t2v">T2V</button>
            <button class="mode-btn" data-mode="i2v">I2V</button>
          </div>
          <span class="muted">탭을 바꾸면 해당 모델 문법으로 자동 변환</span>
        </div>
        <div class="model-tabs" id="model-tabs">{tabs}</div>
        <pre class="prompt-box" id="prompt-box">{esc(prompts["base"]["t2v"])}</pre>
        <div class="model-tip" id="model-tip"><b>기본</b><span>{esc(tips["base"])}</span></div>
        <div class="prompt-acts">
          <button class="btn-primary" id="copy-btn" type="button">프롬프트 복사</button>
        </div>
        {cta_block}
      </section>
      <section class="seo-card tip-card">
        <h2>실패 방지 팁</h2>
        <p>💡 {esc(r['tip'])}</p>
      </section>
      <section class="seo-card">
        <h2>이 기법 활용 워크플로우</h2>
        <ol style="margin:0;padding-left:18px;color:#cbd2df;font-size:13.5px;display:flex;flex-direction:column;gap:5px;">
          <li>시작·끝 프레임(키프레임) 이미지나 피사체 레퍼런스를 먼저 준비합니다.</li>
          <li>위 모델별 프롬프트 탭에서 사용할 모델 문법을 복사해 생성합니다.</li>
          <li>실패 팁대로 구도·레퍼런스·조명을 보정한 뒤 업스케일·색보정으로 마무리합니다.</li>
        </ol>
      </section>
      {pack_html}
    </div>

    <aside class="seo-col">
      <section class="seo-card">
        <h2>추천 모델 · 툴</h2>
        <div class="chips" style="margin-bottom:10px;">{rec_html}</div>
        <p class="muted">{esc(r['feature'])}</p>
      </section>
      <section class="seo-card">
        <h2>비슷한 기법</h2>
        <div class="rel-list">{rel_html}</div>
      </section>
      <section class="seo-card">
        <h2>더 보기</h2>
        <div class="link-list">
          <a href="../index.html#deck={rid}"><span>메인에서 이 기법 샷 리스트로 담기</span><span>→</span></a>
          <a href="index.html"><span>{len(recipes)}개 기법 전체 목록</span><span>→</span></a>
          <a href="../guides/models-2026.html"><span>2026 AI 영상 모델 비교 가이드</span><span>→</span></a>
        </div>
      </section>
    </aside>
  </div>
</main>
{footer_html("recipe")}
<div class="toast" id="toast"></div>
<script>
(function(){{
  const PROMPTS = {data_json};
  const LABELS = {labels_json};
  const TIPS = {tips_json};
  const AFF = {aff_json};
  const REC_KEY = '{rec_key}';
  let model = 'base', mode = 't2v';
  const box = document.getElementById('prompt-box');
  const tip = document.getElementById('model-tip');
  const modeRow = document.getElementById('mode-row');
  const cta = document.getElementById('cta');
  function updateCta(){{
    const key = model === 'base' ? REC_KEY : model;
    const cfg = AFF[key] || AFF.runway;
    cta.href = cfg.url;
    cta.dataset.affiliateSlot = cfg.slot;
    cta.dataset.affiliateActive = cfg.affiliate ? 'true' : 'false';
    document.getElementById('cta-tool').textContent = cfg.model + ' · ' + cfg.tool;
    document.getElementById('cta-sub').textContent = cfg.affiliate ? '제휴 링크 · 새 창에서 열림' : '공식 사이트로 이동 · 새 창에서 열림';
  }}
  function render(){{
    const txt = model === 'base' ? PROMPTS.base[mode] : PROMPTS[model];
    box.textContent = txt;
    tip.innerHTML = '<b>' + LABELS[model] + '</b><span>' + TIPS[model] + '</span>';
    modeRow.style.visibility = model === 'base' ? 'visible' : 'hidden';
    document.querySelectorAll('#model-tabs .model-tab').forEach(function(b){{ b.classList.toggle('active', b.dataset.model === model); }});
    updateCta();
  }}
  document.querySelectorAll('#model-tabs .model-tab').forEach(function(b){{ b.addEventListener('click', function(){{ model = b.dataset.model; render(); }}); }});
  document.querySelectorAll('#mode-toggle .mode-btn').forEach(function(b){{ b.addEventListener('click', function(){{
    mode = b.dataset.mode;
    document.querySelectorAll('#mode-toggle .mode-btn').forEach(function(x){{ x.classList.toggle('active', x === b); }});
    render();
  }}); }});
  document.getElementById('copy-btn').addEventListener('click', function(){{
    const txt = box.textContent;
    const label = model === 'base' ? mode.toUpperCase() : LABELS[model];
    function done(){{ const t = document.getElementById('toast'); t.textContent = label + ' 프롬프트 복사 완료!'; t.classList.add('show'); setTimeout(function(){{ t.classList.remove('show'); }}, 1800); }}
    function fallback(){{ const ta = document.createElement('textarea'); ta.value = txt; ta.style.position = 'fixed'; ta.style.left = '-9999px'; document.body.appendChild(ta); ta.select(); try{{ document.execCommand('copy'); done(); }}catch(e){{}} document.body.removeChild(ta); }}
    if (navigator.clipboard && window.isSecureContext){{ navigator.clipboard.writeText(txt).then(done).catch(fallback); }} else {{ fallback(); }}
  }});
  render();
}})();
</script>
</body>
</html>
"""
    return html


def recipes_index_page(recipes):
    title = f"AI 영상 연출 기법 {len(recipes)}선 전체 목록 — 카메라 무빙·프롬프트 | SHOTLAB"
    desc = (
        f"SHOTLAB AI 영상 연출 기법 {len(recipes)}개를 카테고리·화면비·조명별로 한눈에 정리한 디렉토리. "
        "돌리 인, 오빗, 드론 풀백, 돌리 줌, 매크로 프로브, 수중 빛내림 등 기법별 실사 AI 클립과 모델별 프롬프트 링크."
    )
    canonical = f"{BASE}/recipes/"
    cats = []
    for r in recipes:
        if r["cat"] not in cats:
            cats.append(r["cat"])
    short_count = sum(1 for r in recipes if r.get("ratio") in ("9:16", "both"))
    lights = sorted({x for r in recipes for x in r.get("light", [])})

    item_list = {
        "@type": "ItemList",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": i + 1,
                "name": f"{r['title']} ({r['en']})",
                "url": f"{BASE}/recipes/{r['id']}.html",
            }
            for i, r in enumerate(recipes)
        ],
    }
    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "CollectionPage",
                "name": title,
                "description": desc,
                "url": canonical,
                "inLanguage": "ko-KR",
                "isPartOf": {"@type": "WebSite", "name": "SHOTLAB", "url": f"{BASE}/"},
                "mainEntity": item_list,
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "SHOTLAB", "item": f"{BASE}/"},
                    {"@type": "ListItem", "position": 2, "name": "전체 기법", "item": canonical},
                ],
            },
        ],
    }

    def card(r):
        return f"""<a class="dir-card" href="{r['id']}.html">
          <span class="dir-thumb"><img src="../posters/{r['id']}.jpg" alt="{esc(r['title'])} AI 영상 예시" loading="lazy" width="640" height="360"><span class="badge">{esc(ratio_label(r))}</span></span>
          <span class="dir-body">
            <h3>{esc(r['title'])}</h3>
            <span class="en">{esc(r['en'])}</span>
            <div class="tags">{tags_html(r)}</div>
            <p>{esc(r['need'])}</p>
            <span class="more">프롬프트 · 모델별 변환 보기 →</span>
          </span>
        </a>"""

    sections = []
    for cat in cats:
        items = [r for r in recipes if r["cat"] == cat]
        cards = "".join(card(r) for r in items)
        sections.append(f"""<section class="dir-sec" id="cat-{esc(cat)}">
      <h2>{esc(cat)} <small>{len(items)} TECHNIQUES</small></h2>
      <div class="dir-grid">{cards}</div>
    </section>""")

    cat_chips = "".join(
        f'<a class="chip" href="#cat-{esc(c)}">{esc(c)} {sum(1 for r in recipes if r["cat"] == c)}</a>' for c in cats
    )
    light_chips = "".join(
        f'<span class="chip">{esc(x)} {sum(1 for r in recipes if x in r.get("light", []))}</span>' for x in lights
    )

    html = f"""{head_html(title=title, desc=desc, canonical=canonical, og_image=f"{BASE}/posters/{recipes[0]['id']}.jpg", og_type="website", extra_jsonld=jsonld)}
<body>
{nav_html("recipes_index")}
<main class="seo-main">
  <nav class="crumb" aria-label="breadcrumb">
    <a href="../index.html">SHOTLAB</a><span class="sep">/</span><span>전체 기법</span>
  </nav>
  <div class="dir-head">
    <h1>AI 영상 연출 기법 {len(recipes)}선 전체 목록</h1>
    <p>카메라 무빙·조명·렌즈·무드별로 정리한 SHOTLAB 전체 레시피 디렉토리입니다. 각 기법 이름을 누르면 실사 AI 클립 프리뷰와 Veo 3.1·Kling 3.0·Runway Gen-4.5·Seedance 2.5·Hailuo 모델별 전용 프롬프트 페이지로 이동합니다.</p>
    <div class="chips" style="margin-bottom:8px;">{cat_chips}<span class="chip">9:16 쇼츠·릴스 {short_count}개</span></div>
    <div class="chips">{light_chips}</div>
  </div>
  {''.join(sections)}
</main>
{footer_html("recipes_index")}
</body>
</html>
"""
    return html


# Extra Hailuo row appended only to the guide comparison table
HAILUO_MODEL = {
    "name": "Hailuo 02 (MiniMax)",
    "maker": "MiniMax",
    "tags": ["audio"],
    "status": "현역",
    "len": "6~10초",
    "res": "768p / 1080p",
    "audio": "네이티브 효과음·환경음",
    "input": "텍스트·이미지(시작/끝 프레임)",
    "note": "대괄호 카메라 명령어([Push in], [Pan left], [Tilt up])를 맨 앞에 두면 무빙을 정확히 따라갑니다. 인물 연기·물리 표현이 자연스럽고 가격 대비 품질이 좋습니다.",
}


def guide_page(models, recipes, affiliate):
    all_models = list(models) + [HAILUO_MODEL]
    title = "2026 AI 영상 모델 비교 가이드 — Veo 3.1·Kling 3.0·Seedance 2.5·Runway Gen-4.5·Hailuo | SHOTLAB"
    desc = (
        "2026년 현재 쓸 수 있는 AI 영상 모델 비교 가이드. Veo 3.1, Kling 3.0, Seedance 2.5, Runway Gen-4.5, "
        "Wan 3.0/2.2, Hailuo 02, Sora 2 종료 정보와 길이·해상도·오디오·입력 방식, 모델별 프롬프트 문법까지 한눈에 정리."
    )
    canonical = f"{BASE}/guides/models-2026.html"
    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "TechArticle",
                "headline": title,
                "description": desc,
                "url": canonical,
                "inLanguage": "ko-KR",
                "datePublished": "2026-12-23",
                "dateModified": LASTMOD,
                "author": {"@type": "Organization", "name": "SHOTLAB"},
                "publisher": {"@type": "Organization", "name": "SHOTLAB", "url": f"{BASE}/"},
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "SHOTLAB", "item": f"{BASE}/"},
                    {"@type": "ListItem", "position": 2, "name": "모델 비교 가이드", "item": canonical},
                ],
            },
        ],
    }

    def status_cls(m):
        st = m.get("status", "")
        if re.search(r"종료|주의", st):
            return "warn"
        if re.search(r"오픈|로컬", st):
            return "ok"
        return ""

    def site_cell(m):
        sk = model_tool_key(m.get("name", ""), affiliate)
        if sk:
            cfg = affiliate[sk]
            return (
                f'<a class="btn-tool" style="margin-top:0;white-space:nowrap;" href="{esc(cfg["url"])}" target="_blank" '
                f'rel="sponsored noopener noreferrer" data-affiliate-slot="{esc(cfg["slot"])}">'
                f'{esc(cfg["tool"])} 바로 가기 ↗</a>'
            )
        return '<span style="color:var(--text-mute);font-size:11.5px;">서비스 종료</span>'

    rows = "".join(
        f"""<tr>
          <td><strong>{esc(m.get('name', ''))}</strong><div class="muted" style="font-size:11.5px;color:var(--text-mute);">{esc(m.get('maker', ''))}</div></td>
          <td><span class="m-badge {status_cls(m)}">{esc(m.get('status', ''))}</span></td>
          <td><strong>{esc(m.get('len', '-'))}</strong><div style="font-size:11.5px;color:var(--text-mute);">{esc(m.get('res', ''))}</div></td>
          <td>{esc(m.get('audio', '-'))}<div style="font-size:11.5px;color:var(--text-mute);">{esc(m.get('input', ''))}</div></td>
          <td style="color:var(--text-sub);max-width:340px;">{esc(m.get('note', ''))}</td>
          <td>{site_cell(m)}</td>
        </tr>"""
        for m in all_models
    )

    # Live prompt grammar samples for the first 5 recipes
    sample_ids = ["dolly_in", "orbit", "dolly_zoom", "fpv", "slow_motion"]
    samples = [r for r in recipes if r["id"] in sample_ids]
    sample_rows = []
    for t in MODEL_TABS:
        if t["id"] == "base":
            continue
        ex = ""
        for r in samples:
            if t["id"] == "hailuo" or t["id"] == "veo" or t["id"] in ("kling", "runway", "seedance"):
                ex = convert_prompt(t["id"], build_ctx(r))
                break
        cfg = affiliate.get(t["id"])
        cta = (
            f'<a class="btn-tool" href="{esc(cfg["url"])}" target="_blank" rel="sponsored noopener noreferrer" '
            f'data-affiliate-slot="{esc(cfg["slot"])}">이 문법으로 바로 만들기 · {esc(cfg["tool"])} →</a>'
            if cfg else ""
        )
        sample_rows.append(f"""<div class="seo-card">
          <h2>{esc(t['label'])} 문법</h2>
          <p class="muted" style="margin-bottom:9px;">{esc(t['tip'])}</p>
          <pre class="grammar-sample">{esc(ex)}</pre>
          <p class="muted" style="margin-top:9px;">예시 기법: <a href="../recipes/{samples[0]['id']}.html" style="color:var(--amber-bright);">{esc(samples[0]['title'])}</a> · 모든 기법 페이지에서 원클릭 변환</p>
          {cta}
        </div>""")
    sample_html = "".join(sample_rows)

    quick_links = "".join(
        f'<a class="chip" href="../recipes/{r["id"]}.html">{esc(r["title"])}</a>'
        for r in recipes[:12]
    )

    html = f"""{head_html(title=title, desc=desc, canonical=canonical, og_image=f"{BASE}/posters/{recipes[0]['id']}.jpg", extra_jsonld=jsonld)}
<body>
{nav_html("guide")}
<main class="seo-main">
  <nav class="crumb" aria-label="breadcrumb">
    <a href="../index.html">SHOTLAB</a><span class="sep">/</span><span>모델 비교 가이드</span>
  </nav>
  <div class="dir-head">
    <h1>2026 AI 영상 모델 비교 가이드</h1>
    <p>Veo 3.1, Kling 3.0, Seedance 2.5, Runway Gen-4.5, Wan 3.0/2.2, Hailuo 02 등 현재 바로 쓸 수 있는 AI 영상 모델의 길이·해상도·오디오·입력 방식과 강점을 한 표로 비교합니다. 모델별 프롬프트 문법 샘플과 기법별 프롬프트 페이지 링크도 함께 확인하세요.</p>
  </div>

  <div class="table-wrap">
    <table class="cmp">
      <thead><tr><th>모델</th><th>상태</th><th>길이 · 해상도</th><th>오디오 · 입력</th><th>특징 / 주의</th><th>공식 툴</th></tr></thead>
      <tbody>{rows}</tbody>
    </table>
  </div>

  <section class="dir-sec">
    <h2>모델별 프롬프트 문법 <small>PROMPT GRAMMAR</small></h2>
    <div class="guide-grid">{sample_html}</div>
  </section>

  <section class="seo-card" style="margin-bottom:18px;">
    <h2>어떤 모델을 고를까?</h2>
    <ul style="margin:0;padding-left:18px;color:#cbd2df;font-size:13.5px;display:flex;flex-direction:column;gap:6px;">
      <li><strong>Veo 3.1</strong> — 대사·효과음·환경음이 동기화된 시네마틱 영상이 필요할 때, 9:16 세로 숏폼까지.</li>
      <li><strong>Kling 3.0</strong> — 인물 일관성·멀티샷·네이티브 4K가 중요할 때. Start/End 키프레임 전환에 강합니다.</li>
      <li><strong>Seedance 2.5</strong> — 최대 30초 원테이크·대량 레퍼런스(이미지 30장)와 타임라인 부분 편집이 필요할 때.</li>
      <li><strong>Runway Gen-4.5</strong> — 모션 퀄리티와 HDR 마스터링, Camera Control·Act-Two 후반 파이프라인 중심일 때.</li>
      <li><strong>Hailuo 02</strong> — 대괄호 카메라 명령어로 저렴하게 정확한 무빙을 잡고 싶을 때.</li>
      <li><strong>Wan 2.2 (로컬)</strong> — RTX 5070 Ti 16GB급 GPU로 무제한·무료 생성, LoRA 학습과 ComfyUI 제어가 목표일 때.</li>
    </ul>
  </section>

  <section class="seo-card">
    <h2>기법별 프롬프트로 바로 이동</h2>
    <div class="chips">{quick_links}<a class="chip" href="../recipes/index.html">전체 {len(recipes)}개 보기 →</a></div>
  </section>
</main>
{footer_html("guide")}
</body>
</html>
"""
    return html


# ---------------------------------------------------------------------------
# 6. Postors / sitemap / write + validation
# ---------------------------------------------------------------------------


def make_posters(recipes):
    out_dir = ROOT / "posters"
    out_dir.mkdir(exist_ok=True)
    made = 0
    for r in recipes:
        rid = r["id"]
        mp4 = ROOT / f"{rid}.mp4"
        jpg = out_dir / f"{rid}.jpg"
        if not mp4.exists():
            print(f"  [warn] missing video for {rid}: {mp4.name}")
            continue
        if jpg.exists() and jpg.stat().st_size > 1000:
            continue
        try:
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-ss", "0.8", "-i", str(mp4),
                 "-frames:v", "1", "-vf", "scale=640:-2", "-q:v", "4", str(jpg)],
                check=True,
            )
            made += 1
        except Exception as e:  # ffmpeg may be absent
            print(f"  [warn] poster failed for {rid}: {e}")
            break
    print(f"  posters: {made} generated, {len(list(out_dir.glob('*.jpg')))} total")


def build_sitemap(recipes):
    urls = [
        (f"{BASE}/", "1.0", "weekly"),
        (f"{BASE}/recipes/", "0.9", "weekly"),
        (f"{BASE}/guides/models-2026.html", "0.8", "monthly"),
    ] + [(f"{BASE}/recipes/{r['id']}.html", "0.7", "monthly") for r in recipes]
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, prio, freq in urls:
        lines += [
            "  <url>",
            f"    <loc>{esc(loc)}</loc>",
            f"    <lastmod>{LASTMOD}</lastmod>",
            f"    <changefreq>{freq}</changefreq>",
            f"    <priority>{prio}</priority>",
            "  </url>",
        ]
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


ROBOTS = f"""User-agent: *
Allow: /

Sitemap: {BASE}/sitemap.xml
"""


class PageCheck(HTMLParser):
    VOID = {"meta", "link", "br", "hr", "img", "input", "source", "area", "base", "col", "embed", "param", "track", "wbr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.errors = []
        self.hrefs = []
        self.srcs = []
        self.jsonld = []
        self._in_jsonld = False
        self._jsonld_buf = []
        self.metas = {}

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag not in self.VOID:
            self.stack.append(tag)
        if tag == "a" and "href" in d:
            self.hrefs.append(d["href"])
        if tag in ("link", "script") and d.get("href"):
            self.hrefs.append(d["href"])
        if tag in ("video", "img", "source", "script") and d.get("src"):
            self.srcs.append(d["src"])
        if tag == "meta" and d.get("name"):
            self.metas[d.get("name")] = d.get("content", "")
        if tag == "script" and d.get("type") == "application/ld+json":
            self._in_jsonld = True
            self._jsonld_buf = []

    def handle_data(self, data):
        if self._in_jsonld:
            self._jsonld_buf.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self._in_jsonld:
            self._in_jsonld = False
            self.jsonld.append("".join(self._jsonld_buf))
        if tag in self.VOID:
            return
        if not self.stack:
            self.errors.append(f"extra </{tag}>")
        elif self.stack[-1] == tag:
            self.stack.pop()
        else:
            self.errors.append(f"mismatch </{tag}> (open {self.stack[-1]})")


def validate(recipes, affiliate, packs):
    errors = []
    warnings = []
    html_files = [ROOT / "index.html", ROOT / "recipes" / "index.html", ROOT / "guides" / "models-2026.html"]
    html_files += [ROOT / "recipes" / f"{r['id']}.html" for r in recipes]

    # monetization config checks (single source of truth in index.html)
    idx_txt = (ROOT / "index.html").read_text(encoding="utf-8")
    for needle in [
        "const AFFILIATE_LINKS =", "const PACKS =", "이 기법 바로 만들기", "data-affiliate-slot=",
        'rel="sponsored noopener noreferrer"', "제휴 고지", "pack-grid",
    ]:
        if needle not in idx_txt:
            errors.append(f"index.html missing monetization marker: {needle}")
    slots = set()
    for key, cfg in affiliate.items():
        url = cfg.get("url", "")
        if not url.startswith("https://"):
            errors.append(f"AFFILIATE_LINKS.{key}.url is not https: {url}")
        if cfg.get("slot") in slots:
            errors.append(f"duplicate affiliate slot: {cfg.get('slot')}")
        slots.add(cfg.get("slot"))
        if cfg.get("affiliate") and "ref=" not in url and "aff=" not in url and "?" not in url:
            warnings.append(f"AFFILIATE_LINKS.{key} marked affiliate but URL has no tracking query: {url}")
    recipe_ids = {r["id"] for r in recipes}
    for p in packs:
        ids = p.get("ids", [])
        if len(ids) < 4:
            errors.append(f"PACKS.{p.get('id')} has fewer than 4 recipes")
        if len(set(ids)) != len(ids):
            errors.append(f"PACKS.{p.get('id')} has duplicate ids")
        for rid in ids:
            if rid not in recipe_ids:
                errors.append(f"PACKS.{p.get('id')} references unknown recipe id: {rid}")

    for f in html_files:
        if not f.exists():
            errors.append(f"missing file: {f.relative_to(ROOT)}")
            continue
        txt = f.read_text(encoding="utf-8")
        pc = PageCheck()
        pc.feed(txt)
        if pc.errors:
            errors.append(f"{f.relative_to(ROOT)}: tag errors {pc.errors[:3]}")
        if pc.stack:
            errors.append(f"{f.relative_to(ROOT)}: unclosed {pc.stack[:3]}")
        for h in pc.hrefs:
            if h.startswith(("http://", "https://", "mailto:", "#", "data:", "javascript:")):
                continue
            path = h.split("#")[0].split("?")[0]
            if not path:
                continue
            target = (f.parent / path).resolve()
            if path.endswith("/"):
                target = target / "index.html"
            if not target.exists():
                errors.append(f"{f.relative_to(ROOT)}: broken href {h}")
        for s in pc.srcs:
            if s.startswith(("http://", "https://", "data:")):
                continue
            target = (f.parent / s).resolve()
            if not target.exists():
                errors.append(f"{f.relative_to(ROOT)}: missing src {s}")
        for j in pc.jsonld:
            try:
                json.loads(j)
            except Exception as e:
                errors.append(f"{f.relative_to(ROOT)}: JSON-LD parse error {e}")

    # recipe page specific checks
    for r in recipes:
        f = ROOT / "recipes" / f"{r['id']}.html"
        if not f.exists():
            continue
        txt = f.read_text(encoding="utf-8")
        for needle in [
            f'../{r["id"]}.mp4', 'rel="canonical"', 'property="og:title"', 'property="og:description"',
            'property="og:url"', 'name="twitter:card"', '"@type": "VideoObject"', '"@type": "HowTo"',
            '"@type": "BreadcrumbList"', f'../index.html#deck={r["id"]}', 'data-model="veo"',
            'data-model="kling"', 'data-model="runway"', 'data-model="seedance"', 'data-model="hailuo"',
            'id="cta"', '이 기법 바로 만들기', 'data-affiliate-slot=',
            'rel="sponsored noopener noreferrer"', '제휴 고지',
        ]:
            if needle not in txt:
                errors.append(f"recipes/{r['id']}.html: missing {needle}")
        for p in packs:
            if r["id"] in p["ids"] and f'../index.html#deck={",".join(p["ids"])}' not in txt:
                errors.append(f"recipes/{r['id']}.html: missing pack banner link for {p['id']}")
        if not (ROOT / f"{r['id']}.mp4").exists():
            errors.append(f"missing mp4 {r['id']}.mp4")
        if not (ROOT / "posters" / f"{r['id']}.jpg").exists():
            warnings.append(f"missing poster {r['id']}.jpg")

    # guide page monetization checks
    gtxt = (ROOT / "guides" / "models-2026.html").read_text(encoding="utf-8")
    for needle in ['data-affiliate-slot="veo"', 'data-affiliate-slot="kling"', 'data-affiliate-slot="runway"',
                   'data-affiliate-slot="seedance"', 'data-affiliate-slot="hailuo"', '이 문법으로 바로 만들기',
                   'rel="sponsored noopener noreferrer"', '제휴 고지']:
        if needle not in gtxt:
            errors.append(f"guides/models-2026.html: missing {needle}")

    # sitemap
    sm = ROOT / "sitemap.xml"
    if not sm.exists():
        errors.append("missing sitemap.xml")
    else:
        try:
            tree = ET.parse(sm)
            ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
            locs = [el.text for el in tree.findall(".//s:loc", ns)]
            expected = {f"{BASE}/", f"{BASE}/recipes/", f"{BASE}/guides/models-2026.html"} | {f"{BASE}/recipes/{r['id']}.html" for r in recipes}
            if set(locs) != expected:
                errors.append(f"sitemap loc mismatch: missing {expected - set(locs)}, extra {set(locs) - expected}")
            if len(locs) != len(set(locs)):
                errors.append("sitemap duplicate loc")
            for loc in locs:
                rel = loc.replace(BASE + "/", "")
                target = ROOT / rel
                if rel.endswith("/") or rel == "":
                    target = target / "index.html"
                if not target.exists():
                    errors.append(f"sitemap loc has no file: {loc}")
            print(f"  sitemap: {len(locs)} URLs valid XML")
        except Exception as e:
            errors.append(f"sitemap.xml parse error: {e}")

    rb = ROOT / "robots.txt"
    if not rb.exists():
        errors.append("missing robots.txt")
    else:
        rtxt = rb.read_text(encoding="utf-8")
        for needle in ["User-agent: *", "Allow: /", f"Sitemap: {BASE}/sitemap.xml"]:
            if needle not in rtxt:
                errors.append(f"robots.txt missing {needle}")

    if warnings:
        print("WARNINGS:")
        for w in warnings:
            print("  -", w)
    if errors:
        print("VALIDATION ERRORS:")
        for e in errors:
            print("  -", e)
        return False
    print(f"Validation OK: {len(html_files)} HTML files, JSON-LD parsed, all internal links/srcs resolve.")
    return True


def main():
    print("SHOTLAB SEO build")
    recipes, models, affiliate, packs = load_data()
    print(f"  loaded {len(recipes)} recipes, {len(models)} models, {len(affiliate)} affiliate slots, {len(packs)} packs")

    (ROOT / "recipes").mkdir(exist_ok=True)
    (ROOT / "guides").mkdir(exist_ok=True)
    (ROOT / "assets").mkdir(exist_ok=True)

    (ROOT / "assets" / "seo.css").write_text(SEO_CSS.strip() + "\n", encoding="utf-8")
    make_posters(recipes)

    for r in recipes:
        (ROOT / "recipes" / f"{r['id']}.html").write_text(recipe_page(r, recipes, affiliate, packs), encoding="utf-8")
    (ROOT / "recipes" / "index.html").write_text(recipes_index_page(recipes), encoding="utf-8")
    (ROOT / "guides" / "models-2026.html").write_text(guide_page(models, recipes, affiliate), encoding="utf-8")
    (ROOT / "sitemap.xml").write_text(build_sitemap(recipes), encoding="utf-8")
    (ROOT / "robots.txt").write_text(ROBOTS, encoding="utf-8")
    print(f"  generated {len(recipes)} recipe pages + recipes/index.html + guides/models-2026.html + sitemap.xml + robots.txt")

    ok = validate(recipes, affiliate, packs)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
