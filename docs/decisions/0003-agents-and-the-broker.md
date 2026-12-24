# Agents and the broker

**Question:** An agent reads the broken PC through a Unix socket. Do the agents' own sandboxes and
permission systems allow that, and nothing more?

**Tried:** the real programs in the image, as the unprivileged user, with a pretend AI service that asks
them to run a command.

| Agent | `rescue read lsblk` | Any other command |
| --- | --- | --- |
| Codex 0.180.0 | **Failed**: its sandbox blocks Unix sockets. Works with the rule below | Runs in its read-only sandbox |
| OpenCode 2.6.7 | Works | Asks first |
| Claude Code (stable) | Works | Asks first |

**Choice:** keep the socket. `/etc/codex/rules/rescue.rules` lets Codex run `rescue read` and
`rescue propose` outside its sandbox. The operating system still limits both, because the sandbox is only
a second layer.

The self-test repeats this for Codex and OpenCode on every image, because a new version could change it.
