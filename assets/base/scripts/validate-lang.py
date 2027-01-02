import argparse
import json
import os
import re
import sys


def find_key_line(content, key):
    pattern = re.compile(rf'"{re.escape(key)}"\s*:')
    for lineno, line in enumerate(content.splitlines(), start=1):
        if pattern.search(line):
            return lineno
    return None


def validate_file(file_path):
    filename = os.path.basename(file_path)
    try:
        with open(file_path, 'r', encoding='utf-8') as file:
            content = file.read()
        data = json.loads(content)
    except json.JSONDecodeError as e:
        return [(file_path, e.lineno, str(e))]
    except FileNotFoundError:
        return [(file_path, None, "File not found")]

    errors = []
    if not filename.endswith(".schema.json") and not filename.startswith("base_") and isinstance(data, dict):
        for key in data:
            if isinstance(key, str) and key.startswith("base:"):
                line = find_key_line(content, key)
                errors.append((
                    file_path,
                    line,
                    f"Key '{key}' starts with 'base:' and is not allowed in '{filename}' (only allowed in 'base_*.json' files)",
                ))
    return errors


def validate_json_in_directory(directory):
    errors = []
    for root, _, files in os.walk(directory):
        for file in files:
            if file.endswith(".json"):
                file_path = os.path.join(root, file)
                errors.extend(validate_file(file_path))
    errors.sort(key=lambda item: (item[0], item[1] or 0, item[2]))
    return errors


def main():
    parser = argparse.ArgumentParser(description="Validate localization JSON files.")
    parser.add_argument('directory_path', nargs='?', default='.')
    parser.add_argument('--github', action='store_true', default=False, help="Emit GitHub Actions error annotations")
    args = parser.parse_args()

    errors = validate_json_in_directory(args.directory_path)
    if len(errors) == 0:
        print("Language files are valid!")
    else:
        for path, line, reason in errors:
            rel_path = os.path.relpath(path)
            if args.github:
                if line:
                    print(f"::error file={rel_path},line={line}::{reason}")
                else:
                    print(f"::error file={rel_path}::{reason}")
            else:
                if line:
                    print(f"{path}:{line}: {reason}")
                else:
                    print(f"{path}: {reason}")
        print("Language files are NOT valid!")
        sys.exit(1)


if __name__ == "__main__":
    main()
