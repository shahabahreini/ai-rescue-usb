# Changelog

## 0.1.0

The first public version. **Tested in virtual machines, not yet on physical PCs.**

- Rescue menu for a plain text console: diagnosis, disks, network, assistants, repairs and shell.
- 114 known startup problems, 20 of them with a repair that was proven in virtual machines.
- Codex and OpenCode in the `standard` image. Claude Code downloads after boot. The `offline` image adds a
  local model, and you build it yourself.
- Every disk is read-only until a person approves the exact command. A backup is made first.
- GPL-3.0-or-later, with a credit requirement for everyone who passes it on.
- Builder for Linux and macOS, with a wizard and a command line.

Turn Secure Boot off to start from the stick.
