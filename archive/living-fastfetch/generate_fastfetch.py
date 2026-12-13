#!/usr/bin/env python3
"""
Living Fastfetch SVG generator for httpSnooow (Rosé Pine × Nebula / Dawn).

Fetches live GitHub metrics using GraphQL (when GITHUB_TOKEN is provided, e.g. in
GitHub Actions) with an automatic zero-auth REST API fallback for local runs, and
renders dark + light self-contained SVGs with zero external dependencies.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import sys
import urllib.error
import urllib.parse
import urllib.request
from xml.sax.saxutils import escape

USERNAME = os.environ.get("GITHUB_USERNAME", "httpSnooow")
TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
OUT_DIR = pathlib.Path(os.environ.get("FASTFETCH_OUT_DIR", pathlib.Path(__file__).resolve().parent))

# Static profile copy preserved from README.md
PROFILE = {
    "handle": "gui",
    "host": "github",
    "display": "httpSnooow",
    "subline": "UEG · Architecture & FDE",
    "role": "Software Engineer · Architecture & System Design",
    "stack": "Kotlin · TypeScript · Java · C++ · Python",
    "focus": "System Design · Hexagonal / DDD · FDE · Sec-by-Design",
    "certs": "Neo4j · Google Cyber · EF SET C1",
    "status": "Open to SWE · Backend · FDE",
}

# Non-code / config languages excluded from top-languages code bar
IGNORED_LANGS = {"CSS", "HTML", "SCSS", "Makefile", "Batchfile", "Shell", "PowerShell"}

THEMES = {
    "dark": {
        "name": "rose-pine · nebula",
        "bg": "#0c0b0f",
        "surface": "#1a1720",
        "overlay": "#26222f",
        "titlebar_bg": "#1a1720",
        "titlebar_opacity": "0.48",
        "border": "#bea3c7",
        "border_opacity": "0.24",
        "divider": "#bea3c7",
        "divider_opacity": "0.15",
        "text": "#f8f2f5",
        "subtle": "#908caa",
        "muted": "#6e6a86",
        "rose": "#bea3c7",
        "iris": "#c4a7e7",
        "foam": "#9ccfd8",
        "pine": "#31748f",
        "gold": "#f6c177",
        "love": "#eb6f92",
        "glow_a": "#c4a7e7",
        "glow_a_op": "0.10",
        "glow_b": "#9ccfd8",
        "glow_b_op": "0.06",
        "status_bg": "#1a1720",
        "status_text": "#f6c177",
        "status_dot": "#9ccfd8",
        "bar_colors": ["#c4a7e7", "#9ccfd8", "#f6c177", "#eb6f92", "#bea3c7"],
        "palette_dots": ["#eb6f92", "#f6c177", "#bea3c7", "#31748f", "#9ccfd8", "#c4a7e7"],
        "key_color": "#9ccfd8",
        "host_color": "#9ccfd8",
        "user_color": "#bea3c7",
        "emblem_primary": "#bea3c7",
        "emblem_secondary": "#9ccfd8",
        "emblem_core": "#c4a7e7",
        "emblem_fill_op": "0.09",
    },
    "light": {
        "name": "rose-pine · dawn",
        "bg": "#faf4ed",
        "surface": "#fffaf3",
        "overlay": "#f2e9e1",
        "titlebar_bg": "#f2e9e1",
        "titlebar_opacity": "0.78",
        "border": "#907aa9",
        "border_opacity": "0.30",
        "divider": "#907aa9",
        "divider_opacity": "0.22",
        "text": "#575279",
        "subtle": "#6e6a86",
        "muted": "#797593",
        "rose": "#d7827e",
        "iris": "#795b9e",
        "foam": "#286983",
        "pine": "#286983",
        "gold": "#b87314",
        "love": "#b4637a",
        "glow_a": "#907aa9",
        "glow_a_op": "0.10",
        "glow_b": "#56949f",
        "glow_b_op": "0.07",
        "status_bg": "#fffaf3",
        "status_text": "#b4637a",
        "status_dot": "#286983",
        "bar_colors": ["#907aa9", "#286983", "#ea9d34", "#b4637a", "#56949f"],
        "palette_dots": ["#b4637a", "#ea9d34", "#d7827e", "#286983", "#56949f", "#907aa9"],
        "key_color": "#286983",
        "host_color": "#286983",
        "user_color": "#795b9e",
        "emblem_primary": "#795b9e",
        "emblem_secondary": "#286983",
        "emblem_core": "#b4637a",
        "emblem_fill_op": "0.08",
    },
}


def http_json(url: str, data: dict | None = None, headers: dict | None = None) -> dict:
    req_headers = {
        "User-Agent": f"{USERNAME}-living-fastfetch",
        "Accept": "application/vnd.github+json",
    }
    if TOKEN:
        req_headers["Authorization"] = f"Bearer {TOKEN}"
    if headers:
        req_headers.update(headers)

    payload = json.dumps(data).encode("utf-8") if data is not None else None
    if payload is not None:
        req_headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=payload, headers=req_headers)
    with urllib.request.urlopen(req, timeout=12) as resp:
        return json.loads(resp.read().decode("utf-8"))


def format_uptime(created_iso: str, now: dt.datetime) -> str:
    created = dt.datetime.fromisoformat(created_iso.replace("Z", "+00:00"))
    days = max(0, (now - created).days)
    years, rem = divmod(days, 365)
    months = rem // 30
    if years > 0:
        return f"{years}y {months}m on GitHub"
    return f"{months}m on GitHub"


def normalize_top_langs(lang_weights: dict[str, int], limit: int = 5) -> list[tuple[str, float]]:
    filtered = {k: v for k, v in lang_weights.items() if k and k not in IGNORED_LANGS and v > 0}
    if not filtered:
        filtered = {k: v for k, v in lang_weights.items() if k and v > 0}
    total = sum(filtered.values())
    if total <= 0:
        return [("Kotlin", 35.0), ("TypeScript", 30.0), ("C++", 15.0), ("Java", 12.0), ("Python", 8.0)]
    ranked = sorted(filtered.items(), key=lambda kv: kv[1], reverse=True)[:limit]
    top_total = sum(v for _, v in ranked)
    return [(lang, round((val / top_total) * 100.0, 1)) for lang, val in ranked]


def fetch_via_graphql(username: str) -> dict:
    query = """
    query($login: String!) {
      user(login: $login) {
        createdAt
        followers { totalCount }
        repositories(ownerAffiliations: OWNER, isFork: false, first: 100) {
          totalCount
          nodes {
            stargazerCount
            languages(first: 8, orderBy: {field: SIZE, direction: DESC}) {
              edges { size node { name } }
            }
          }
        }
        contributionsCollection {
          contributionYears
          totalCommitContributions
          restrictedContributionsCount
        }
      }
    }
    """
    res = http_json("https://api.github.com/graphql", {"query": query, "variables": {"login": username}})
    if "errors" in res:
        raise RuntimeError(f"GraphQL error: {res['errors']}")
    user = res["data"]["user"]

    lang_bytes: dict[str, int] = {}
    stars = 0
    for repo in user["repositories"]["nodes"]:
        stars += repo["stargazerCount"]
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            lang_bytes[name] = lang_bytes.get(name, 0) + edge["size"]

    # Sum commits across all contribution years
    total_commits = 0
    years = user["contributionsCollection"]["contributionYears"] or []
    year_query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          totalCommitContributions
          restrictedContributionsCount
        }
      }
    }
    """
    now_utc = dt.datetime.now(dt.timezone.utc)
    for y in years:
        year_end = dt.datetime(y, 12, 31, 23, 59, 59, tzinfo=dt.timezone.utc)
        to_dt = min(year_end, now_utc)
        y_res = http_json(
            "https://api.github.com/graphql",
            {
                "query": year_query,
                "variables": {
                    "login": username,
                    "from": f"{y}-01-01T00:00:00Z",
                    "to": to_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                },
            },
        )
        if "errors" in y_res:
            raise RuntimeError(f"GraphQL year query error: {y_res['errors']}")
        cc = y_res["data"]["user"]["contributionsCollection"]
        total_commits += cc["totalCommitContributions"] + cc["restrictedContributionsCount"]

    return {
        "created_at": user["createdAt"],
        "repos": user["repositories"]["totalCount"],
        "stars": stars,
        "followers": user["followers"]["totalCount"],
        "commits": total_commits,
        "top_langs": normalize_top_langs(lang_bytes, limit=5),
        "source": "graphql",
    }


