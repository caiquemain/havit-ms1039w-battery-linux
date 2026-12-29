#!/usr/bin/env python3
"""Generate crisp multi-state mouse SVG tray icons (percentage shown as text next to icon)."""

import os

ICON_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")

SVG_MOUSE = """<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">
  <rect x="6.2" y="2.8" width="11.6" height="18.4" rx="5.8" fill="{fill}" stroke="{stroke}" stroke-width="1.8"/>
  <line x1="12" y1="6.4" x2="12" y2="10.2" stroke="{accent}" stroke-width="2.0" stroke-linecap="round"/>
  {extra}
</svg>
"""

ICONS = {
    "mouse-battery-full": ("rgba(74,222,128,0.16)", "#4ade80", "#4ade80", ""),
    "mouse-battery-good": ("rgba(134,239,172,0.14)", "#86efac", "#86efac", ""),
    "mouse-battery-medium": ("rgba(250,204,21,0.15)", "#facc15", "#facc15", ""),
    "mouse-battery-low": ("rgba(251,146,60,0.16)", "#fb923c", "#fb923c", ""),
    "mouse-battery-critical": (
        "rgba(239,68,68,0.20)",
        "#ef4444",
        "#ef4444",
        '<circle cx="12" cy="15.4" r="1.5" fill="#ef4444"/>',
    ),
    "mouse-battery-charging": (
        "rgba(56,189,248,0.16)",
        "#38bdf8",
        "#38bdf8",
        '<polygon points="13.2,11.6 9.8,16.1 11.9,16.1 11.0,19.8 14.4,15.0 12.3,15.0" fill="#38bdf8"/>',
    ),
    "mouse-battery-offline": (
        "none",
        "#9ca3af",
        "#9ca3af",
        '<line x1="4.5" y1="19.5" x2="19.5" y2="4.5" stroke="#9ca3af" stroke-width="1.6" stroke-linecap="round"/>',
    ),
}


def main() -> None:
    os.makedirs(ICON_DIR, exist_ok=True)
    for name, (fill, stroke, accent, extra) in ICONS.items():
        path = os.path.join(ICON_DIR, f"{name}.svg")
        with open(path, "w", encoding="utf-8") as f:
            f.write(SVG_MOUSE.format(fill=fill, stroke=stroke, accent=accent, extra=extra))
    print(f"Generated {len(ICONS)} icons in {ICON_DIR}")


if __name__ == "__main__":
    main()
