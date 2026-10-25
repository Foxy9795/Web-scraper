"""
tools/generate_icon.py — Generates vector SVG, high-resolution PNG, and multi-size ICO
for the Antigravity Stealth Scraper suite.
"""

import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

OUTPUT_DIR = Path(__file__).resolve().parent.parent

# 1. Generate Clean Vector SVG
SVG_CONTENT = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="100%" height="100%">
  <defs>
    <!-- Background Gradient -->
    <linearGradient id="bgGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0c1021" />
      <stop offset="50%" stop-color="#080b16" />
      <stop offset="100%" stop-color="#030408" />
    </linearGradient>

    <!-- Neon Cyan to Cobalt Gradient -->
    <linearGradient id="neonCyan" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#00F5FF" />
      <stop offset="50%" stop-color="#00A3FF" />
      <stop offset="100%" stop-color="#7000FF" />
    </linearGradient>

    <!-- Emerald Glow Gradient -->
    <linearGradient id="emeraldGlow" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#00FFA3" />
      <stop offset="100%" stop-color="#00B8D4" />
    </linearGradient>

    <!-- Filter for Neon Glow -->
    <filter id="glow" x="-20%" y="-20%" width="140%" height="140%">
      <feGaussianBlur stdDeviation="8" result="blur" />
      <feMerge>
        <feMergeNode in="blur" />
        <feMergeNode in="SourceGraphic" />
      </feMerge>
    </filter>
  </defs>

  <!-- Base Hexagonal Shield -->
  <rect width="512" height="512" rx="108" fill="url(#bgGrad)" />

  <!-- Subtle Cyber Grid Lines -->
  <path d="M 64 256 H 448 M 256 64 V 448 M 128 128 L 384 384 M 128 384 L 384 128" 
        stroke="#00f5ff" stroke-opacity="0.07" stroke-width="2" />

  <!-- Outer Glowing Hexagon Shield -->
  <polygon points="256,48 440,154 440,366 256,472 72,366 72,154" 
           fill="none" stroke="url(#neonCyan)" stroke-width="8" stroke-linejoin="round" filter="url(#glow)" />

  <!-- Inner Concentric Radar Ring -->
  <circle cx="256" cy="256" r="148" fill="none" stroke="#00A3FF" stroke-width="3" stroke-dasharray="12, 10" stroke-opacity="0.4" />
  <circle cx="256" cy="256" r="102" fill="none" stroke="#00FFA3" stroke-width="2" stroke-opacity="0.3" />

  <!-- Central Stealth Falcon/Hound Scraper Crest -->
  <!-- Top Spear / Probe Peak -->
  <path d="M 256 124 L 312 214 L 284 214 L 298 274 L 256 244 L 214 274 L 228 214 L 200 214 Z" 
        fill="url(#neonCyan)" filter="url(#glow)" />

  <!-- Wing / Shield Flares -->
  <path d="M 256 258 L 348 200 L 320 310 L 256 368 L 192 310 L 164 200 Z" 
        fill="url(#neonCyan)" fill-opacity="0.85" />

  <!-- Core Neon Energy Core -->
  <polygon points="256,220 286,280 256,334 226,280" fill="url(#emeraldGlow)" />

  <!-- Center Core Aperture -->
  <circle cx="256" cy="280" r="12" fill="#FFFFFF" />

  <!-- Orbital Data Nodes -->
  <circle cx="440" cy="154" r="8" fill="#00FFA3" filter="url(#glow)" />
  <circle cx="440" cy="366" r="8" fill="#00A3FF" filter="url(#glow)" />
  <circle cx="256" cy="472" r="8" fill="#7000FF" filter="url(#glow)" />
  <circle cx="72" cy="366" r="8" fill="#00A3FF" filter="url(#glow)" />
  <circle cx="72" cy="154" r="8" fill="#00FFA3" filter="url(#glow)" />
  <circle cx="256" cy="48" r="8" fill="#00F5FF" filter="url(#glow)" />
</svg>
"""


def generate_png_and_ico():
    """Generates 512x512 PNG and multi-resolution ICO using PIL."""
    size = 512
    # Create dark futuristic background
    img = Image.new("RGBA", (size, size), (12, 16, 33, 255))
    draw = ImageDraw.Draw(img)

    # 1. Rounded rectangle background
    margin = 8
    radius = 96
    draw.rounded_rectangle(
        [(margin, margin), (size - margin, size - margin)],
        radius=radius,
        fill=(8, 11, 22, 255),
        outline=(0, 240, 255, 120),
        width=3,
    )

    # 2. Outer hexagon vertices
    cx, cy = size // 2, size // 2
    r_hex = 195
    hex_points = []
    for i in range(6):
        angle = math.radians(60 * i - 30)
        hx = cx + r_hex * math.cos(angle)
        hy = cy + r_hex * math.sin(angle)
        hex_points.append((hx, hy))

    draw.polygon(hex_points, outline=(0, 245, 255, 255), width=6)

    # 3. Concentric radar circles
    draw.ellipse([(cx - 130, cy - 130), (cx + 130, cy + 130)], outline=(0, 163, 255, 90), width=3)
    draw.ellipse([(cx - 88, cy - 88), (cx + 88, cy + 88)], outline=(0, 255, 163, 110), width=2)

    # 4. Central Stealth Scraper Crest
    crest_pts = [
        (cx, cy - 110),
        (cx + 85, cy - 40),
        (cx + 60, cy + 60),
        (cx, cy + 115),
        (cx - 60, cy + 60),
        (cx - 85, cy - 40),
    ]
    draw.polygon(crest_pts, fill=(0, 140, 255, 220), outline=(0, 255, 240, 255), width=4)

    # Inner core
    inner_core = [
        (cx, cy - 35),
        (cx + 36, cy + 25),
        (cx, cy + 70),
        (cx - 36, cy + 25),
    ]
    draw.polygon(inner_core, fill=(0, 255, 163, 255), outline=(255, 255, 255, 255), width=2)
    draw.ellipse([(cx - 10, cy + 18), (cx + 10, cy + 38)], fill=(255, 255, 255, 255))

    # Corner indicator nodes
    for hx, hy in hex_points:
        draw.ellipse([(hx - 7, hy - 7), (hx + 7, hy + 7)], fill=(0, 255, 230, 255), outline=(255, 255, 255, 200), width=2)

    # Save PNG
    png_path = OUTPUT_DIR / "icon.png"
    img.save(png_path, "PNG")
    print(f"[+] Saved PNG: {png_path}")

    # Save Multi-resolution ICO (16x16, 32x32, 48x48, 64x64, 128x128, 256x256)
    ico_path = OUTPUT_DIR / "favicon.ico"
    img.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"[+] Saved ICO: {ico_path}")


def main():
    svg_path = OUTPUT_DIR / "icon.svg"
    with open(svg_path, "w", encoding="utf-8") as f:
        f.write(SVG_CONTENT.strip())
    print(f"[+] Saved SVG: {svg_path}")

    generate_png_and_ico()


if __name__ == "__main__":
    main()