def fetch_via_rest(username: str) -> dict:
    user = http_json(f"https://api.github.com/users/{urllib.parse.quote(username)}")
    repos = http_json(f"https://api.github.com/users/{urllib.parse.quote(username)}/repos?per_page=100&type=owner&sort=pushed")

    non_forks = [r for r in repos if not r.get("fork")]
    stars = sum(int(r.get("stargazers_count", 0)) for r in non_forks)

    # Fetch Linguist language bytes for up to 14 recently pushed non-fork repos;
    # keep repo primary-language counts separately as a skew-free rate-limit fallback
    linguist_bytes: dict[str, int] = {}
    repo_counts: dict[str, int] = {}
    fetched_linguist = 0
    rate_limited = False
    for r in non_forks:
        if r.get("name") in {"dotfiles", username}:
            continue
        primary = r.get("language")
        if primary:
            repo_counts[primary] = repo_counts.get(primary, 0) + 1
        if not rate_limited and fetched_linguist < 14 and r.get("languages_url"):
            try:
                langs = http_json(r["languages_url"])
                for lname, lbytes in langs.items():
                    linguist_bytes[lname] = linguist_bytes.get(lname, 0) + int(lbytes)
                fetched_linguist += 1
            except urllib.error.HTTPError:
                rate_limited = True

    lang_weights = linguist_bytes if (not rate_limited and fetched_linguist >= 5) else repo_counts

    commits = 0
    try:
        search = http_json(f"https://api.github.com/search/commits?q=author:{urllib.parse.quote(username)}")
        commits = int(search.get("total_count", 0))
    except urllib.error.HTTPError:
        commits = 0

    return {
        "created_at": user["created_at"],
        "repos": len(non_forks),
        "stars": stars,
        "followers": int(user.get("followers", 0)),
        "commits": commits,
        "top_langs": normalize_top_langs(lang_weights, limit=5),
        "source": "rest",
    }


