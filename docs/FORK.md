# What this fork changes

This repository is a fork of [DeusData/codebase-memory-mcp](https://github.com/DeusData/codebase-memory-mcp),
an MCP server written in C. The original server, CBM Lens, the installer and
their documentation were written by the upstream authors. The code is under the
MIT license, and their copyright notice stays in [LICENSE](../LICENSE).

The fork adds a small server written in Python that indexes Python repositories.
I build it together with AI coding assistants.

## Original project and fork

| Part | Origin | Folder |
|---|---|---|
| C server, 17 MCP tools, CBM Lens, installer | upstream | `src/`, `graph-ui/`, `scripts/` |
| Python wrapper that downloads the C server | upstream | `pkg/pypi/src/codebase_memory_mcp/_cli.py` |
| Python MCP server with 9 tools | fork | `pkg/pypi/src/codebase_memory_mcp/python_backend/` |
| `cbm-py`, short commands for the terminal | fork | `python_backend/quick.py` |
| Repository size reports in JSON and Markdown | fork | `health_analyzer/` |

## Short commands

The MCP server answers in JSON, which suits an AI client. `cbm-py` uses the same
index and prints plain text. It does not need a server, a configuration file or
an index step.

| Question | Command |
|---|---|
| Where is this function? | `cbm-py find main` |
| What breaks if I change this file? | `cbm-py impact app.py` |
| How risky are my uncommitted changes? | `cbm-py risk` |
| Which modules are used most? Are there circular imports? | `cbm-py map` |
| Are there syntax errors or very large files? | `cbm-py health` |
| How do I connect VS Code or Claude? | `cbm-py setup vscode` or `cbm-py setup claude` |

All commands read the current folder. Add `--root PATH` for another one and
`--json` for output that a script can read. `setup` only prints the settings; you
paste them into the client's configuration yourself.

`impact` separates files that import the target directly from files that reach it
through another module:

```text
> cbm-py impact worker.py
2 files depend on worker.py
direct    app.py
indirect  tests/test_app.py
```

## How it works

1. `index.py` walks the repository and parses each `.py` file with Python's `ast`
   module. It never runs the code it reads.
2. It stores functions, classes and imports, then matches each import to a file.
   Packages inside folders such as `src/` are matched by their import name. When
   two packages have the same name, the import is left unmatched.
3. `dependency_impact` follows those imports backwards to find affected files.
4. `server.py` gives the results to MCP clients, and `quick.py` prints them.

## Limits

- Only Python files are indexed. The C server supports many more languages.
- The index follows imports, so it does not see modules loaded by name at runtime,
  such as plugins.
- The index stays in memory and is rebuilt for each `cbm-py` command.
- Health and risk scores are simple formulas. They do not replace tests or review.

The larger plan, a full Python version of the server, is in
[PYTHON_MIGRATION.md](PYTHON_MIGRATION.md). It is not finished.

## Install and test

```bash
git clone https://github.com/Stasichek7/Codebase-Memory-MCP1.git
cd Codebase-Memory-MCP1
pip install ./pkg/pypi
cbm-py health
cd pkg/pypi/tests
python -m unittest test_python_backend test_python_quick
```
