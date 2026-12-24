# The interface on a bare console

**Question:** The Linux console has 16 colours, one font and no mouse. Does Textual work there?

**Result:** Yes, checked on screen in a virtual machine at 160×50 and in tests at 80×25. Two
adjustments were needed:

- The console shows bold black as dark grey, which was hard to read on the selection bar. The console
  theme uses no bold text there.
- The default theme's colours do not exist on the console, so it has its own theme.

**Choice:** Textual, with a plain text menu that takes over if it fails.
