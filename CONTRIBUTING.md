# Contributing

## The most useful thing: tell us how it did on a real PC

The repairs were tested in virtual machines, not on physical PCs. Open a
[PC report](https://github.com/shahabahreini/ai-rescue-usb/issues/new?template=pc_report.yml), also if
everything worked. **Read the diagnostic report before you attach it**: names, addresses and serial
numbers are removed, but file contents can be personal.

## Change something

1. Read [the architecture](docs/architecture.md). It has a table of where to add a check, a known problem,
   a distribution or an assistant.
2. Install [uv](https://docs.astral.sh/uv/) and run the checks:

   ```sh
   uv run ruff check src tests container scripts && uv run ruff format --check src tests container scripts
   uv run mypy
   uv run pytest
   ```

3. Open a pull request that does one thing, and say what you tested and what you did not.

**A new startup problem** is one entry in a TOML file in `src/rescuekit/playbooks/`. It needs a source, and
starts as `assisted` or `diagnose`. It becomes `tested` when a virtual machine test breaks a system that
way, repairs it and starts it again.

**A change that weakens a safety layer** needs a very good reason. Open an issue first.

Contributions are under GPL-3.0-or-later with the credit terms in [NOTICE](NOTICE), like the project. New
source files start with the same three lines as the others.
