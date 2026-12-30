"""Build one standalone HTML wheel sampling demonstration. Python standard library only."""
import argparse
import json
from pathlib import Path


def build(dest):
    template = Path(__file__).resolve().parents[1] / "assets" / "clay.html"
    html = template.read_text("utf-8-sig")
    token = "__STUDIO_DATA__"
    if html.count(token) != 1:
        raise ValueError("Expected one data slot in assets/clay.html")
    plan = {
        "fps": 24, "rpm": 90, "count": 12, "angle": 180,
        "rates": [12, 18, 24, 25, 30, 36, 48, 50, 60, 120],
        "frame": 1, "playback": 0.25
    }
    data = json.dumps(plan, separators=(",", ":"))
    with dest.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(html.replace(token, data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="New .html output file")
    args = parser.parse_args()
    if args.out.suffix.lower() != ".html":
        parser.error("Choose a new .html file")
    build(args.out)
