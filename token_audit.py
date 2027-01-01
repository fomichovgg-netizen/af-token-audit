"""Audit a bounded, single-file design-token contract using only the standard library."""
import argparse
from dataclasses import dataclass
from decimal import Decimal
import json
from pathlib import Path
import re
import sys

MAX_BYTES = 4 * 1024 * 1024
MAX_DEPTH = 64
META = {"$description", "$extensions", "$deprecated", "$schema"}
ALIAS = re.compile(r"\{([^{}]+)\}")


class Invalid(ValueError):
    """The input is invalid, unreadable, or outside this tool's documented subset."""


def pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise Invalid(f"duplicate key: {key!r}")
        result[key] = value
    return result


def nonfinite(value):
    raise Invalid(f"non-finite number: {value}")


def load(path):
    with open(path, "rb") as fh:
        data = fh.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise Invalid("file is larger than 4 MiB")
    try:
        doc = json.loads(data.decode("utf-8-sig"), object_pairs_hook=pairs,
                         parse_float=Decimal, parse_int=Decimal, parse_constant=nonfinite)
    except RecursionError as exc:
        raise Invalid("JSON nesting exceeds parser limit") from exc
    return collect(doc)


def literal(obj, loc, depth=0):
    """Typed immutable comparison key: no bool/number conflation or float rounding."""
    if depth > MAX_DEPTH:
        raise Invalid(f"{loc}: value nesting exceeds {MAX_DEPTH}")
    if isinstance(obj, dict):
        if "$ref" in obj:
            raise Invalid(f"{loc}: JSON Pointer references are not supported")
        return ("object", tuple((k, literal(v, loc, depth + 1)) for k, v in sorted(obj.items())))
    if isinstance(obj, list):
        return ("array", tuple(literal(v, loc, depth + 1) for v in obj))
    if isinstance(obj, bool):
        return ("boolean", obj)
    if obj is None:
        return ("null", None)
    if isinstance(obj, str):
        if ALIAS.fullmatch(obj):
            raise Invalid(f"{loc}: nested component aliases are not supported")
        return ("string", obj)
    return ("number", obj)


@dataclass(frozen=True)
class Token:
    kind: str | None
    ref: str | None
    key: tuple | None


def collect(doc):
    if not isinstance(doc, dict):
        raise Invalid("root must be an object")
    tokens = {}

    def walk(node, path, parent_kind, depth):
        where = path or "<root>"
        if depth > MAX_DEPTH:
            raise Invalid(f"{where}: group nesting exceeds {MAX_DEPTH}")
        if not isinstance(node, dict):
            raise Invalid(f"{where}: expected a group or a token object")
        kind = node.get("$type", parent_kind)
        if "$type" in node and (not isinstance(kind, str) or not kind.strip()):
            raise Invalid(f"{where}: $type must be a non-empty string")
        is_token = "$value" in node
        for key in sorted(node):
            if key in META or key in {"$type", "$value"}:
                continue
            if key.startswith("$"):
                raise Invalid(f"{where}: unsupported property {key!r}")
            if is_token:
                raise Invalid(f"{where}: a token cannot also have child {key!r}")
            if not key.strip() or any(ch in key for ch in ".{}") or any(ord(ch) < 32 for ch in key):
                raise Invalid(f"{where}: ambiguous or empty path segment {key!r}")
            walk(node[key], f"{path}.{key}" if path else key, kind, depth + 1)
        if is_token:
            if not path:
                raise Invalid("root must be a group, not a token")
            val = node["$value"]
            match = ALIAS.fullmatch(val) if isinstance(val, str) else None
            if match:
                tokens[path] = Token(kind, match[1], None)
            else:
                if not kind:
                    raise Invalid(f"{path}: literal has no explicit or inherited $type")
                tokens[path] = Token(kind, None, literal(val, path))

    walk(doc, "", None, 0)
    return tokens


