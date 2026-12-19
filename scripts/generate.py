#!/usr/bin/env python3
"""Generate dark_mode.svg, light_mode.svg, and clickable social pill SVGs.

Zero external dependencies (Python 3 stdlib only).
Pairs seamlessly with assets/hero-dark.gif in README.md.
Pulls live GitHub GraphQL stats (52-week heatmap, 30-day velocity curve, commits, streak)
and WakaTime OAuth stats (total coding time, segmented language bar, project durations).
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import html
import json
import math
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"
ASSETS_DIR = ROOT / "assets"

LANG_COLORS = {
    "Python": "#4c8ed9",
    "PHP": "#8b82c8",
    "CSS": "#b07ce8",
    "HTML": "#e36243",
    "JavaScript": "#e3b341",
    "TypeScript": "#3b82f6",
    "Go": "#00add8",
    "Rust": "#dea584",
    "Java": "#c9853b",
    "C++": "#f34b7d",
    "C": "#8b949e",
    "Shell": "#7ee787",
    "SQL": "#d99b26",
}

DARK_PALETTES = {
    "github": {
        "bg": "#0d1117",
        "surface": "#161b22",
        "icon_bg": "#21262d",
        "border": "#30363d",
        "tile_border": "#262c36",
        "hairline": "#262c36",
        "fg": "#c9d1d9",
        "strong": "#f0f6fc",
        "muted": "#8b949e",
        "faint": "#484f58",
        "green": "#3fb950",
        "amber": "#e3b341",
        "blue": "#58a6ff",
        "purple": "#a371f7",
        "track": "#21262d",
        "heat": ["#21262d", "#0e4429", "#006d32", "#26a641", "#39d353"],
    },
    "catppuccin": {
        "bg": "#181825",
        "surface": "#1e1e2e",
        "icon_bg": "#2a2b3d",
        "border": "#313244",
        "tile_border": "#2b2c3d",
        "hairline": "#2b2c3d",
        "fg": "#cdd6f4",
        "strong": "#f5e0dc",
        "muted": "#9399b2",
        "faint": "#585b70",
        "green": "#a6e3a1",
        "amber": "#f9e2af",
        "blue": "#89b4fa",
        "purple": "#cba6f7",
        "track": "#2a2b3d",
        "heat": ["#2a2b3d", "#2b453c", "#426f55", "#6ca976", "#a6e3a1"],
    },
    "gruvbox": {
        "bg": "#1d2021",
        "surface": "#252627",
        "icon_bg": "#32302f",
        "border": "#3c3836",
        "tile_border": "#32302f",
        "hairline": "#32302f",
        "fg": "#ebdbb2",
        "strong": "#fbf1c7",
        "muted": "#a89984",
        "faint": "#665c54",
        "green": "#b8bb26",
        "amber": "#fabd2f",
        "blue": "#83a598",
        "purple": "#d3869b",
        "track": "#32302f",
        "heat": ["#32302f", "#424a25", "#687028", "#939b28", "#b8bb26"],
    },
    "kanagawa": {
        "bg": "#1f1f28",
        "surface": "#262632",
        "icon_bg": "#313140",
        "border": "#363646",
        "tile_border": "#313140",
        "hairline": "#313140",
        "fg": "#dcd7ba",
        "strong": "#f2ecbc",
        "muted": "#938aa9",
        "faint": "#54546d",
        "green": "#98bb6c",
        "amber": "#e6c384",
        "blue": "#7e9cd8",
        "purple": "#957fb8",
        "track": "#313140",
        "heat": ["#313140", "#364631", "#526a40", "#769456", "#98bb6c"],
    },
}

LIGHT_PALETTE = {
    "bg": "#ffffff",
    "surface": "#f6f8fa",
    "icon_bg": "#eaeef2",
    "border": "#d0d7de",
    "tile_border": "#d8dee4",
    "hairline": "#d8dee4",
    "fg": "#24292f",
    "strong": "#1f2328",
    "muted": "#656d76",
    "faint": "#8c959f",
    "green": "#1a7f37",
    "amber": "#9a6700",
    "blue": "#0969da",
    "purple": "#8250df",
    "track": "#e6eaef",
    "heat": ["#e6eaef", "#9be9a8", "#40c463", "#30a14e", "#216e39"],
}


def load_config() -> dict:
    with CONFIG_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def fmt_duration(seconds: float) -> str:
    total_mins = int(round(seconds / 60))
    hrs, mins = divmod(total_mins, 60)
    if hrs > 0:
        return f"{hrs}h {mins:02d}m"
    return f"{mins}m"


def fmt_int(n: int) -> str:
    return f"{n:,}"


def truncate(text: str, max_len: int) -> str:
    return text if len(text) <= max_len else text[: max_len - 1] + "…"


def http_json(url: str, headers: dict[str, str], payload: dict | None = None) -> dict | None:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"[warn] request failed for {url}: {exc}", file=sys.stderr)
        return None


def analyze_calendar(weeks: list[dict]) -> tuple[int, int, list[list[int]], list[int], str]:
    """Return (streak, active_days, 52w_heat_levels, last_30d_counts, peak_weekday)."""
    flat_days: list[tuple[int, int]] = []
    grid_weeks: list[list[int]] = []
    weekday_totals = [0] * 7
    day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

    for w in weeks:
        col = [0] * 7
        for d in w.get("contributionDays", []):
            cnt = int(d.get("contributionCount", 0))
            wd = int(d.get("weekday", 0))
            flat_days.append((cnt, wd))
            weekday_totals[(wd - 1) % 7] += cnt
            col[wd] = cnt
        grid_weeks.append(col)

    counts = [c for c, _ in flat_days]
    active_days = sum(1 for c in counts if c > 0)

    streak = 0
    if counts:
        idx = len(counts) - 1
        if counts[idx] == 0 and idx > 0:
            idx -= 1
        while idx >= 0 and counts[idx] > 0:
            streak += 1
            idx -= 1

    tail = grid_weeks[-52:]
    while len(tail) < 52:
        tail.insert(0, [0] * 7)
    max_c = max((c for col in tail for c in col), default=1) or 1

    def lv(c: int) -> int:
        if c <= 0:
            return 0
        r = c / max_c
        return 1 if r <= 0.25 else 2 if r <= 0.50 else 3 if r <= 0.75 else 4

    heat_52 = [[lv(c) for c in col] for col in tail]
    last_30 = counts[-30:] if len(counts) >= 30 else ([0] * (30 - len(counts)) + counts)
    peak_day = day_names[weekday_totals.index(max(weekday_totals))] if any(weekday_totals) else "Fri"
    return streak, active_days, heat_52, last_30, peak_day


def fetch_github_stats(username: str, token: str | None) -> dict | None:
    if not token:
        return None

    query = """
    query($login: String!) {
      user(login: $login) {
        followers { totalCount }
        repositories(first: 100, ownerAffiliations: [OWNER], isFork: false, orderBy: {field: UPDATED_AT, direction: DESC}) {
          totalCount
          nodes {
            name
            stargazerCount
            primaryLanguage { name }
            languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
              edges {
                size
                node { name }
              }
            }
          }
        }
        contributionsCollection {
          totalCommitContributions
          restrictedContributionsCount
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                contributionCount
                weekday
              }
            }
          }
        }
      }
    }
    """
    res = http_json(
        "https://api.github.com/graphql",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"{username}-profile-telemetry",
        },
        payload={"query": query, "variables": {"login": username}},
    )
    if not res or "data" not in res or not res["data"].get("user"):
        return None

    user = res["data"]["user"]
    repos = user["repositories"]
    nodes = repos.get("nodes", [])
    stars = sum(r.get("stargazerCount", 0) for r in nodes)

    lang_bytes: dict[str, int] = {}
    recent_repos = []
    for r in nodes:
        if len(recent_repos) < 4:
            pl = (r.get("primaryLanguage") or {}).get("name") or "Code"
            recent_repos.append({"name": r["name"], "lang": pl})
        for edge in r.get("languages", {}).get("edges", []):
            lname = edge["node"]["name"]
            lang_bytes[lname] = lang_bytes.get(lname, 0) + edge["size"]

    total_bytes = sum(lang_bytes.values()) or 1
    top_langs = sorted(lang_bytes.items(), key=lambda x: x[1], reverse=True)[:4]
    top_langs_pct = [(name, round(size * 100 / total_bytes)) for name, size in top_langs]

    contrib = user["contributionsCollection"]
    cal = contrib["contributionCalendar"]
    commits_year = contrib.get("totalCommitContributions", 0) + contrib.get("restrictedContributionsCount", 0)
    streak, active_days, heat_52, last_30, peak_day = analyze_calendar(cal.get("weeks", []))

    return {
        "repos": repos.get("totalCount", 0),
        "stars": stars,
        "followers": user["followers"]["totalCount"],
        "commits": max(commits_year, cal.get("totalContributions", 0)),
        "streak": streak,
        "active_days": active_days,
        "top_langs": top_langs_pct,
        "recent_repos": recent_repos,
        "heat_52": heat_52,
        "last_30": last_30,
        "peak_day": peak_day,
    }


def fetch_wakatime_stats(token: str | None, time_range: str, api_base: str) -> dict | None:
    if not token:
        return None

    url = f"{api_base.rstrip('/')}/users/current/stats/{time_range}"
    auth_headers = [
        {"Authorization": f"Bearer {token}", "User-Agent": "github-profile-telemetry"},
        {
            "Authorization": "Basic " + base64.b64encode(token.encode("utf-8")).decode("ascii"),
            "User-Agent": "github-profile-telemetry",
        },
    ]

    res = None
    for hdr in auth_headers:
        res = http_json(url, headers=hdr)
        if res and "data" in res:
            break
        res = None

    if not res or "data" not in res:
        return None

    d = res["data"]
    langs = [
        {
            "name": item.get("name", "Other"),
            "seconds": item.get("total_seconds", 0),
            "percent": round(item.get("percent", 0)),
        }
        for item in d.get("languages", [])
        if item.get("total_seconds", 0) > 0
    ]
    projects = [
        {
            "name": item.get("name", "project"),
            "seconds": item.get("total_seconds", 0),
            "percent": round(item.get("percent", 0)),
        }
        for item in d.get("projects", [])
        if item.get("total_seconds", 0) > 0
    ]
    editors = d.get("editors", [])

    return {
        "total_seconds": d.get("total_seconds", 0) or 0,
        "daily_seconds": d.get("daily_average", 0) or 0,
        "languages": langs,
        "projects": projects,
        "editor": editors[0].get("name") if editors else None,
    }


def demo_data(config: dict) -> tuple[dict, dict]:
    heat_52: list[list[int]] = []
    for w in range(52):
        col = []
        for d in range(7):
            s = math.sin(w * 0.34 + d * 0.9) + math.cos(w * 0.17 - d * 0.6) + (w / 56.0)
            if w == 51 and d == 5:
                col.append(4)
            elif w == 51 and d == 6:
                col.append(3)
            elif s > 1.45:
                col.append(4)
            elif s > 0.90:
                col.append(3)
            elif s > 0.35:
                col.append(2)
            elif s > -0.25:
                col.append(1)
            else:
                col.append(0)
        heat_52.append(col)

    last_30 = [2, 3, 1, 5, 4, 6, 3, 2, 7, 5, 4, 8, 6, 5, 9, 7, 4, 6, 11, 8, 7, 10, 14, 9, 6, 8, 12, 10, 11, 9]
    gh = {
        "repos": 3,
        "stars": 1,
        "followers": 2,
        "commits": 148,
        "streak": 12,
        "active_days": 54,
        "top_langs": [("Python", 46), ("PHP", 33), ("CSS", 21)],
        "recent_repos": [
            {"name": "habit-tracker", "lang": "CSS"},
            {"name": "basic-programming-projects", "lang": "Python"},
            {"name": "portofolio-kelompok", "lang": "PHP"},
        ],
        "heat_52": heat_52,
        "last_30": last_30,
        "peak_day": "Fri",
    }
    waka = {
        "total_seconds": 18 * 3600 + 42 * 60,
        "daily_seconds": 2 * 3600 + 40 * 60,
        "editor": config.get("editor", "VS Code"),
        "languages": [
            {"name": "Python", "seconds": 8 * 3600 + 15 * 60, "percent": 44},
            {"name": "PHP", "seconds": 5 * 3600 + 48 * 60, "percent": 31},
            {"name": "CSS", "seconds": 3 * 3600 + 12 * 60, "percent": 17},
        ],
        "projects": [
            {"name": "habit-tracker", "seconds": 7 * 3600 + 25 * 60, "percent": 40},
            {"name": "basic-programming-projects", "seconds": 6 * 3600 + 18 * 60, "percent": 34},
            {"name": "portofolio-kelompok", "seconds": 4 * 3600 + 59 * 60, "percent": 26},
        ],
    }
    return gh, waka


def smooth_bezier_path(points: list[tuple[float, float]]) -> str:
    """Create a smooth Catmull-Rom -> cubic Bezier SVG path through points."""
    if not points:
        return ""
    if len(points) == 1:
        return f"M{points[0][0]:.1f},{points[0][1]:.1f}"

    d = [f"M{points[0][0]:.1f},{points[0][1]:.1f}"]
    n = len(points)
    for i in range(n - 1):
        p0 = points[max(0, i - 1)]
        p1 = points[i]
        p2 = points[i + 1]
        p3 = points[min(n - 1, i + 2)]

        c1x = p1[0] + (p2[0] - p0[0]) / 6.0
        c1y = p1[1] + (p2[1] - p0[1]) / 6.0
        c2x = p2[0] - (p3[0] - p1[0]) / 6.0
        c2y = p2[1] - (p3[1] - p1[1]) / 6.0
        lo_y, hi_y = min(p1[1], p2[1]), max(p1[1], p2[1])
        c1y = max(lo_y, min(hi_y, c1y))
        c2y = max(lo_y, min(hi_y, c2y))
        d.append(f"C{c1x:.1f},{c1y:.1f} {c2x:.1f},{c2y:.1f} {p2[0]:.1f},{p2[1]:.1f}")
    return " ".join(d)


def render_social_pill(
    platform: str,
    label: str,
    handle: str,
    mode: str,
    theme_name: str,
) -> str:
    """Render a crisp 214x46 bespoke Bento social link pill SVG."""
    pal = LIGHT_PALETTE if mode == "light" else DARK_PALETTES.get(theme_name, DARK_PALETTES["github"])
    fg_icon = pal["strong"]

    if platform == "instagram":
        icon_svg = (
            f'<g transform="translate(15.5, 15.5) scale(0.625)" fill="none" stroke="{fg_icon}" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
            f'<rect x="2" y="2" width="20" height="20" rx="5.5" />'
            f'<circle cx="12" cy="12" r="4.2" />'
            f'<circle cx="17.6" cy="6.4" r="1.1" fill="{fg_icon}" stroke="none" />'
            f'</g>'
        )
    elif platform == "twitter":
        icon_svg = (
            f'<g transform="translate(15.5, 15.5) scale(0.625)" fill="{fg_icon}">'
            f'<path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68'
            f'l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z"/>'
            f'</g>'
        )
    elif platform == "threads":
        icon_svg = (
            f'<g transform="translate(14.5, 14.5) scale(0.71)" fill="none" stroke="{fg_icon}" '
            f'stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round">'
            f'<path d="M19.5 11.8c0-4.4-3.1-7.8-7.5-7.8S4.5 7.4 4.5 12s3.2 8 7.6 8c2.4 0 4.4-.8 5.7-2.2" />'
            f'<path d="M15.4 11.8c0-2.3-1.4-3.7-3.4-3.7-2.1 0-3.6 1.5-3.6 3.8 0 2.2 1.4 3.7 3.4 3.7 '
            f'2.1 0 3.6-1.4 3.6-3.8v1.1c0 1.6.9 2.6 2.1 2.6 1.2 0 2-1 2-3.7" />'
            f'</g>'
        )
    else:  # email
        icon_svg = (
            f'<g transform="translate(15.5, 15.5) scale(0.625)" fill="none" stroke="{fg_icon}" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
            f'<rect x="2.5" y="4.5" width="19" height="15" rx="2.5" />'
            f'<path d="M3 6.5l9 6.5 9-6.5" />'
            f'</g>'
        )

    sub_text = truncate(handle, 28)
    hdl_size = "10.5px" if len(sub_text) <= 18 else ("9.6px" if len(sub_text) <= 23 else "8.8px")
    return f'''<svg width="214" height="46" viewBox="0 0 214 46" fill="none" xmlns="http://www.w3.org/2000/svg">
  <style>
    .lbl {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; font-size: 12px; font-weight: 600; }}
    .hdl {{ font-family: 'SFMono-Regular', 'JetBrains Mono', Consolas, monospace; font-size: {hdl_size}; }}
  </style>
  <rect x="0.5" y="0.5" width="213" height="45" rx="9" fill="{pal["surface"]}" stroke="{pal["border"]}" />
  <rect x="9" y="9" width="28" height="28" rx="6.5" fill="{pal["icon_bg"]}" />
  {icon_svg}
  <text x="46" y="20.5" class="lbl" fill="{pal["strong"]}">{html.escape(label)}</text>
  <text x="46" y="34.5" class="hdl" fill="{pal["muted"]}">{html.escape(sub_text)}</text>
  <path d="M196 19L202 13M197.5 13H202V17.5" stroke="{pal["faint"]}" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
</svg>
'''


def render_svg(
    mode: str,
    config: dict,
    gh: dict,
    waka: dict | None,
    theme_override: str | None = None,
) -> str:
    theme_name = theme_override or config.get("theme", "github")
    pal = LIGHT_PALETTE if mode == "light" else DARK_PALETTES.get(theme_name, DARK_PALETTES["github"])
    username = config.get("username", "Mong87")
    yr = dt.datetime.now(dt.timezone.utc).year
    range_lbl = {"last_7_days": "7d", "last_30_days": "30d", "all_time": "all"}.get(
        config.get("wakatime_range", "last_7_days"), "7d"
    )

    coding_kpi = fmt_duration(waka["total_seconds"]) if (waka and waka.get("total_seconds", 0) > 0) else "—"
    avg_str = fmt_duration(waka["daily_seconds"]) if (waka and waka.get("daily_seconds", 0) > 0) else "set token"
    avg_caption = f"avg {avg_str} / day" if (waka and waka.get("daily_seconds", 0) > 0) else "set WAKATIME_TOKEN"

    # --- Row 1: 4 Elevated Bento KPI Tiles (4 x 208px, 12px gap, 16px outer margin) ---
    kpi_tiles = [
        (16, f"COMMITS · {yr}", fmt_int(gh["commits"]), f'{gh["active_days"]} active days', pal["strong"], pal["green"]),
        (236, f"CODING · {range_lbl.upper()}", coding_kpi, avg_caption, pal["green"], pal["green"]),
        (456, "STREAK", f'{gh["streak"]} days', f'peak day · {gh.get("peak_day", "Fri")}', pal["amber"], pal["amber"]),
        (676, "REPOSITORIES", fmt_int(gh["repos"]), f'{gh["stars"]} star · {gh["followers"]} followers', pal["strong"], pal["blue"]),
    ]
    row1_els: list[str] = []
    for tx, sec_lbl, val, sub, val_col, dot_col in kpi_tiles:
        row1_els.extend([
            f'  <rect x="{tx}" y="16" width="208" height="72" rx="8" fill="{pal["surface"]}" stroke="{pal["tile_border"]}" />',
            f'  <text x="{tx + 16}" y="35" class="sec" fill="{pal["muted"]}">{html.escape(sec_lbl)}</text>',
            f'  <circle cx="{tx + 190}" cy="31" r="3" fill="{dot_col}" opacity="0.85" />',
            f'  <text x="{tx + 16}" y="61" class="kpi" fill="{val_col}">{html.escape(val)}</text>',
            f'  <text x="{tx + 16}" y="77" class="meta" fill="{pal["muted"]}">{html.escape(sub)}</text>',
        ])

    # --- Row 2 Left Bento Tile (x=16, y=100, w=452, h=170): Languages + Project Coding Duration ---
    left_els: list[str] = [
        f'  <rect x="16" y="100" width="452" height="170" rx="8" fill="{pal["surface"]}" stroke="{pal["tile_border"]}" />',
    ]
    lx, l_right, l_w = 32, 452, 420.0

    if waka and waka.get("languages"):
        langs = waka["languages"][:3]
        used_pct = sum(item["percent"] for item in langs)
        segs = [(item["name"], item["percent"], fmt_duration(item["seconds"])) for item in langs]
        if used_pct < 98:
            segs.append(("Other", max(2, 100 - used_pct), ""))

        left_els.append(f'  <text x="{lx}" y="121" class="sec" fill="{pal["muted"]}">LANGUAGES · WAKATIME ({range_lbl.upper()})</text>')
        left_els.append(f'  <text x="{l_right}" y="121" text-anchor="end" class="meta" fill="{pal["muted"]}">top {len(langs)}</text>')

        left_els.append(f'  <clipPath id="langBarClip"><rect x="{lx}" y="131" width="{l_w:.0f}" height="7" rx="3.5" /></clipPath>')
        seg_rects = []
        cur_x = float(lx)
        total_p = sum(p for _, p, _ in segs) or 100
        for s_idx, (name, pct, _) in enumerate(segs):
            sw = l_w * (pct / total_p)
            col = pal["faint"] if name == "Other" else LANG_COLORS.get(name, pal["blue"])
            gap = 2.0 if s_idx < len(segs) - 1 else 0.0
            seg_rects.append(f'    <rect x="{cur_x:.1f}" y="131" width="{max(2.0, sw - gap):.1f}" height="7" fill="{col}" />')
            cur_x += sw
        left_els.append('  <g clip-path="url(#langBarClip)">\n' + "\n".join(seg_rects) + "\n  </g>")

        # Fixed 3-column legend prevents overlaps even with double-digit hours
        for idx_l, (name, pct, dur) in enumerate(segs[:3]):
            col = LANG_COLORS.get(name, pal["blue"])
            leg_x = lx + idx_l * 142
            left_els.append(f'  <circle cx="{leg_x + 4}" cy="153" r="3.5" fill="{col}" />')
            left_els.append(
                f'  <text x="{leg_x + 12}" y="157" class="meta" fill="{pal["fg"]}">'
                f'{html.escape(truncate(name, 10))} <tspan fill="{pal["muted"]}">{html.escape(dur)}</tspan></text>'
            )
    else:
        top_l = gh.get("top_langs", [("Python", 46), ("PHP", 33), ("CSS", 21)])
        left_els.append(f'  <text x="{lx}" y="121" class="sec" fill="{pal["muted"]}">LANGUAGES · REPOSITORIES</text>')
        left_els.append(f'  <clipPath id="langBarClip"><rect x="{lx}" y="131" width="{l_w:.0f}" height="7" rx="3.5" /></clipPath>')
        seg_rects, cur_x = [], float(lx)
        total_p = sum(p for _, p in top_l) or 100
        for s_idx, (name, pct) in enumerate(top_l):
            sw = l_w * (pct / total_p)
            col = LANG_COLORS.get(name, pal["blue"])
            gap = 2.0 if s_idx < len(top_l) - 1 else 0.0
            seg_rects.append(f'    <rect x="{cur_x:.1f}" y="131" width="{max(2.0, sw - gap):.1f}" height="7" fill="{col}" />')
            cur_x += sw
        left_els.append('  <g clip-path="url(#langBarClip)">\n' + "\n".join(seg_rects) + "\n  </g>")
        for idx_l, (name, pct) in enumerate(top_l[:3]):
            col = LANG_COLORS.get(name, pal["blue"])
            leg_x = lx + idx_l * 142
            left_els.append(f'  <circle cx="{leg_x + 4}" cy="153" r="3.5" fill="{col}" />')
            left_els.append(
                f'  <text x="{leg_x + 12}" y="157" class="meta" fill="{pal["fg"]}">'
                f'{html.escape(truncate(name, 10))} <tspan fill="{pal["muted"]}">{pct}%</tspan></text>'
            )

    left_els.append(f'  <line x1="{lx}" y1="171" x2="{l_right}" y2="171" stroke="{pal["hairline"]}" stroke-width="1" />')
    left_els.append(f'  <text x="{lx}" y="191" class="sec" fill="{pal["muted"]}">PROJECTS · CODING DURATION</text>')

    if waka and waka.get("projects"):
        left_els.append(f'  <text x="{l_right}" y="191" text-anchor="end" class="meta" fill="{pal["green"]}">tracked live</text>')
        proj_cols = [pal["green"], pal["amber"], pal["blue"], pal["purple"]]
        yp = 213.0
        for i, proj in enumerate(waka["projects"][: config.get("projects_max", 3)]):
            col = proj_cols[i % len(proj_cols)]
            dur = fmt_duration(proj["seconds"])
            pct = proj["percent"]
            bar_x, bar_w = l_right - 102, 66.0
            fw = max(3.0 if pct > 0 else 0.0, min(bar_w, bar_w * pct / 100.0))
            left_els.extend([
                f'  <text x="{lx}" y="{yp:.1f}" class="meta" fill="{pal["faint"]}">0{i + 1}</text>',
                f'  <text x="{lx + 21}" y="{yp:.1f}" class="mono" fill="{pal["fg"]}">{html.escape(truncate(proj["name"], 26))}</text>',
                f'  <text x="{l_right - 112}" y="{yp:.1f}" text-anchor="end" class="mono" fill="{pal["strong"]}">{html.escape(dur)}</text>',
                f'  <rect x="{bar_x:.1f}" y="{yp - 6.6:.1f}" width="{bar_w:.1f}" height="5" rx="2.5" fill="{pal["track"]}" />',
                f'  <rect x="{bar_x:.1f}" y="{yp - 6.6:.1f}" width="{fw:.1f}" height="5" rx="2.5" fill="{col}" />',
                f'  <text x="{l_right}" y="{yp:.1f}" text-anchor="end" class="meta" fill="{pal["muted"]}">{pct}%</text>',
            ])
            yp += 22.0
    else:
        left_els.append(f'  <text x="{l_right}" y="191" text-anchor="end" class="meta" fill="{pal["muted"]}">set WAKATIME_TOKEN</text>')
        yp = 213.0
        for i, repo in enumerate(gh.get("recent_repos", [])[:3]):
            left_els.extend([
                f'  <text x="{lx}" y="{yp:.1f}" class="meta" fill="{pal["faint"]}">0{i + 1}</text>',
                f'  <text x="{lx + 21}" y="{yp:.1f}" class="mono" fill="{pal["fg"]}">{html.escape(truncate(repo["name"], 28))}</text>',
                f'  <text x="{l_right}" y="{yp:.1f}" text-anchor="end" class="meta" fill="{pal["muted"]}">{html.escape(repo["lang"])}</text>',
            ])
            yp += 22.0

    # --- Row 2 Right Bento Tile (x=480, y=100, w=404, h=170): Smooth 30-Day Velocity Curve ---
    rx0, rx1 = 496.0, 868.0
    ry_top, ry_bot = 142.0, 236.0
    last_30 = gh.get("last_30", [0] * 30)
    max_30 = max(last_30) or 1
    peak_val = max(last_30)
    peak_idx = last_30.index(peak_val)

    pts: list[tuple[float, float]] = []
    for i, val in enumerate(last_30):
        px = rx0 + (i / max(1, len(last_30) - 1)) * (rx1 - rx0)
        py = ry_bot - (val / max_30) * (ry_bot - ry_top - 6.0)
        pts.append((px, py))

    curve_d = smooth_bezier_path(pts)
    area_d = f"{curve_d} L{rx1:.1f},{ry_bot:.1f} L{rx0:.1f},{ry_bot:.1f} Z"
    pk_x, pk_y = pts[peak_idx]
    end_x, end_y = pts[-1]

    right_els = [
        f'  <rect x="480" y="100" width="404" height="170" rx="8" fill="{pal["surface"]}" stroke="{pal["tile_border"]}" />',
        f'  <text x="{rx0:.0f}" y="121" class="sec" fill="{pal["muted"]}">VELOCITY · 30 DAYS</text>',
        f'  <text x="{rx1:.0f}" y="121" text-anchor="end" class="meta" fill="{pal["muted"]}">peak <tspan fill="{pal["amber"]}" font-weight="600">{peak_val}</tspan> · top <tspan fill="{pal["fg"]}">{gh.get("peak_day", "Fri")}</tspan></text>',
        f'  <line x1="{rx0:.0f}" y1="{ry_top:.0f}" x2="{rx1:.0f}" y2="{ry_top:.0f}" stroke="{pal["hairline"]}" stroke-dasharray="3 4" />',
        f'  <line x1="{rx0:.0f}" y1="{(ry_top + ry_bot) / 2:.0f}" x2="{rx1:.0f}" y2="{(ry_top + ry_bot) / 2:.0f}" stroke="{pal["hairline"]}" stroke-dasharray="3 4" />',
        f'  <line x1="{rx0:.0f}" y1="{ry_bot:.0f}" x2="{rx1:.0f}" y2="{ry_bot:.0f}" stroke="{pal["border"]}" stroke-opacity="0.7" />',
        f'  <path d="{area_d}" fill="url(#velGrad)" />',
        f'  <path d="{curve_d}" fill="none" stroke="{pal["green"]}" stroke-width="2" stroke-linecap="round" />',
        f'  <circle cx="{pk_x:.1f}" cy="{pk_y:.1f}" r="4" fill="{pal["amber"]}" stroke="{pal["surface"]}" stroke-width="1.5" />',
        f'  <circle cx="{end_x:.1f}" cy="{end_y:.1f}" r="3.5" fill="{pal["green"]}" class="hpulse" />',
        f'  <text x="{rx0:.0f}" y="255" class="meta" fill="{pal["muted"]}">30d ago</text>',
        f'  <text x="{(rx0 + rx1) / 2:.0f}" y="255" text-anchor="middle" class="meta" fill="{pal["muted"]}">15d ago</text>',
        f'  <text x="{rx1:.0f}" y="255" text-anchor="end" class="meta" fill="{pal["muted"]}">today</text>',
    ]

    # --- Row 3 Bento Tile (x=16, y=282, w=868, h=144): Full-Width 52-Week Contribution Graph ---
    heat_els = [
        f'  <rect x="16" y="282" width="868" height="144" rx="8" fill="{pal["surface"]}" stroke="{pal["tile_border"]}" />',
        f'  <text x="32" y="302" class="sec" fill="{pal["muted"]}">CONTRIBUTIONS · 52 WEEKS</text>',
        f'  <text x="776" y="302" text-anchor="end" class="meta" fill="{pal["muted"]}">less</text>',
        f'  <text x="868" y="302" text-anchor="end" class="meta" fill="{pal["muted"]}">more</text>',
    ]
    for lv_i, hcol in enumerate(pal["heat"]):
        heat_els.append(f'  <rect x="{783 + lv_i * 10}" y="294" width="8" height="8" rx="1.6" fill="{hcol}" />')

    heat_52 = gh.get("heat_52", [[0] * 7 for _ in range(52)])
    last_active = None
    for wi, col in enumerate(heat_52):
        for di, lv_i in enumerate(col):
            if lv_i > 0:
                last_active = (wi, di)

    hx0, hy0 = 32.0, 312.0
    cw, ch_cell = 12.2, 12.2
    step_x, step_y = 16.15, 14.8  # 51*16.15 + 12.2 = 835.85 -> 32..867.85 flush!
    for wi, col in enumerate(heat_52):
        for di, lv_i in enumerate(col):
            cx = hx0 + wi * step_x
            cy = hy0 + di * step_y
            cls = ' class="hpulse"' if last_active == (wi, di) else ""
            heat_els.append(f'  <rect x="{cx:.1f}" y="{cy:.1f}" width="{cw}" height="{ch_cell}" rx="2.3" fill="{pal["heat"][lv_i]}"{cls} />')

    # --- Minimal Terminal Sync Footer ---
    updated_str = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    prompt_text = f"{username.lower()}@github:~$ ./sync --hourly"
    cursor_x = 20 + len(prompt_text) * 6.8 + 4

    return f'''<svg width="900" height="456" viewBox="0 0 900 456" fill="none" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="velGrad" x1="0" y1="{ry_top:.0f}" x2="0" y2="{ry_bot:.0f}" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{pal["green"]}" stop-opacity="0.28" />
      <stop offset="100%" stop-color="{pal["green"]}" stop-opacity="0.00" />
    </linearGradient>
    <style>
      .kpi {{ font-family: 'SFMono-Regular', 'JetBrains Mono', Consolas, monospace; font-size: 21px; font-weight: 700; letter-spacing: -0.4px; }}
      .mono {{ font-family: 'SFMono-Regular', 'JetBrains Mono', Consolas, monospace; font-size: 12px; }}
      .sec {{ font-family: 'SFMono-Regular', 'JetBrains Mono', Consolas, monospace; font-size: 10px; font-weight: 700; letter-spacing: 0.7px; }}
      .meta {{ font-family: 'SFMono-Regular', 'JetBrains Mono', Consolas, monospace; font-size: 10.8px; }}
      .cursor {{ animation: blink 1.1s step-end infinite; }}
      @keyframes blink {{ 0%, 49% {{ opacity: 1; }} 50%, 100% {{ opacity: 0; }} }}
      .hpulse {{ animation: hp 2.6s ease-in-out infinite; }}
      @keyframes hp {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.42; }} }}
    </style>
  </defs>

  <!-- Outer Frame (matches hero-dark.gif rx=12) -->
  <rect x="0.5" y="0.5" width="899" height="455" rx="12" fill="{pal["bg"]}" stroke="{pal["border"]}" />

  <!-- Row 1: 4 Elevated KPI Bento Tiles -->
{chr(10).join(row1_els)}

  <!-- Row 2: Languages & Project Durations | 30-Day Velocity Curve -->
{chr(10).join(left_els)}
{chr(10).join(right_els)}

  <!-- Row 3: 52-Week Contribution Matrix -->
{chr(10).join(heat_els)}

  <!-- Footer -->
  <text x="20" y="445" class="meta" xml:space="preserve"><tspan fill="{pal["green"]}">{html.escape(username.lower())}@github</tspan><tspan fill="{pal["faint"]}">:~$</tspan><tspan fill="{pal["muted"]}"> ./sync --hourly</tspan></text>
  <rect x="{cursor_x:.1f}" y="435.5" width="6.2" height="10.5" fill="{pal["muted"]}" class="cursor" />
  <text x="880" y="445" text-anchor="end" class="meta" fill="{pal["muted"]}">github graphql + wakatime  ·  updated {updated_str}</text>
</svg>
'''


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Bento telemetry cards and social pill SVGs.")
    parser.add_argument("--demo", action="store_true", help="Render with sample data for offline preview.")
    parser.add_argument("--theme", choices=list(DARK_PALETTES.keys()), help="Override dark palette.")
    parser.add_argument("--out-dir", type=Path, default=ASSETS_DIR, help="Output directory for SVGs.")
    args = parser.parse_args()

    config = load_config()
    username = config.get("username", "Mong87")
    theme_name = args.theme or config.get("theme", "github")

    if args.demo:
        gh, waka = demo_data(config)
    else:
        gh_token = os.getenv("GH_TOKEN") or os.getenv("GITHUB_TOKEN")
        waka_token = os.getenv("WAKATIME_TOKEN") or os.getenv("WAKATIME_API_KEY")
        waka_api = os.getenv("WAKATIME_API_URL", "https://wakatime.com/api/v1")

        gh = fetch_github_stats(username, gh_token)
        if not gh:
            print("[warn] GitHub API unavailable; falling back to defaults.", file=sys.stderr)
            gh, _ = demo_data(config)
        waka = fetch_wakatime_stats(waka_token, config.get("wakatime_range", "last_7_days"), waka_api)

    args.out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Telemetry Bento SVGs (dark & light)
    for mode in ("dark", "light"):
        svg = render_svg(mode, config, gh, waka, theme_override=args.theme)
        out_path = args.out_dir / f"{mode}_mode.svg"
        out_path.write_text(svg, encoding="utf-8")
        print(f"[ok] wrote {out_path} ({len(svg):,} bytes)")

    # 2. Clickable Social Pill SVGs (dark & light)
    socials = config.get("socials", {})
    ig = str(socials.get("instagram", username.lower())).lstrip("@")
    tw = str(socials.get("twitter", username.lower())).lstrip("@")
    th = str(socials.get("threads", username.lower())).lstrip("@")
    em = str(socials.get("email", f"{username.lower()}@example.com"))

    pill_specs = [
        ("instagram", "Instagram", f"@{ig}"),
        ("twitter", "X / Twitter", f"@{tw}"),
        ("threads", "Threads", f"@{th}"),
        ("email", "Email", em),
    ]
    for key, label, handle in pill_specs:
        for mode in ("dark", "light"):
            psvg = render_social_pill(key, label, handle, mode, theme_name)
            pout = args.out_dir / f"social-{key}-{mode}.svg"
            pout.write_text(psvg, encoding="utf-8")
            print(f"[ok] wrote {pout} ({len(psvg):,} bytes)")


if __name__ == "__main__":
    main()
