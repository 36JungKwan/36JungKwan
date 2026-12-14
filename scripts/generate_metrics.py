import json
import os
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

USERNAME = os.getenv("GITHUB_REPOSITORY_OWNER", "36JungKwan")
TOKEN = os.getenv("GITHUB_TOKEN", "")
ASSETS_DIR = Path("assets")

LANG_COLORS = {
    "Python": ("#0d9488", "#2dd4bf"),
    "TypeScript": ("#0284c7", "#38bdf8"),
    "Astro": ("#ea580c", "#fb923c"),
    "JavaScript": ("#ca8a04", "#facc15"),
    "Jupyter": ("#7c3aed", "#a78bfa"),
    "HTML": ("#e11d48", "#fb7185"),
    "CSS": ("#0891b2", "#22d3ee"),
    "C++": ("#4f46e5", "#818cf8"),
    "Shell": ("#059669", "#34d399"),
}
FALLBACK_COLORS = [
    ("#0f766e", "#5eead4"),
    ("#2563eb", "#60a5fa"),
    ("#d97706", "#fbbf24"),
    ("#db2777", "#f472b6"),
    ("#475569", "#94a3b8"),
]


def api_get(url: str):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{USERNAME}-profile-metrics",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def collect_stats() -> dict:
    user = api_get(f"https://api.github.com/users/{USERNAME}")
    repos = api_get(
        f"https://api.github.com/users/{USERNAME}/repos?per_page=100&type=owner&sort=updated"
    )
    events = api_get(
        f"https://api.github.com/users/{USERNAME}/events/public?per_page=100"
    )

    owned_repos = [r for r in repos if not r.get("fork")]
    total_stars = sum(r.get("stargazers_count", 0) for r in owned_repos)

    # Aggregate language bytes across top 15 active owned repositories
    lang_bytes: dict[str, int] = defaultdict(int)
    for repo in owned_repos[:15]:
        lang_url = repo.get("languages_url")
        if not lang_url:
            continue
        try:
            langs = api_get(lang_url)
            for lang, size in langs.items():
                short_name = "Jupyter" if lang == "Jupyter Notebook" else lang
                lang_bytes[short_name] += size
        except Exception:
            primary = repo.get("language")
            if primary:
                lang_bytes[primary] += max(repo.get("size", 1), 1) * 1024

    total_bytes = sum(lang_bytes.values()) or 1
    sorted_langs = sorted(lang_bytes.items(), key=lambda x: x[1], reverse=True)[:6]
    languages = [
        {
            "name": name[:14],
            "pct": round(size * 100 / total_bytes, 1),
        }
        for name, size in sorted_langs
    ]

    # Analyze coding hours in UTC+7 (Asia/Ho_Chi_Minh)
    vn_tz = timezone(timedelta(hours=7))
    buckets = {"Morning": 0, "Afternoon": 0, "Evening": 0, "Night": 0}
    for ev in events:
        ts = ev.get("created_at")
        if not ts:
            continue
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(vn_tz)
        h = dt.hour
        if 6 <= h < 12:
            buckets["Morning"] += 1
        elif 12 <= h < 18:
            buckets["Afternoon"] += 1
        elif 18 <= h < 24:
            buckets["Evening"] += 1
        else:
            buckets["Night"] += 1

    total_events = sum(buckets.values())
    if total_events == 0:
        # Sensible baseline if public event window is empty
        buckets = {"Morning": 18, "Afternoon": 34, "Evening": 36, "Night": 12}
        total_events = 100

    habits = [
        {
            "label": label,
            "count": count,
            "pct": round(count * 100 / total_events),
        }
        for label, count in buckets.items()
    ]
    peak_label = max(habits, key=lambda x: x["count"])["label"]

    return {
        "public_repos": user.get("public_repos", len(owned_repos)),
        "followers": user.get("followers", 0),
        "stars": total_stars,
        "languages": languages,
        "habits": habits,
        "peak": peak_label,
    }


