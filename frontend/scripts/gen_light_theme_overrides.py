"""Regenerate the light-theme override block at the end of src/app/globals.css (python scripts/gen_light_theme_overrides.py). Re-run after adding dark-assuming Tailwind classes."""
import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
CSS = SRC / "app" / "globals.css"
START, END = "/* === light-theme overrides (generated) === */", "/* === end light-theme overrides === */"


def esc(cls: str) -> str:
    return re.sub(r"([^a-zA-Z0-9_-])", r"\\\1", cls)


def sel(classes, hover=False):
    out = []
    for c in classes:
        if hover:
            out.append(f'[data-theme-mode="light"] .{esc("hover:" + c)}:hover')
        else:
            out.append(f'[data-theme-mode="light"] .{esc(c)}')
    return ",\n".join(out)


def lum(hex_):
    h = hex_.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255


code = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in SRC.rglob("*.tsx"))

# every dark arbitrary-hex background used anywhere
dark_hex = set()
for m in re.finditer(r"bg-\[(#[0-9a-fA-F]{3,6})\](?:/(\d+))?", code):
    if lum(m.group(1)) < 0.28:
        dark_hex.add(m.group(0))

panel = ["bg-zinc-900", "bg-zinc-950", "bg-zinc-800", "bg-slate-900", "bg-slate-950", "bg-neutral-900", "bg-neutral-950",
         "bg-zinc-900/60", "bg-zinc-900/80", "bg-zinc-900/40", "bg-zinc-950/40", "bg-zinc-950/60", "bg-zinc-950/80", "bg-zinc-950/90", "bg-zinc-800/80",
         "bg-zinc-800/50", "bg-black/10", "bg-black/20", "bg-black/30", "bg-black/40", "bg-black/50"] + sorted(dark_hex)
panel_hover = ["bg-zinc-800", "bg-zinc-900", "bg-zinc-700", "bg-zinc-800/80", "bg-zinc-900/60"]
tint_vals = ["5", "10", "15", "20", "[0.02]", "[0.03]", "[0.04]", "[0.05]", "[0.06]", "[0.08]", "[0.1]"]
tint = [f"bg-white/{v}" for v in tint_vals]
tint_hover = [f"bg-white/{v}" for v in ["5", "10", "15", "20", "[0.04]", "[0.05]", "[0.06]", "[0.08]"]]
borders = ["border-white/5", "border-white/10", "border-white/15", "border-white/20", "border-white/[0.04]", "border-white/[0.05]", "border-white/[0.06]",
           "border-white/[0.08]", "border-white/[0.1]", "border-zinc-800", "border-zinc-800/80", "border-zinc-700", "border-zinc-700/50", "border-zinc-900"]
divides = ["divide-white/5", "divide-white/10", "divide-white/[0.05]", "divide-white/[0.08]"]
muted_text = ["text-zinc-400", "text-zinc-500", "text-zinc-600", "text-slate-400", "text-slate-500", "text-slate-300", "text-zinc-300", "text-zinc-200", "text-gray-400", "text-gray-500"]
semantic = {
    "#047857": ["text-emerald-300", "text-emerald-400", "text-emerald-200"],
    "#be123c": ["text-rose-300", "text-rose-400", "text-rose-200", "text-red-300", "text-red-400"],
    "#b45309": ["text-amber-300", "text-amber-400", "text-amber-200", "text-yellow-300", "text-yellow-400"],
    "#0369a1": ["text-sky-300", "text-sky-400", "text-cyan-300", "text-cyan-400"],
    "#7e22ce": ["text-purple-200", "text-purple-300", "text-purple-400", "text-violet-300", "text-violet-400", "text-fuchsia-300", "text-fuchsia-400"],
    "#1d4ed8": ["text-blue-300", "text-blue-400", "text-indigo-300", "text-indigo-400"],
}

