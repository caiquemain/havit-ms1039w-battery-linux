#!/usr/bin/env python3
"""Generate crisp multi-state SVG tray icons for Havit MS1039W battery monitor."""

import os

ICON_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")

SVG_TEMPLATE = """<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">
  <!-- Mouse silhouette on left -->
  <rect x="2.2" y="4.5" width="8.6" height="15" rx="4.3" fill="none" stroke="{outline}" stroke-width="1.7"/>
  <line x1="6.5" y1="7.3" x2="6.5" y2="10.4" stroke="{outline}" stroke-width="1.7" stroke-linecap="round"/>

  <!-- Battery shell on right -->
  <rect x="15.2" y="3.2" width="4.0" height="1.8" rx="0.7" fill="{outline}"/>
  <rect x="13.4" y="5.0" width="7.6" height="14.5" rx="1.6" fill="none" stroke="{outline}" stroke-width="1.6"/>

  <!-- Battery fill / state -->
  {inner}
</svg>
"""


def make_bar(fill_frac: float, color: str) -> str:
    max_h = 11.1
    h = max(1.6, round(max_h * fill_frac, 2))
    y = round(17.8 - h, 2)
    return f'<rect x="15.0" y="{y}" width="4.4" height="{h}" rx="0.8" fill="{color}"/>'


ICONS = {
    "mouse-battery-full": (
        "#f3f4f6",
        make_bar(1.0, "#4ade80"),
    ),
    "mouse-battery-good": (
        "#f3f4f6",
        make_bar(0.75, "#86efac"),
    ),
    "mouse-battery-medium": (
        "#f3f4f6",
        make_bar(0.48, "#facc15"),
    ),
    "mouse-battery-low": (
        "#f3f4f6",
        make_bar(0.24, "#fb923c"),
    ),
    "mouse-battery-critical": (
        "#fca5a5",
        make_bar(0.14, "#ef4444")
        + '\n  <circle cx="17.2" cy="9.2" r="1.15" fill="#ef4444"/>',
    ),
    "mouse-battery-charging": (
        "#f3f4f6",
        '<polygon points="18.1,7.0 14.9,12.7 17.1,12.7 16.2,17.5 19.6,11.6 17.4,11.6" fill="#38bdf8"/>',
    ),
    "mouse-battery-offline": (
        "#9ca3af",
        '<line x1="15.2" y1="10.2" x2="19.2" y2="14.2" stroke="#9ca3af" stroke-width="1.5" stroke-linecap="round"/>'
        '\n  <line x1="19.2" y1="10.2" x2="15.2" y2="14.2" stroke="#9ca3af" stroke-width="1.5" stroke-linecap="round"/>',
    ),
}


def main() -> None:
    os.makedirs(ICON_DIR, exist_ok=True)
    for name, (outline, inner) in ICONS.items():
        path = os.path.join(ICON_DIR, f"{name}.svg")
        with open(path, "w", encoding="utf-8") as f:
            f.write(SVG_TEMPLATE.format(outline=outline, inner=inner))
    print(f"Generated {len(ICONS)} icons in {ICON_DIR}")


if __name__ == "__main__":
    main()
