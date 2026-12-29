"""Draw the two figures of the README, for light and dark pages, and write the points of the paper's figure."""

import json
from datetime import date
from html import escape
from pathlib import Path

THEMES = {
    "light": {"page": "#ffffff", "ink": "#191919", "dim": "#666666", "grid": "#e7e7e7", "a": "#257de0", "b": "#f47230"},
    "dark": {"page": "#191919", "ink": "#efefef", "dim": "#9c9c9c", "grid": "#303030", "a": "#338ced", "b": "#e76624"},
}
WIDTH = 860


def text(x: float, y: float, words: str, color: str, size: int = 14, anchor: str = "start", weight: int = 400) -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" fill="{color}" font-size="{size}" text-anchor="{anchor}" '
        f'font-weight="{weight}">{escape(words)}</text>'
    )


def bar(x: float, y: float, width: float, height: float, color: str) -> str:
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{height:.1f}" fill="{color}"/>'


def page(height: int, title: str, theme: dict, parts: list[str]) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" role="img" '
        f'font-family="system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif"><title>{escape(title)}</title>'
        f'<rect width="100%" height="100%" fill="{theme["page"]}"/>' + "".join(parts) + "</svg>\n"
    )


def legend(y: float, theme: dict, names: tuple[str, str]) -> list[str]:
    second = 56 + 7.4 * len(names[0]) + 24
    return [
        bar(24, y - 11, 12, 12, theme["b"]),
        text(42, y, names[0], theme["dim"]),
        bar(second, y - 11, 12, 12, theme["a"]),
        text(second + 18, y, names[1], theme["dim"]),
    ]


def months(result: dict, theme: dict) -> str:
    title = "One header pair accounts for most addresses from October 2024"
    top, bottom, left, right = 96, 360, 64, WIDTH - 24
    data = result["months"]
    step, ceiling = (right - left) / len(data), 350_000
    parts = [text(24, 34, title, theme["ink"], 20, weight=600)]
    parts += legend(64, theme, ("Addresses with this header pair", "All other addresses, per month"))
    for value in range(0, ceiling + 1, 100_000):
        y = bottom - (bottom - top) * value / ceiling
        parts.append(f'<path d="M{left} {y:.1f}H{right}" stroke="{theme["grid"]}"/>')
        parts.append(text(left - 8, y + 5, f"{value // 1000}k" if value else "0", theme["dim"], 13, "end"))
    for i, month in enumerate(data):
        x = left + i * step + 3
        rest = (bottom - top) * month["rest_addresses"] / ceiling
        client = (bottom - top) * month["signature_addresses"] / ceiling
        parts.append(bar(x, bottom - rest, step - 6, rest, theme["a"]))
        if client > 1:
            parts.append(bar(x, bottom - rest - 2 - client, step - 6, client, theme["b"]))
        when = date.fromisoformat(month["month"])
        if when.month in (4, 10):
            parts.append(text(x + step / 2 - 3, bottom + 22, f"{when:%b %Y}", theme["dim"], 13, "middle"))
    return page(396, title, theme, parts)


def defenses(result: dict, theme: dict) -> str:
    title = "Per-address limits rarely flag the group"
    shown = [
        ("5+ from one address in a day", "5+ prior requests from one address in 24h"),
        ("20+ from one address in a day", "20+ prior requests from one address in 24h"),
        ("address in no country", "Missing country"),
        ("text already seen from 20+ addresses in a day", "Same opening on 20+ other addresses in 24h"),
    ]
    rules = {rule["rule"]: rule for rule in result["rules"]}
    left, full = 350, WIDTH - 350 - 90
    parts = [text(24, 34, title, theme["ink"], 20, weight=600)]
    parts += legend(64, theme, ("Flagged with this header pair", "Flagged from other browsers"))
    for i, (key, name) in enumerate(shown):
        y = 92 + i * 62
        parts.append(text(left - 14, y + 23, name, theme["ink"], 14, "end"))
        for j, (who, color) in enumerate((("client", "b"), ("browsers", "a"))):
            share = rules[key][who]
            label = "0%" if share == 0 else "under 0.01%" if share < 0.0001 else f"{share:.1%}"
            parts.append(bar(left, y + j * 20, max(full * share, 1.5), 18, theme[color]))
            parts.append(text(left + max(full * share, 1.5) + 8, y + j * 20 + 14, label, theme["dim"], 13))
    return page(352, title, theme, parts)


def points(rows: list[dict], columns: tuple[str, ...]) -> str:
    """A plain table for pgfplots."""
    return "\n".join([" ".join(columns), *(" ".join(str(row[c]) for c in columns) for row in rows)]) + "\n"


def main() -> None:
    result = json.loads(Path("results/forged.json").read_text())
    for name, theme in THEMES.items():
        Path(f"docs/images/months-{name}.svg").write_text(months(result, theme))
        Path(f"docs/images/defenses-{name}.svg").write_text(defenses(result, theme))
    folder = Path("paper/figures")
    folder.mkdir(parents=True, exist_ok=True)
    months_by_number = [{"i": i, **month} for i, month in enumerate(result["months"])]
    (folder / "months.dat").write_text(points(months_by_number, ("i", "signature_addresses", "rest_addresses")))
    countries = json.loads(Path("results/geolite.json").read_text())["countries"]
    placed = [{k: 100 * v for k, v in c.items() if k != "country"} for c in countries if c["country"] != "(no country)"]
    (folder / "countries.dat").write_text(points(placed, ("expected", "observed", "others")))


if __name__ == "__main__":
    main()