parts = [START]
parts.append(sel(panel) + " {\n  background-color: var(--surface-elevated) !important;\n}")
parts.append(sel(panel_hover, hover=True) + " {\n  background-color: color-mix(in srgb, var(--foreground) 8%, var(--surface-elevated)) !important;\n}")
parts.append(sel(tint) + " {\n  background-color: color-mix(in srgb, var(--foreground) 5%, transparent) !important;\n}")
parts.append(sel(tint_hover, hover=True) + " {\n  background-color: color-mix(in srgb, var(--foreground) 9%, transparent) !important;\n}")
parts.append(sel(borders) + " {\n  border-color: var(--border) !important;\n}")
parts.append(",\n".join(f'[data-theme-mode="light"] .{esc(c)} > :not([hidden]) ~ :not([hidden])' for c in divides) + " {\n  border-color: var(--border) !important;\n}")
parts.append(sel(muted_text) + " {\n  color: var(--foreground-muted) !important;\n}")
for color, classes in semantic.items():
    parts.append(sel(classes) + f" {{\n  color: {color} !important;\n}}")
# white text must stay white on solid dark/coloured controls
parts.append('''[data-theme-mode="light"] .text-white:is(.bg-accent, .bg-black, .bg-zinc-900, .bg-zinc-950, [class*="bg-[#145cf0]"], [class*="bg-[#3e6c4e]"], [class*="bg-emerald-5"], [class*="bg-emerald-6"], [class*="bg-blue-5"], [class*="bg-blue-6"], [class*="bg-rose-5"], [class*="bg-rose-6"], [class*="bg-purple-5"], [class*="bg-purple-6"], [class*="bg-violet-"], [class*="bg-gradient-to"]),
[data-theme-mode="light"] :is(.bg-accent, [class*="bg-[#145cf0]"], [class*="bg-[#3e6c4e]"], [class*="bg-gradient-to"]) .text-white {
  color: #ffffff !important;
}''')
parts.append(r'''[data-theme-mode="light"] .hover\:text-white:hover:not(.bg-accent):not([class*="bg-gradient-to"]):not([class*="bg-[#145cf0]"]):not([class*="bg-[#3e6c4e]"]):not(.bg-black) {
  color: var(--foreground) !important;
}''')
# dark colour-tinted overlays (bg-emerald-950/10 ...) turn muddy on light surfaces: use a soft tint of the readable semantic colour instead
tinted = {}
for m in re.finditer(r"\b((?:hover:)?)bg-(emerald|rose|amber|sky|purple|blue|violet|red|cyan|fuchsia|indigo|teal|yellow|orange|green|pink)-(900|950)(/[0-9]+)?", code):
    tinted[m.group(0)] = m.group(2)
tint_hex = {"emerald": "#047857", "green": "#15803d", "teal": "#0f766e", "rose": "#be123c", "red": "#b91c1c", "pink": "#be185d", "amber": "#b45309", "yellow": "#a16207",
            "orange": "#c2410c", "sky": "#0369a1", "cyan": "#0e7490", "blue": "#1d4ed8", "indigo": "#4338ca", "violet": "#6d28d9", "purple": "#7e22ce", "fuchsia": "#a21caf"}
for cls, color in sorted(tinted.items()):
    is_hover = cls.startswith("hover:")
    base = cls[6:] if is_hover else cls
    selector = f'[data-theme-mode="light"] .{esc(cls)}' + (":hover" if is_hover else "")
    parts.append(f"{selector} {{\n  background-color: color-mix(in srgb, {tint_hex[color]} 10%, transparent) !important;\n}}")
parts.append(END)
block = "\n\n".join(parts) + "\n"

s = CSS.read_text(encoding="utf-8")
if START in s:
    s = s[: s.index(START)].rstrip() + "\n\n"
else:
    s = s.rstrip() + "\n\n"
CSS.write_text(s + block, encoding="utf-8")
print("dark hex backgrounds covered:", sorted(dark_hex))
print("css bytes:", len(block))
