#!/usr/bin/env python3
"""Validate the Hirsute/Yaru/Mutiny desktop against the supplied reference screenshot."""
from pathlib import Path
import sys

from PIL import Image, ImageFilter, ImageStat


def ratio(image: Image.Image, predicate) -> float:
    pixels = list(image.getdata())
    return sum(1 for pixel in pixels if predicate(pixel)) / len(pixels)


def main() -> int:
    if len(sys.argv) != 2:
        print(f"usage: {Path(sys.argv[0]).name} SCREENSHOT.png", file=sys.stderr)
        return 2

    image_path = Path(sys.argv[1])
    try:
        image = Image.open(image_path).convert("RGB")
    except Exception as exc:
        print(f"Could not decode screenshot {image_path}: {exc}", file=sys.stderr)
        return 2

    width, height = image.size
    if width < 640 or height < 360:
        print(f"Screenshot dimensions are implausible: {width}x{height}", file=sys.stderr)
        return 1
    if width <= height:
        print(
            f"FAIL: expected a landscape Termux:X11 desktop, got {width}x{height}. "
            "Check Android rotation and Termux:X11 fullscreen preferences.",
            file=sys.stderr,
        )
        return 1

    desktop = image
    desktop_width, desktop_height = desktop.size
    pixels = list(desktop.getdata())
    total = len(pixels)
    visible_ratio = sum(1 for r, g, b in pixels if max(r, g, b) > 24) / total
    chromatic_ratio = sum(
        1 for r, g, b in pixels
        if max(r, g, b) > 35 and max(r, g, b) - min(r, g, b) > 14
    ) / total

    wallpaper_region = desktop.crop((
        int(desktop_width * 0.05),
        int(desktop_height * 0.05),
        int(desktop_width * 0.97),
        int(desktop_height * 0.95),
    ))
    wallpaper_hsv = wallpaper_region.convert("HSV")
    purple_wallpaper_ratio = ratio(
        wallpaper_hsv,
        lambda pixel: 185 <= pixel[0] <= 238 and pixel[1] > 55 and pixel[2] > 30,
    )
    wallpaper_luma = wallpaper_region.convert("L")
    wallpaper_stddev = ImageStat.Stat(wallpaper_luma).stddev[0]
    wallpaper_edges = wallpaper_luma.filter(ImageFilter.FIND_EDGES)
    wallpaper_edge_ratio = ratio(wallpaper_edges, lambda value: value > 18)

    dock = desktop.crop((
        0,
        int(desktop_height * 0.035),
        int(desktop_width * 0.055),
        desktop_height,
    ))
    dock_dark_ratio = ratio(dock, lambda rgb: max(rgb) < 80)
    dock_icon_ratio = ratio(dock, lambda rgb: max(rgb) > 125)

    top_right_panel = desktop.crop((
        int(desktop_width * 0.72),
        0,
        desktop_width,
        int(desktop_height * 0.055),
    ))
    top_right_ink_ratio = ratio(top_right_panel, lambda rgb: max(rgb) > 120)

    terminal_region = desktop.crop((
        int(desktop_width * 0.58),
        int(desktop_height * 0.08),
        int(desktop_width * 0.97),
        int(desktop_height * 0.65),
    )).convert("L")
    terminal_stddev = ImageStat.Stat(terminal_region).stddev[0]
    terminal_edges = terminal_region.filter(ImageFilter.FIND_EDGES)
    terminal_edge_ratio = ratio(terminal_edges, lambda value: value > 25)

    print(
        f"MATE reference screenshot: {width}x{height}, "
        f"non-dark={visible_ratio:.1%}, chromatic={chromatic_ratio:.1%}, "
        f"purple-wallpaper={purple_wallpaper_ratio:.1%}, "
        f"wallpaper-stddev={wallpaper_stddev:.1f}, wallpaper-edges={wallpaper_edge_ratio:.1%}, "
        f"dock-dark={dock_dark_ratio:.1%}, dock-icons={dock_icon_ratio:.1%}, "
        f"top-right-panel={top_right_ink_ratio:.1%}, "
        f"terminal-stddev={terminal_stddev:.1f}, terminal-edges={terminal_edge_ratio:.1%}"
    )

    failures = []
    if visible_ratio < 0.85:
        failures.append("desktop canvas is too dark")
    if chromatic_ratio < 0.35 or purple_wallpaper_ratio < 0.55:
        failures.append("the purple Hirsute Hippo wallpaper is not visible")
    if wallpaper_stddev < 12.0 or wallpaper_edge_ratio < 0.025:
        failures.append("wallpaper artwork is missing or not rendered")
    if dock_dark_ratio < 0.40 or dock_icon_ratio < 0.07:
        failures.append("the left Mutiny Plank dock is missing or empty")
    if top_right_ink_ratio < 0.003:
        failures.append("the top-right notification/indicator area is empty")
    if terminal_stddev < 18.0 or terminal_edge_ratio < 0.035:
        failures.append("the reference-style terminal window is not visible")

    if failures:
        for failure in failures:
            print(f"FAIL: {failure}", file=sys.stderr)
        return 1

    print("PASS: landscape Hirsute wallpaper, Mutiny dock, top indicators and terminal are visible.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
