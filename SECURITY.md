# Security

**Report a weakness privately** with
[GitHub's form](https://github.com/shahabahreini/ai-rescue-usb/security/advisories/new). Please do not open
a public issue for it. This is a small project without a fixed response time. Only the latest release gets
fixes.

## What counts

Anything that lets an assistant, or text on a broken disk:

- write to a disk without a person's approval, or to another disk than the approved one
- change a command after it was shown, or hide part of it
- read password files or private keys through the rescue tools
- become root

## What is already known

- A person can approve a harmful command for the right disk.
- A repair that runs inside the broken system trusts the programs on it. The review screen warns about this.
- Someone at the keyboard has a root shell. The stick protects disks from the assistant, not from its user.
- What an assistant reads goes to its provider. Removing personal data from it is done as well as possible,
  not perfectly.

[The architecture](docs/architecture.md) describes the layers.
