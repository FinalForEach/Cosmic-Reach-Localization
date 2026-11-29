import argparse
import json
from pathlib import Path
from PIL import Image

START_MARKER = "<!-- LEADERBOARD_START -->"
END_MARKER = "<!-- LEADERBOARD_END -->"
FONT_START_MARKER = "<!-- FONT_COVERAGE_START -->"
FONT_END_MARKER = "<!-- FONT_COVERAGE_END -->"
IGNORED_KEYS = {"$schema", "metadata"}

# Template checkerboard blue colors and their opposite-hue orange counterparts.
BLUE_TO_ORANGE = {
    (0, 179, 255): (255, 76, 0),
    (0, 15, 255): (255, 240, 0),
}
TEMPLATE_COLORS = set(BLUE_TO_ORANGE.keys()) | set(BLUE_TO_ORANGE.values())

SPECIAL_FONT_SHEETS = {
    0x0000: "cosmic-reach-font-0000-basic.png",
    0x0100: "cosmic-reach-font-0100-extended-A.png",
    0x0200: "cosmic-reach-font-0200.png",
    0x0300: "cosmic-reach-font-0300-diacritics-greek-coptic.png",
    0x0400: "cosmic-reach-font-0400-cyrillic.png",
    0x3000: "cosmic-reach-font-3000-kana.png",
}


def load_translatable_keys(lang_dir: Path) -> set[tuple[str, str]]:
    """Return (relative_file, key) pairs for all non-empty string entries in a language dir."""
    keys: set[tuple[str, str]] = set()
    for json_path in sorted(lang_dir.rglob("*.json")):
        rel_path = json_path.relative_to(lang_dir).as_posix()
        with json_path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            continue
        for k, v in data.items():
            if k in IGNORED_KEYS:
                continue
            if isinstance(v, str) and v.strip():
                keys.add((rel_path, k))
    return keys


def collect_lang_chars(lang_dir: Path) -> set[str]:
    """Collect all non-whitespace, non-control characters used in a language's JSON files."""
    chars: set[str] = set()
    for json_path in sorted(lang_dir.rglob("*.json")):
        with json_path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            continue
        for k, v in data.items():
            if k == "$schema":
                continue
            if isinstance(v, str):
                chars.update(v)
            elif isinstance(v, dict):
                for sub_v in v.values():
                    if isinstance(sub_v, str):
                        chars.update(sub_v)
    return {ch for ch in chars if ord(ch) >= 32 and not ch.isspace()}


def get_language_name(lang_dir: Path) -> str:
    """Read metadata.name from game.json, falling back to the directory name."""
    game_json = lang_dir / "game.json"
    if game_json.is_file():
        with game_json.open("r", encoding="utf-8") as f:
            data = json.load(f)
        name = data.get("metadata", {}).get("name")
        if isinstance(name, str) and name.strip():
            return name.strip()
    return lang_dir.name


def font_sheet_name(block_start: int) -> str:
    return SPECIAL_FONT_SHEETS.get(block_start, f"cosmic-reach-font-{block_start:X}.png")


def load_valid_glyphs(sheet_path: Path) -> set[int] | None:
    """Return set of 0..255 cell indices with drawn glyphs (non-empty and no template colors), or None if missing."""
    if not sheet_path.is_file():
        return None
    img = Image.open(sheet_path).convert("RGBA")
    w, h = img.size
    cw, ch = w // 16, h // 16
    valid: set[int] = set()
    for idx in range(256):
        row, col = divmod(idx, 16)
        cell = img.crop((col * cw, row * ch, (col + 1) * cw, (row + 1) * ch))
        if cell.getchannel("A").getbbox() is None:
            continue
        has_template = any(
            a > 0 and (r, g, b) in TEMPLATE_COLORS for r, g, b, a in cell.getdata()
        )
        if not has_template:
            valid.add(idx)
    return valid


