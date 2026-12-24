# Login on a console

**Question:** The stick has no browser. Can a person log in?

| Agent | Way |
| --- | --- |
| Codex | `codex login --device-auth` shows an address and a code for a phone. Must be allowed in the ChatGPT security settings first |
| Claude Code | `claude auth login` shows an address and asks for the code that the page returns |
| OpenCode | `opencode auth login` asks for a provider and its key |

An API key can be typed in the menu for all three. The commands exist in the versions that were tested.

**Not tested:** a complete login, because it needs a personal account. Do this once by hand before a
release.
