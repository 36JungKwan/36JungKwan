import json
import re
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

SCHOLAR_URL = "https://scholar.google.com/citations?user=Jiz3Ey4AAAAJ&hl=en"
SEMANTIC_SCHOLAR_URL = (
    "https://api.semanticscholar.org/graph/v1/paper/search"
    "?query=Benchmarking+DNA+Foundation+Models+for+Splice+Site+Prediction"
    "&fields=title,citationCount"
)
NOTES_URL = "https://36jungkwan.github.io/notes"
README_PATH = Path("README.md")


def fetch_url(url: str, timeout: int = 12) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
            )
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def get_scholar_metrics() -> dict:
    metrics = {"papers": 6, "citations": None, "h_index": None}

    # 1. Try Google Scholar profile table
    try:
        html = fetch_url(SCHOLAR_URL)
        nums = re.findall(r'<td class="gsc_rsb_std">(\d+)</td>', html)
        if len(nums) >= 3:
            metrics["citations"] = int(nums[0])
            metrics["h_index"] = int(nums[2])
            return metrics
    except Exception:
        pass

    # 2. Fallback to Semantic Scholar API for indexed paper citations
    try:
        raw = fetch_url(SEMANTIC_SCHOLAR_URL)
        data = json.loads(raw)
        papers = data.get("data", [])
        if papers:
            metrics["citations"] = sum(p.get("citationCount", 0) for p in papers)
    except Exception:
        pass

    return metrics


def get_latest_notes() -> list[tuple[str, str]]:
    try:
        html = fetch_url(NOTES_URL)
        # Extract links under /notes/<slug> if published
        matches = re.findall(
            r'<a[^>]+href="(/notes/[^"#?]+)"[^>]*>(.*?)</a>', html, flags=re.S
        )
        notes = []
        seen = set()
        for href, inner in matches:
            clean_title = re.sub(r"<[^>]+>", "", inner).strip()
            if clean_title and href not in seen:
                seen.add(href)
                notes.append((clean_title, f"https://36jungkwan.github.io{href}"))
        return notes[:3]
    except Exception:
        return []


def build_live_block() -> str:
    vn_tz = timezone(timedelta(hours=7))
    now_str = datetime.now(vn_tz).strftime("%Y-%m-%d %H:%M UTC+7")
    scholar = get_scholar_metrics()
    notes = get_latest_notes()

    cite_part = (
        f" &bull; **{scholar['citations']}** Citations"
        if scholar["citations"] is not None
        else ""
    )
    h_part = (
        f" &bull; **h-index:** {scholar['h_index']}"
        if scholar["h_index"] is not None
        else ""
    )

    lines = [
        "<!-- LIVE_SYNC:START -->",
        f"- **Academic Tracking ([Google Scholar]({SCHOLAR_URL})):** **{scholar['papers']}** Peer-Reviewed Papers{cite_part}{h_part}",
    ]

    if notes:
        note_links = " | ".join(f"[{title}]({link})" for title, link in notes)
        lines.append(f"- **Latest Technical Notes:** {note_links}")
    else:
        lines.append(
            "- **Latest Technical Notes ([36jungkwan.github.io/notes](https://36jungkwan.github.io/notes)):** Upcoming deep-dives on *Multimodal Variant Pathogenicity* & *Graph AML under 1:980 Imbalance*."
        )

    lines.append(f"- <sub>Auto-synced via GitHub Actions on `{now_str}`</sub>")
    lines.append("<!-- LIVE_SYNC:END -->")
    return "\n".join(lines)


def main() -> None:
    content = README_PATH.read_text(encoding="utf-8")
    pattern = re.compile(r"<!-- LIVE_SYNC:START -->.*?<!-- LIVE_SYNC:END -->", flags=re.S)
    updated_block = build_live_block()

    if pattern.search(content):
        new_content = pattern.sub(updated_block, content)
    else:
        new_content = content.rstrip() + "\n\n" + updated_block + "\n"

    if new_content != content:
        README_PATH.write_text(new_content, encoding="utf-8")
        print("README.md updated successfully.")
    else:
        print("No changes detected.")


if __name__ == "__main__":
    main()