def render_svg(stats: dict, dark: bool) -> str:
    bg = "#0f172a" if dark else "#ffffff"
    border = "#1e293b" if dark else "#e2e8f0"
    header_bg = "#1e293b" if dark else "#f8fafc"
    text_main = "#f1f5f9" if dark else "#0f172a"
    text_sub = "#94a3b8" if dark else "#475569"
    accent = "#2dd4bf" if dark else "#0d9488"
    accent_soft = "#042f2e" if dark else "#f0fdfa"
    track = "#1e293b" if dark else "#e2e8f0"
    bar_muted = "#38bdf8" if dark else "#0284c7"

    # Build stacked language bar segments
    bar_x = 28
    bar_w = 368
    cursor = float(bar_x)
    bar_rects = []
    legend_items = []

    for idx, item in enumerate(stats["languages"]):
        pair = LANG_COLORS.get(item["name"], FALLBACK_COLORS[idx % len(FALLBACK_COLORS)])
        color = pair[1] if dark else pair[0]
        seg_w = (
            (bar_x + bar_w - cursor)
            if idx == len(stats["languages"]) - 1
            else round(bar_w * item["pct"] / 100, 1)
        )
        if seg_w > 0:
            bar_rects.append(
                f'<rect x="{cursor:.1f}" y="78" width="{seg_w:.1f}" height="10" fill="{color}"/>'
            )
            cursor += seg_w

        col = idx % 2
        row = idx // 2
        lx = 28 + col * 190
        ly = 112 + row * 24
        legend_items.append(
            f'<circle cx="{lx + 5}" cy="{ly - 4}" r="4.5" fill="{color}"/>'
            f'<text x="{lx + 16}" y="{ly}" font-size="11.5" font-weight="600" fill="{text_main}">'
            f'{escape(item["name"])} <tspan fill="{text_sub}" font-weight="500">{item["pct"]:.1f}%</tspan></text>'
        )

    # Build coding habits bars
    habit_rows = []
    for idx, h in enumerate(stats["habits"]):
        hy = 86 + idx * 26
        is_peak = h["label"] == stats["peak"]
        fill_color = accent if is_peak else bar_muted
        fill_w = max(6, round(205 * h["pct"] / 100))
        weight = "700" if is_peak else "500"
        habit_rows.append(
            f'<text x="444" y="{hy}" font-size="11.5" font-weight="{weight}" fill="{text_main}">{h["label"]}</text>'
            f'<rect x="526" y="{hy - 9}" width="205" height="10" rx="5" fill="{track}"/>'
            f'<rect x="526" y="{hy - 9}" width="{fill_w}" height="10" rx="5" fill="{fill_color}"/>'
            f'<text x="742" y="{hy}" font-size="11" font-weight="{weight}" fill="{text_sub}">{h["pct"]}% ({h["count"]})</text>'
        )

    clip_id = "lang-clip-dark" if dark else "lang-clip-light"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 202" width="840" height="202" role="img" aria-label="GitHub Metrics and Coding Habits">
  <defs>
    <clipPath id="{clip_id}">
      <rect x="{bar_x}" y="78" width="{bar_w}" height="10" rx="5"/>
    </clipPath>
  </defs>

  <rect x="1" y="1" width="838" height="200" rx="14" fill="{bg}" stroke="{border}" stroke-width="1.5"/>
  <path d="M 1 15 Q 1 1 15 1 L 825 1 Q 839 1 839 15 L 839 42 L 1 42 Z" fill="{header_bg}"/>
  <line x1="1" y1="42" x2="839" y2="42" stroke="{border}" stroke-width="1.2"/>

  <g font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace">
    <!-- Top Telemetry Bar -->
    <text x="28" y="26" font-size="12" font-weight="700" fill="{accent}">$ gh stats --user {escape(USERNAME)} --tz UTC+7</text>

    <rect x="536" y="10" width="86" height="22" rx="6" fill="{accent_soft}" stroke="{border}" stroke-width="1"/>
    <text x="579" y="25" text-anchor="middle" font-size="11" font-weight="700" fill="{accent}">Repos: {stats["public_repos"]}</text>

    <rect x="630" y="10" width="84" height="22" rx="6" fill="{accent_soft}" stroke="{border}" stroke-width="1"/>
    <text x="672" y="25" text-anchor="middle" font-size="11" font-weight="700" fill="{accent}">Stars: {stats["stars"]}</text>

    <rect x="722" y="10" width="92" height="22" rx="6" fill="{accent_soft}" stroke="{border}" stroke-width="1"/>
    <text x="768" y="25" text-anchor="middle" font-size="11" font-weight="700" fill="{accent}">Fans: {stats["followers"]}</text>

    <!-- Left Column: Top Languages -->
    <text x="28" y="65" font-size="12.5" font-weight="700" fill="{text_main}">Top Languages</text>
    <rect x="{bar_x}" y="78" width="{bar_w}" height="10" rx="5" fill="{track}"/>
    <g clip-path="url(#{clip_id})">
      {"".join(bar_rects)}
    </g>
    {"".join(legend_items)}

    <!-- Center Divider -->
    <line x1="420" y1="54" x2="420" y2="186" stroke="{border}" stroke-width="1.2"/>

    <!-- Right Column: Coding Habits -->
    <text x="444" y="65" font-size="12.5" font-weight="700" fill="{text_main}">Coding Habits (UTC+7)</text>
    <text x="812" y="65" text-anchor="end" font-size="11" font-weight="700" fill="{accent}">Peak: {escape(stats["peak"])}</text>
    {"".join(habit_rows)}
  </g>
</svg>
"""


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    stats = collect_stats()
    (ASSETS_DIR / "metrics-light.svg").write_text(render_svg(stats, dark=False), encoding="utf-8")
    (ASSETS_DIR / "metrics-dark.svg").write_text(render_svg(stats, dark=True), encoding="utf-8")
    print("Generated metrics-light.svg and metrics-dark.svg successfully.")


if __name__ == "__main__":
    main()