def resolve(tokens):
    """Resolve whole-token aliases iteratively; no recursion on long alias chains."""
    resolved = {}
    for name in sorted(tokens):
        chain, seen = [], set()
        here = name
        while here not in resolved:
            if here in seen:
                cycle = chain[chain.index(here):] + [here]
                raise Invalid("alias cycle: " + " -> ".join(cycle))
            if here not in tokens:
                raise Invalid(f"{chain[-1]}: missing alias target {here!r}")
            seen.add(here)
            entry = tokens[here]
            if entry.ref is None:
                resolved[here] = (entry.kind, entry.key)
                break
            chain.append(here)
            here = entry.ref
        for alias in reversed(chain):
            entry = tokens[alias]
            kind, key = resolved[entry.ref]
            if entry.kind is not None and entry.kind != kind:
                raise Invalid(f"{alias}: declared type {entry.kind!r} conflicts with {entry.ref} ({kind!r})")
            resolved[alias] = (kind, key)
    return resolved


def diff(old, new):
    """Compare the public effective contract, not JSON order or the spelling of aliases."""
    changes = []
    for path in sorted(old.keys() | new.keys()):
        if path not in new:
            changes.append({"path": path, "change": "removed", "breaking": True})
        elif path not in old:
            changes.append({"path": path, "change": "added", "breaking": False})
        elif old[path][0] != new[path][0]:
            changes.append({"path": path, "change": "type", "breaking": True,
                            "from": old[path][0], "to": new[path][0]})
        elif old[path][1] != new[path][1]:
            changes.append({"path": path, "change": "value", "breaking": False})
    return changes


def main(args=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    check = sub.add_parser("check", help="validate a token document and its aliases")
    check.add_argument("file", type=Path)
    compare = sub.add_parser("diff", help="compare two effective token contracts")
    compare.add_argument("old", type=Path)
    compare.add_argument("new", type=Path)
    compare.add_argument("--fail-on", choices=("breaking", "any", "never"), default="breaking")
    trace = sub.add_parser("trace", help="show where one token gets its effective value")
    trace.add_argument("file", type=Path)
    trace.add_argument("token", help="exact dot-separated token path")
    for p in (check, compare, trace):
        p.add_argument("--json", action="store_true", help="emit one JSON object")
    opts = cli.parse_args(args)
    source = "input"
    try:
        if opts.action == "check":
            tokens = load(opts.file)
            resolved = resolve(tokens)
            result = {"ok": True, "tokens": len(resolved),
                      "aliases": sum(entry.ref is not None for entry in tokens.values())}
            message = f"OK: {result['tokens']} tokens, {result['aliases']} aliases"
            status = 0
        elif opts.action == "trace":
            tokens = load(opts.file)
            resolved = resolve(tokens)
            if opts.token not in tokens:
                raise Invalid(f"unknown token: {opts.token!r}")
            # resolve() above has already checked every target, type and cycle.
            chain = [opts.token]
            while (target := tokens[chain[-1]].ref) is not None:
                chain.append(target)
            kind = resolved[opts.token][0]
            result = {"ok": True, "token": opts.token, "chain": chain,
                      "origin": chain[-1], "type": kind}
            message = " -> ".join(chain) + f" ({kind})"
            status = 0
        else:
            source = "old"
            old = resolve(load(opts.old))
            source = "new"
            new = resolve(load(opts.new))
            changes = diff(old, new)
            breaking = sum(change["breaking"] for change in changes)
            status = int(bool(changes) if opts.fail_on == "any" else bool(breaking) if opts.fail_on == "breaking" else False)
            result = {"ok": True, "oldTokens": len(old), "newTokens": len(new),
                      "breaking": breaking, "changes": changes}
            message = "\n".join(f"{c['change']:8s} {c['path']}" for c in changes)
            message = (message + "\n" if message else "") + f"{len(changes)} changes, {breaking} breaking"
    except (ValueError, OSError, ArithmeticError) as exc:
        result = {"ok": False, "source": source, "error": str(exc)}
        message = f"{source}: {exc}"
        status = 2
    if opts.json:
        print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    else:
        stream = sys.stderr if status == 2 else sys.stdout
        # A local path or token might include non-ASCII text on a legacy terminal.
        print(message.encode(stream.encoding or "utf-8", "backslashreplace").decode(stream.encoding or "utf-8"), file=stream)
    return status


if __name__ == "__main__":
    sys.exit(main())