def fetch_metrics(username: str) -> dict:
    if TOKEN:
        try:
            return fetch_via_graphql(username)
        except Exception as exc:
            print(f"[warn] GraphQL fetch failed ({exc}); falling back to REST API", file=sys.stderr)
    return fetch_via_rest(username)


def render_svg(theme_key: str, metrics: dict, now: dt.datetime) -> str:
    t = THEMES[theme_key]
    uptime_str = format_uptime(metrics["created_at"], now)
    synced_str = now.strftime("%Y-%m-%d")

    commits_val = f"{metrics['commits']:,}" if metrics["commits"] > 0 else "active"
    repos_val = str(metrics["repos"])
    followers_val = str(metrics["followers"])
    stars_val = str(metrics["stars"])

    # Build segmented language bar (x=384..828 => total width 444px)
    bar_x = 384.0
    bar_y = 247.0
    bar_w = 444.0
    bar_h = 8.0
    langs = metrics["top_langs"]
    total_pct = sum(p for _, p in langs) or 100.0

    bar_segments = []
    legend_items = []
    cur_x = bar_x
    legend_x = 384.0
    for idx, (lang_name, pct) in enumerate(langs):
        color = t["bar_colors"][idx % len(t["bar_colors"])]
        seg_w = (bar_w - (cur_x - bar_x)) if idx == len(langs) - 1 else round(bar_w * (pct / total_pct), 2)
        bar_segments.append(
            f'      <rect x="{cur_x:.2f}" y="{bar_y:.1f}" width="{max(2.0, seg_w):.2f}" height="{bar_h:.1f}" fill="{color}"/>'
        )
        cur_x += seg_w

        # Compact legend item with right-edge overflow guard
        short_name = {"TypeScript": "TS", "JavaScript": "JS"}.get(lang_name, lang_name)
        label = f"{short_name} {pct:.0f}%"
        est_width = max(70.0, len(label) * 6.8 + 18.0)
        if legend_x + est_width <= 832.0:
            legend_items.append(
                f'  <circle cx="{legend_x + 3.5:.1f}" cy="272.5" r="3.2" fill="{color}"/>\n'
                f'  <text x="{legend_x + 11:.1f}" y="276" class="mono" font-size="10.5" fill="{t["subtle"]}">{escape(label)}</text>'
            )
            legend_x += est_width

    stars_segment = ""
    if metrics["stars"] >= 5:
        stars_segment = (
            f'<tspan fill="{t["muted"]}">  ·  </tspan>'
            f'<tspan fill="{t["gold"]}" font-weight="600">{escape(stars_val)}</tspan>'
            f'<tspan fill="{t["subtle"]}"> ★</tspan>'
        )

    palette_circles = "\n".join(
        f'  <circle cx="{320 + i * 17}" cy="311" r="4.5" fill="{c}"/>'
        for i, c in enumerate(t["palette_dots"])
    )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="860" height="340" viewBox="0 0 860 340" role="img" aria-labelledby="ff-title ff-desc">
  <title id="ff-title">{escape(PROFILE["display"])} — Living Fastfetch Profile</title>
  <desc id="ff-desc">Auto-generated Rosé Pine terminal fastfetch card displaying live GitHub metrics for {escape(USERNAME)}.</desc>

  <defs>
    <clipPath id="ff-window-clip">
      <rect x="1" y="1" width="858" height="338" rx="12" ry="12"/>
    </clipPath>
    <clipPath id="ff-bar-clip">
      <rect x="{bar_x:.1f}" y="{bar_y:.1f}" width="{bar_w:.1f}" height="{bar_h:.1f}" rx="4" ry="4"/>
    </clipPath>
    <radialGradient id="ff-glow-a" cx="86%" cy="16%" r="48%">
      <stop offset="0%" stop-color="{t["glow_a"]}" stop-opacity="{t["glow_a_op"]}"/>
      <stop offset="100%" stop-color="{t["bg"]}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="ff-glow-b" cx="14%" cy="84%" r="42%">
      <stop offset="0%" stop-color="{t["glow_b"]}" stop-opacity="{t["glow_b_op"]}"/>
      <stop offset="100%" stop-color="{t["bg"]}" stop-opacity="0"/>
    </radialGradient>
  </defs>

  <style>
    .mono {{
      font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    }}
    .cursor {{
      animation: blink 1.15s steps(2, start) infinite;
    }}
    @keyframes blink {{
      0%, 49% {{ opacity: 1; }}
      50%, 100% {{ opacity: 0.14; }}
    }}
    @media (prefers-reduced-motion: reduce) {{
      .cursor {{ animation: none; opacity: 1; }}
    }}
  </style>

  <!-- Window canvas & ambient glow -->
  <g clip-path="url(#ff-window-clip)">
    <rect x="1" y="1" width="858" height="338" fill="{t["bg"]}"/>
    <rect x="1" y="1" width="858" height="338" fill="url(#ff-glow-a)"/>
    <rect x="1" y="1" width="858" height="338" fill="url(#ff-glow-b)"/>

    <!-- Titlebar -->
    <rect x="1" y="1" width="858" height="37" fill="{t["titlebar_bg"]}" fill-opacity="{t["titlebar_opacity"]}"/>
    <line x1="1" y1="38" x2="859" y2="38" stroke="{t["divider"]}" stroke-opacity="{t["divider_opacity"]}" stroke-width="1"/>
  </g>

  <!-- Outer border -->
  <rect x="1" y="1" width="858" height="338" rx="12" ry="12" fill="none" stroke="{t["border"]}" stroke-opacity="{t["border_opacity"]}" stroke-width="1"/>

  <!-- Traffic lights -->
  <circle cx="22" cy="19.5" r="5.5" fill="#ff5f56"/>
  <circle cx="41" cy="19.5" r="5.5" fill="#ffbd2e"/>
  <circle cx="60" cy="19.5" r="5.5" fill="#27c93f"/>

  <!-- Titlebar metadata -->
  <text x="430" y="23.5" text-anchor="middle" class="mono" font-size="11.5" fill="{t["subtle"]}">fastfetch --profile {escape(USERNAME)}</text>
  <text x="836" y="23.5" text-anchor="end" class="mono" font-size="10.5" fill="{t["subtle"]}">synced {escape(synced_str)}</text>

  <!-- Compact Starship prompt -->
  <text x="28" y="64" class="mono" font-size="11.5"><tspan fill="{t["foam"]}">┌[</tspan><tspan fill="{t["text"]}" font-weight="600">{escape(PROFILE["handle"])}</tspan><tspan fill="{t["muted"]}">@</tspan><tspan fill="{t["rose"]}" font-weight="600">{escape(PROFILE["display"])}</tspan><tspan fill="{t["foam"]}">]</tspan><tspan fill="{t["iris"]}" font-weight="700"> λ </tspan><tspan fill="{t["text"]}">fastfetch --live</tspan><tspan class="cursor" fill="{t["rose"]}"> ▋</tspan></text>
  <line x1="28" y1="78" x2="832" y2="78" stroke="{t["divider"]}" stroke-opacity="{t["divider_opacity"]}" stroke-width="1"/>

  <!-- Left panel: Bespoke geometric crystal-shield + lambda emblem (httpSnooow) -->
  <g transform="translate(154, 186)">
    <!-- Outer hexagon frame -->
    <polygon points="0,-78 67.5,-39 67.5,39 0,78 -67.5,39 -67.5,-39" fill="{t["emblem_primary"]}" fill-opacity="{t["emblem_fill_op"]}" stroke="{t["emblem_primary"]}" stroke-opacity="0.55" stroke-width="1.3"/>
    <!-- Inner rotated crystal -->
    <polygon points="0,-54 46.8,-27 46.8,27 0,54 -46.8,27 -46.8,-27" fill="none" stroke="{t["emblem_secondary"]}" stroke-opacity="0.45" stroke-width="1" stroke-dasharray="4 3"/>
    <!-- Radial snow-crystal spokes -->
    <line x1="0" y1="-78" x2="0" y2="-54" stroke="{t["emblem_secondary"]}" stroke-opacity="0.7" stroke-width="1.2"/>
    <line x1="0" y1="54" x2="0" y2="78" stroke="{t["emblem_secondary"]}" stroke-opacity="0.7" stroke-width="1.2"/>
    <line x1="-67.5" y1="-39" x2="-46.8" y2="-27" stroke="{t["emblem_primary"]}" stroke-opacity="0.7" stroke-width="1.2"/>
    <line x1="46.8" y1="27" x2="67.5" y2="39" stroke="{t["emblem_primary"]}" stroke-opacity="0.7" stroke-width="1.2"/>
    <line x1="67.5" y1="-39" x2="46.8" y2="-27" stroke="{t["emblem_core"]}" stroke-opacity="0.7" stroke-width="1.2"/>
    <line x1="-46.8" y1="27" x2="-67.5" y2="39" stroke="{t["emblem_core"]}" stroke-opacity="0.7" stroke-width="1.2"/>
    <!-- Vertex nodes -->
    <circle cx="0" cy="-78" r="3" fill="{t["emblem_secondary"]}"/>
    <circle cx="67.5" cy="-39" r="3" fill="{t["emblem_core"]}"/>
    <circle cx="67.5" cy="39" r="3" fill="{t["emblem_primary"]}"/>
    <circle cx="0" cy="78" r="3" fill="{t["emblem_secondary"]}"/>
    <circle cx="-67.5" cy="39" r="3" fill="{t["emblem_core"]}"/>
    <circle cx="-67.5" cy="-39" r="3" fill="{t["emblem_primary"]}"/>
    <!-- Core lambda glyph (Starship signature) -->
    <text x="0" y="16" text-anchor="middle" class="mono" font-size="46" font-weight="700" fill="{t["emblem_core"]}">λ</text>
  </g>
  <text x="154" y="294" text-anchor="middle" class="mono" font-size="12" font-weight="600" fill="{t["text"]}">{escape(PROFILE["display"])}</text>
  <text x="154" y="313" text-anchor="middle" class="mono" font-size="10.5" fill="{t["subtle"]}">{escape(PROFILE["subline"])}</text>

  <!-- Vertical separator -->
  <line x1="290" y1="94" x2="290" y2="320" stroke="{t["divider"]}" stroke-opacity="{t["divider_opacity"]}" stroke-width="1"/>

  <!-- Right panel: Live Fastfetch telemetry -->
  <text x="316" y="108" class="mono" font-size="13.5"><tspan fill="{t["user_color"]}" font-weight="700">{escape(PROFILE["handle"])}</tspan><tspan fill="{t["muted"]}">@</tspan><tspan fill="{t["host_color"]}" font-weight="700">{escape(PROFILE["host"])}</tspan><tspan fill="{t["muted"]}">  ·  </tspan><tspan fill="{t["subtle"]}" font-size="11">{escape(t["name"])}</tspan></text>
  <line x1="316" y1="118" x2="828" y2="118" stroke="{t["divider"]}" stroke-opacity="0.24" stroke-width="1"/>

  <text x="316" y="139" class="mono" font-size="11.5" font-weight="600" fill="{t["key_color"]}">role</text>
  <text x="384" y="139" class="mono" font-size="11.5" fill="{t["text"]}">{escape(PROFILE["role"])}</text>

  <text x="316" y="160" class="mono" font-size="11.5" font-weight="600" fill="{t["key_color"]}">stack</text>
  <text x="384" y="160" class="mono" font-size="11.5" fill="{t["text"]}">{escape(PROFILE["stack"])}</text>

  <text x="316" y="181" class="mono" font-size="11.5" font-weight="600" fill="{t["key_color"]}">focus</text>
  <text x="384" y="181" class="mono" font-size="11.5" fill="{t["text"]}">{escape(PROFILE["focus"])}</text>

  <text x="316" y="202" class="mono" font-size="11.5" font-weight="600" fill="{t["key_color"]}">certs</text>
  <text x="384" y="202" class="mono" font-size="11.5" fill="{t["iris"]}">{escape(PROFILE["certs"])}</text>

  <text x="316" y="223" class="mono" font-size="11.5" font-weight="600" fill="{t["key_color"]}">uptime</text>
  <text x="384" y="223" class="mono" font-size="11.5"><tspan fill="{t["text"]}">{escape(uptime_str)}</tspan><tspan fill="{t["muted"]}">  ·  </tspan><tspan fill="{t["iris"]}" font-weight="600">{escape(commits_val)}</tspan><tspan fill="{t["subtle"]}"> commits</tspan><tspan fill="{t["muted"]}">  ·  </tspan><tspan fill="{t["foam"]}" font-weight="600">{escape(repos_val)}</tspan><tspan fill="{t["subtle"]}"> repos</tspan>{stars_segment}</text>

  <!-- Native language distribution bar -->
  <text x="316" y="255" class="mono" font-size="11.5" font-weight="600" fill="{t["key_color"]}">langs</text>
  <g clip-path="url(#ff-bar-clip)">
    <rect x="{bar_x:.1f}" y="{bar_y:.1f}" width="{bar_w:.1f}" height="{bar_h:.1f}" fill="{t["overlay"]}"/>
{chr(10).join(bar_segments)}
  </g>
{chr(10).join(legend_items)}

  <!-- Bottom row: Fastfetch palette circles + live role status -->
{palette_circles}
  <rect x="580" y="299" width="248" height="23" rx="6" ry="6" fill="{t["status_bg"]}" stroke="{t["border"]}" stroke-opacity="0.34" stroke-width="1"/>
  <circle cx="594" cy="310.5" r="3.5" fill="{t["status_dot"]}"/>
  <text x="605" y="314.5" class="mono" font-size="11.5" font-weight="600" fill="{t["status_text"]}">{escape(PROFILE["status"])}</text>
</svg>
'''


def main() -> int:
    now = dt.datetime.now(dt.timezone.utc)
    metrics = fetch_metrics(USERNAME)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    for theme_key in ("dark", "light"):
        svg = render_svg(theme_key, metrics, now)
        out_path = OUT_DIR / f"fastfetch-{theme_key}.svg"
        out_path.write_text(svg, encoding="utf-8")
        print(f"Generated {out_path} ({len(svg)} bytes)")

    print(
        f"Metrics ({metrics['source']}): commits={metrics['commits']} "
        f"repos={metrics['repos']} stars={metrics['stars']} "
        f"top_langs={metrics['top_langs']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