def highlight_missing_glyphs_orange(
    font_dir: Path, sheet_missing_indices: dict[str, set[int]]
) -> list[Path]:
    """Recolor template blue pixels to opposite-hue orange in needed missing cells."""
    modified: list[Path] = []
    for sname, indices in sorted(sheet_missing_indices.items()):
        sheet_path = font_dir / sname
        if not sheet_path.is_file():
            continue
        img = Image.open(sheet_path).convert("RGBA")
        pixels = img.load()
        cw, ch = img.width // 16, img.height // 16
        changed = False
        for idx in indices:
            row, col = divmod(idx, 16)
            x0, y0 = col * cw, row * ch
            for y in range(y0, y0 + ch):
                for x in range(x0, x0 + cw):
                    r, g, b, a = pixels[x, y]
                    if a > 0 and (r, g, b) in BLUE_TO_ORANGE:
                        nr, ng, nb = BLUE_TO_ORANGE[(r, g, b)]
                        pixels[x, y] = (nr, ng, nb, a)
                        changed = True
        if changed:
            img.save(sheet_path)
            modified.append(sheet_path)
    return modified


def progress_bar(ratio: float, width: int = 10) -> str:
    filled = round(ratio * width)
    return "█" * filled + "░" * (width - filled)


def rank_label(rank: int) -> str:
    return {1: "🥇", 2: "🥈", 3: "🥉"}.get(rank, str(rank))


def escape_md(text: str) -> str:
    return text.replace("|", "\\|").replace("`", "\\`")


def format_char_list(chars: set[str], limit: int | None = None) -> str:
    ordered = sorted(chars, key=ord)
    if limit is not None and len(ordered) > limit:
        shown = "".join(ordered[:limit])
        return f"`{escape_md(shown)}` … (+{len(ordered) - limit} more)"
    return f"`{escape_md(''.join(ordered))}`"


def build_leaderboard_markdown(lang_root: Path, base_lang: str = "en_us") -> str:
    base_dir = lang_root / base_lang
    if not base_dir.is_dir():
        raise FileNotFoundError(f"Base language directory not found: {base_dir}")

    base_keys = load_translatable_keys(base_dir)
    total = len(base_keys)
    if total == 0:
        raise ValueError(f"No translatable keys found in {base_dir}")

    entries = []
    for sub in sorted(lang_root.iterdir()):
        if not sub.is_dir():
            continue
        lang_keys = load_translatable_keys(sub)
        translated = len(base_keys & lang_keys)
        name = get_language_name(sub)
        entries.append((translated, sub.name, name))

    entries.sort(key=lambda item: (-item[0], item[1]))

    lines = [
        START_MARKER,
        "## Translation Leaderboard",
        "",
        f"Completion relative to `{base_lang}` ({total} keys).",
        "",
        "| Rank | Language | Code | Progress | Keys |",
        "| :---: | :--- | :--- | :--- | ---: |",
    ]

    prev_translated = None
    rank = 0
    for translated, code, name in entries:
        if translated != prev_translated:
            rank += 1
            prev_translated = translated
        ratio = translated / total
        pct = ratio * 100.0
        bar = progress_bar(ratio)
        lines.append(
            f"| {rank_label(rank)} | {escape_md(name)} | `{code}` | `{bar}` {pct:.1f}% | {translated} / {total} |"
        )

    lines.append(END_MARKER)
    return "\n".join(lines)


