import json
from pathlib import Path
import click

START_MARKER = "<!-- LEADERBOARD_START -->"
END_MARKER = "<!-- LEADERBOARD_END -->"
IGNORED_KEYS = {"$schema", "metadata"}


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


def progress_bar(ratio: float, width: int = 10) -> str:
    filled = round(ratio * width)
    return "█" * filled + "░" * (width - filled)


def rank_label(rank: int) -> str:
    return {1: "🥇", 2: "🥈", 3: "🥉"}.get(rank, str(rank))


def escape_md(text: str) -> str:
    return text.replace("|", "\\|")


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


def update_readme(readme_path: Path, section: str) -> None:
    content = readme_path.read_text(encoding="utf-8")
    start_idx = content.find(START_MARKER)
    end_idx = content.find(END_MARKER)

    if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
        end_idx += len(END_MARKER)
        updated = content[:start_idx] + section + content[end_idx:]
    else:
        trimmed = content.rstrip()
        updated = f"{trimmed}\n\n{section}\n"

    readme_path.write_text(updated, encoding="utf-8")


REPO_ROOT = Path(__file__).resolve().parents[3]


@click.command()
@click.option(
    "--lang-dir",
    type=click.Path(path_type=Path, file_okay=False, exists=True),
    default=REPO_ROOT / "assets" / "base" / "lang",
    show_default=True,
    help="Path to the lang directory.",
)
@click.option(
    "--readme",
    type=click.Path(path_type=Path, dir_okay=False, exists=True),
    default=REPO_ROOT / "README.md",
    show_default=True,
    help="Path to README.md.",
)
@click.option(
    "--base-lang",
    default="en_us",
    show_default=True,
    help="Reference language code.",
)
@click.option(
    "--dry-run",
    is_flag=True,
    default=False,
    help="Print the generated markdown instead of updating README.md.",
)
def main(lang_dir: Path, readme: Path, base_lang: str, dry_run: bool) -> None:
    """Generate the translation completion leaderboard for README.md."""
    section = build_leaderboard_markdown(lang_dir, base_lang)
    if dry_run:
        click.echo(section)
    else:
        update_readme(readme, section)
        click.echo(f"Updated {readme}")


if __name__ == "__main__":
    main()
