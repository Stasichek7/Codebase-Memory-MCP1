"""Short, readable commands over the Python repository index.

The MCP server answers in JSON for AI clients. These commands use the same
index and answer in plain text for people.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from .index import RepositoryIndex


def _files(count):
    return "1 file depends" if count == 1 else "{} files depend".format(count)


def _changed_files(root):
    """Return changed and new Python paths, relative to root."""
    commands = (
        ["diff", "--name-only", "--relative", "--diff-filter=d", "-z", "HEAD", "--", "*.py"],
        ["ls-files", "--others", "--exclude-standard", "-z", "--", "*.py"],
    )
    paths = set()
    for command in commands:
        try:
            result = subprocess.run(
                ["git", *command], cwd=str(root), check=True, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise ValueError(
                "could not read changes from git; name the files: risk FILE [FILE ...]"
            ) from error
        paths.update(result.stdout.decode("utf-8", "surrogateescape").split("\0"))
    return sorted(path for path in paths if path)


def _health(index, args):
    result = index.repository_health()
    lines = [
        "{}: {} Python files, {} lines, {} functions and classes".format(
            result["repository"], result["python_files"], result["lines"], result["symbols"]
        ),
        "score {}/100 (counts syntax errors, large files and warnings only)".format(
            result["health_score"]
        ),
    ]
    lines += ["syntax error  {}: {}".format(item["path"], item["error"]) for item in result["syntax_errors"]]
    lines += ["large file    {}: {} lines".format(item["path"], item["lines"]) for item in result["large_files"]]
    lines += ["warning       {}".format(item) for item in result["warnings"]]
    return result, lines, 0


def _find(index, args):
    matches = index.search_symbols(args.name, args.limit)
    lines = [
        "{}:{}  {}  {}".format(item["path"], item["line"], item["kind"], item["qualified_name"])
        for item in matches
    ]
    if not matches:
        lines = ["No function or class matches {!r}".format(args.name)]
    return {"matches": matches}, lines, 0 if matches else 1


def _impact(index, args):
    result = index.dependency_impact(args.file)
    direct = result["direct_dependents"]
    indirect = [path for path in result["transitive_dependents"] if path not in direct]
    lines = ["{} on {}".format(_files(result["count"]), result["path"])]
    lines += ["direct    {}".format(path) for path in direct]
    lines += ["indirect  {}".format(path) for path in indirect]
    return result, lines, 0


def _map(index, args):
    result = index.architecture_map(200)
    lines = ["{} modules, {} local imports, {} circular import groups".format(
        result["total_modules"], result["total_edges"],
        "50+" if result["cycles_truncated"] else len(result["cycles"]),
    )]
    if result["truncated"]:
        lines.append("only the first 200 modules by path are ranked")
    ranked = sorted(result["modules"], key=lambda item: (-item["fan_in"], item["path"]))
    lines += [
        "used by {:>3}  {}".format(item["fan_in"], item["path"])
        for item in ranked[:10] if item["fan_in"]
    ]
    lines += ["cycle  {}".format(", ".join(cycle)) for cycle in result["cycles"]]
    return result, lines, 0


def _risk(index, args):
    paths = args.files
    if not paths:
        paths = [path for path in _changed_files(index.root) if path in index.files]
    if not paths:
        return {"changed_files": []}, ["No changed Python files"], 0
    result = index.change_risk(paths)
    lines = ["{} risk ({}/100, heuristic)".format(result["risk_level"], result["risk_score"])]
    lines += ["changed   {}".format(path) for path in result["changed_files"]]
    lines += ["affected  {}".format(path) for path in result["impacted_files"]]
    lines += ["run test  {}".format(path) for path in result["impacted_tests"]]
    return result, lines, 0


def _setup(root, client):
    command = [sys.executable, "-m", "codebase_memory_mcp.python_backend.server", "--root", str(root)]
    server = {"command": command[0], "args": command[1:]}
    if client == "vscode":
        return {"servers": {"codebase-memory-python": dict(server, type="stdio")}}
    return {"mcpServers": {"codebase-memory-python": server}}


def _parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", type=Path, default=Path("."), help="repository to read (default: current folder)")
    common.add_argument("--json", action="store_true", help="print JSON instead of text")
    parser = argparse.ArgumentParser(prog="cbm-py", description="Ask short questions about a Python repository.")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")
    commands.required = True

    def add(name, handler, text):
        command = commands.add_parser(name, parents=[common], help=text, description=text)
        command.set_defaults(handler=handler)
        return command

    add("health", _health, "show size, syntax errors and large files")
    find = add("find", _find, "find a function or class by name")
    find.add_argument("name")
    find.add_argument("--limit", type=int, default=20)
    add("impact", _impact, "list files that depend on a file").add_argument("file")
    add("map", _map, "show the most used modules and circular imports")
    add("risk", _risk, "estimate review risk of changed files").add_argument(
        "files", nargs="*", help="files to check (default: changes since the last git commit)"
    )
    add("setup", None, "print MCP settings for a client").add_argument("client", choices=["vscode", "claude"])
    return parser


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    args = _parser().parse_args(argv)
    try:
        root = args.root.expanduser().resolve()
        if not root.is_dir():
            raise ValueError("folder not found: {}".format(root))
        if args.command == "setup":
            print(json.dumps(_setup(root, args.client), indent=2))
            return 0
        result, lines, code = args.handler(RepositoryIndex(root), args)
    except (OSError, ValueError) as error:
        print("cbm-py: {}".format(error), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2) if args.json else "\n".join(lines))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
