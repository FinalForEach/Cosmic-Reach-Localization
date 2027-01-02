import json
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
LANG_DIR = SCRIPT_DIR.parent / "lang"

METADATA_OVERRIDE = {
    "type": "object",
    "description": "Special metadata property for the language",
    "additionalProperties": False,
    "properties": {
        "name": {
            "type": "string",
            "description": "The language's name shown in the language menu"
        },
        "fallbacks": {
            "type": "array",
            "items": {
                "type": "string"
            },
            "uniqueItems": True,
            "minItems": 0,
            "maxItems": 4,
            "description": "The language codes from which translations can be pulled from if missing keys in this file."
        }
    },
    "required": [
        "name"
    ]
}

SCHEMA_SPECS = [
    {
        "input": LANG_DIR / "en_us" / "game.json",
        "output": LANG_DIR / "game.schema.json",
        "predefined": {
            "$id": "https://raw.githubusercontent.com/FinalForEach/Cosmic-Reach-Localization/master/assets/base/lang/game.schema.json",
            "title": "Cosmic Reach language (game.json)",
            "description": "FinalForEach's Cosmic Reach game localization language schema for game.json",
            "additionalProperties": False,
        },
        "metadata_override": True,
    },
    {
        "input": LANG_DIR / "en_us" / "controls.json",
        "output": LANG_DIR / "controls.schema.json",
        "predefined": {
            "$id": "https://raw.githubusercontent.com/FinalForEach/Cosmic-Reach-Localization/master/assets/base/lang/controls.schema.json",
            "title": "Cosmic Reach language (controls.json)",
            "description": "FinalForEach's Cosmic Reach game localization language schema for controls.json",
            "additionalProperties": False,
        },
        "metadata_override": False,
    },
    {
        "input": LANG_DIR / "en_us" / "key_names.json",
        "output": LANG_DIR / "key_names.schema.json",
        "predefined": {
            "$id": "https://raw.githubusercontent.com/FinalForEach/Cosmic-Reach-Localization/master/assets/base/lang/key_names.schema.json",
            "title": "Cosmic Reach language (key_names.json)",
            "description": "FinalForEach's Cosmic Reach game localization language schema for key_names.json",
            "additionalProperties": False,
        },
        "metadata_override": False,
    },
]


def infer_schema(value):
    if isinstance(value, dict):
        props = {k: infer_schema(v) for k, v in value.items()}
        return {
            "type": "object",
            "properties": props,
            "minProperties": len(props)
        }
    if isinstance(value, list):
        return {
            "type": "array",
            "items": infer_schema(value[0]) if value else {}
        }
    if isinstance(value, bool):  return {"type": "boolean"}
    if isinstance(value, int):   return {"type": "integer"}
    if isinstance(value, float): return {"type": "number"}
    if value is None:            return {"type": "null"}
    return {"type": "string"}


def main():
    for spec in SCHEMA_SPECS:
        with spec["input"].open("r", encoding="utf-8") as f:
            data = json.load(f)

        schema = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            **spec["predefined"],
            **infer_schema(data),
        }

        if spec["metadata_override"]:
            schema["properties"]["metadata"] = METADATA_OVERRIDE

        with spec["output"].open("w", encoding="utf-8") as f:
            json.dump(schema, f, indent=2)


if __name__ == "__main__":
    main()