def build_font_coverage_markdown(
    lang_root: Path, font_dir: Path, mark_orange: bool = False
) -> str:
    sheet_cache: dict[str, set[int] | None] = {}
    lang_issues: list[tuple[str, str, set[str], set[str]]] = []
    sheet_issues: dict[str, dict] = {}
    sheet_missing_indices: dict[str, set[int]] = {}
    all_chars: set[str] = set()
    all_missing_chars: set[str] = set()

    for sub in sorted(lang_root.iterdir()):
        if not sub.is_dir():
            continue
        code = sub.name
        name = get_language_name(sub)
        chars = collect_lang_chars(sub)
        all_chars.update(chars)
        missing_sheets: set[str] = set()
        missing_chars: set[str] = set()

        for ch in chars:
            cp = ord(ch)
            block_start = (cp // 256) * 256
            sname = font_sheet_name(block_start)
            if sname not in sheet_cache:
                sheet_cache[sname] = load_valid_glyphs(font_dir / sname)

            valid_glyphs = sheet_cache[sname]
            if valid_glyphs is None:
                missing_sheets.add(sname)
                missing_chars.add(ch)
                all_missing_chars.add(ch)
                entry = sheet_issues.setdefault(
                    sname, {"status": "Missing sheet", "langs": set(), "chars": set()}
                )
                entry["langs"].add(code)
                entry["chars"].add(ch)
            elif (cp % 256) not in valid_glyphs:
                missing_chars.add(ch)
                all_missing_chars.add(ch)
                sheet_missing_indices.setdefault(sname, set()).add(cp % 256)
                entry = sheet_issues.setdefault(
                    sname, {"status": "Missing glyphs", "langs": set(), "chars": set()}
                )
                entry["langs"].add(code)
                entry["chars"].add(ch)

        if missing_sheets or missing_chars:
            lang_issues.append((code, name, missing_sheets, missing_chars))

    if mark_orange and sheet_missing_indices:
        highlight_missing_glyphs_orange(font_dir, sheet_missing_indices)

    total_chars = len(all_chars)
    covered_chars = total_chars - len(all_missing_chars)
    coverage_pct = (covered_chars / total_chars * 100.0) if total_chars else 100.0

    lines = [
        FONT_START_MARKER,
        f"## Font Coverage ({coverage_pct:.1f}%)",
        "",
        f"{covered_chars} / {total_chars} unique characters covered. Languages with missing font sheets or missing/incomplete glyphs (empty or containing template blue):",
        "",
    ]

    if not lang_issues:
        lines.append("All languages have full font glyph coverage.")
        lines.append(FONT_END_MARKER)
        return "\n".join(lines)

    lang_issues.sort(key=lambda item: (-len(item[3]), item[0]))
    lines.extend([
        "| Language | Code | Missing Sheets | Missing Characters | Sample |",
        "| :--- | :--- | ---: | ---: | :--- |",
    ])
    for code, name, m_sheets, m_chars in lang_issues:
        lines.append(
            f"| {escape_md(name)} | `{code}` | {len(m_sheets)} | {len(m_chars)} | {format_char_list(m_chars, limit=30)} |"
        )

    lines.extend([
        "",
        f"<details>",
        f"<summary>Missing / incomplete font sheets ({len(sheet_issues)} sheets)</summary>",
        "",
        "| Font Sheet | Status | Languages | Characters |",
        "| :--- | :--- | :--- | :--- |",
    ])
    for sname in sorted(sheet_issues):
        info = sheet_issues[sname]
        langs_str = ", ".join(f"`{c}`" for c in sorted(info["langs"]))
        lines.append(
            f"| `{sname}` | {info['status']} | {langs_str} | {format_char_list(info['chars'])} |"
        )
    lines.extend([
        "",
        "</details>",
        FONT_END_MARKER,
    ])
    return "\n".join(lines)


def upsert_section(content: str, start_marker: str, end_marker: str, section: str) -> str:
    start_idx = content.find(start_marker)
    end_idx = content.find(end_marker)

    if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
        end_idx += len(end_marker)
        return content[:start_idx] + section + content[end_idx:]

    trimmed = content.rstrip()
    return f"{trimmed}\n\n{section}\n"


def update_readme(readme_path: Path, leaderboard_section: str, font_section: str) -> None:
    content = readme_path.read_text(encoding="utf-8")
    content = upsert_section(content, START_MARKER, END_MARKER, leaderboard_section)
    content = upsert_section(content, FONT_START_MARKER, FONT_END_MARKER, font_section)
    readme_path.write_text(content, encoding="utf-8")


def main() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    parser = argparse.ArgumentParser(
        description="Generate the translation completion leaderboard and font coverage tables for README.md."
    )
    parser.add_argument(
        "--lang-dir",
        type=Path,
        default=repo_root / "assets" / "base" / "lang",
        help="Path to the lang directory.",
    )
    parser.add_argument(
        "--font-dir",
        type=Path,
        default=repo_root / "assets" / "base" / "font",
        help="Path to the font directory.",
    )
    parser.add_argument(
        "--readme",
        type=Path,
        default=repo_root / "README.md",
        help="Path to README.md.",
    )
    parser.add_argument(
        "--base-lang",
        default="en_us",
        help="Reference language code (default: en_us).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the generated markdown instead of updating README.md.",
    )
    args = parser.parse_args()

    leaderboard_section = build_leaderboard_markdown(args.lang_dir, args.base_lang)
    font_section = build_font_coverage_markdown(
        args.lang_dir, args.font_dir, mark_orange=not args.dry_run
    )
    if args.dry_run:
        print(leaderboard_section)
        print()
        print(font_section)
    else:
        update_readme(args.readme, leaderboard_section, font_section)
        print(f"Updated {args.readme}")


if __name__ == "__main__":
    main()
