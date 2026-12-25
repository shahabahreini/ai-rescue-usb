# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

import json
import os
import re
import subprocess
import sys
import tomllib
from dataclasses import replace
from pathlib import Path

import pytest

from rescuebuild.config.presets import load_preset
from rescuebuild.config.schema import BuildConfig, Compression
from rescuebuild.image.packages import merge_packages, read_list
from rescuebuild.image.policies import policy_files
from rescuebuild.image.profile import prepare_profile
from rescuebuild.project import load_defaults, project_root

ROOT = project_root()


def make_releng(folder: Path) -> Path:
    """The parts of releng that the build touches."""
    releng = folder / "releng"
    airootfs = releng / "airootfs"
    for name in read_list(ROOT / "profile/paths.remove"):
        path = airootfs / name
        if path.suffix or name.startswith("usr/"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("releng")
        else:
            path.mkdir(parents=True, exist_ok=True)
    (airootfs / "etc").mkdir(exist_ok=True)
    (airootfs / "etc/localtime").symlink_to("/usr/share/zoneinfo/UTC")
    removed = read_list(ROOT / "profile/packages.remove")
    (releng / "packages.x86_64").write_text("\n".join(["base", "linux", "tmux", *removed]))
    (releng / "pacman.conf").write_text(
        "[options]\nSigLevel = Required DatabaseOptional\n"
        "[core]\nInclude = /etc/pacman.d/mirrorlist\n[extra]\nInclude = /etc/pacman.d/mirrorlist\n"
    )
    (releng / "profiledef.sh").write_text(
        'iso_name="archlinux"\nfile_permissions=(\n  ["/etc/shadow"]="0:0:400"\n'
        '  ["/root/.automated_script.sh"]="0:0:755"\n'
        '  ["/usr/local/bin/Installation_guide"]="0:0:755"\n)\n'
    )
    entries = releng / "efiboot/loader/entries"
    entries.mkdir(parents=True)
    entry = "title Arch\nsort-key 01\noptions archisobasedir=%INSTALL_DIR% %KERNEL_PARAMS%\n"
    (entries / "01-archiso-linux.conf").write_text(entry)
    (entries / "02-archiso-speech-linux.conf").write_text(entry)
    menu = releng / "syslinux"
    menu.mkdir()
    (menu / "archiso_sys-linux.cfg").write_text("LABEL arch\n")
    (menu / "archiso_head.cfg").write_text("MENU TITLE Arch Linux\n")
    return releng


@pytest.fixture
def build(tmp_path):
    def run(config: BuildConfig) -> Path:
        destination = tmp_path / "profile"
        prepare_profile(make_releng(tmp_path), ROOT, config, load_defaults(), destination)
        return destination

    return run


def packages(profile: Path) -> set[str]:
    return set((profile / "packages.x86_64").read_text().split())


def test_minimal_has_no_agent_and_no_policy(build):
    profile = build(load_preset("minimal"))
    assert not packages(profile) & {"openai-codex", "opencode", "llama-cpp", "cloud-init", "iwd"}
    for name in ("claude-code", "codex", "opencode"):
        assert not (profile / "airootfs/etc" / name).exists()
    manifest = json.loads((profile / "airootfs/etc/rescue/image.json").read_text())
    assert manifest["agents"] == manifest["downloadable_agents"] == []


def test_standard_has_the_agents_and_their_policies(build):
    profile = build(load_preset("standard"))
    assert {"openai-codex", "opencode"} <= packages(profile)
    etc = profile / "airootfs/etc"
    assert json.loads((etc / "claude-code/managed-settings.json").read_text())
    assert tomllib.loads((etc / "codex/requirements.toml").read_text())
    assert '"read", "propose"' in (etc / "codex/rules/rescue.rules").read_text()
    assert json.loads((etc / "opencode/opencode.json").read_text())


def test_everything_comes_from_the_dated_archive(build):
    text = (build(replace(BuildConfig(), snapshot="2026-12-10")) / "pacman.conf").read_text()
    assert text.count("archive.archlinux.org/repos/2026/12/10/$repo") == 2
    assert "mirrorlist" not in text
    assert "SigLevel = Required" in text


def test_releng_leftovers_are_gone(build):
    airootfs = build(BuildConfig()) / "airootfs"
    for name in read_list(ROOT / "profile/paths.remove"):
        assert not (airootfs / name).exists(), name


def test_root_password_login_is_off_and_ssh_needs_a_key(build):
    airootfs = build(BuildConfig()) / "airootfs"
    assert (
        "PasswordAuthentication no"
        in (airootfs / "etc/ssh/sshd_config.d/10-rescue.conf").read_text()
    )
    assert not (airootfs / "root/.ssh").exists()
    assert not os.path.lexists(airootfs / "etc/systemd/system/multi-user.target.wants/sshd.service")


def test_an_ssh_key_turns_remote_access_on(build):
    airootfs = build(replace(BuildConfig(), ssh_key="ssh-ed25519 AAAA me")) / "airootfs"
    assert (airootfs / "root/.ssh/authorized_keys").read_text() == "ssh-ed25519 AAAA me\n"
    assert os.path.lexists(airootfs / "etc/systemd/system/multi-user.target.wants/sshd.service")


def test_boot_menus_have_an_entry_for_little_ram(build):
    profile = build(BuildConfig())
    low = (profile / "efiboot/loader/entries/02-rescue-lowmem.conf").read_text()
    assert "copytoram=n" in low
    main = (profile / "efiboot/loader/entries/01-archiso-linux.conf").read_text()
    assert "copytoram" not in main
    assert (profile / "syslinux/archiso_sys-linux.cfg").read_text().count("copytoram=n") == 1


def test_profiledef_is_valid_shell_with_our_values(build):
    profile = build(replace(BuildConfig(), compression=Compression.FAST))
    script = (
        f'declare -A file_permissions; source "{profile}/profiledef.sh"; '
        'echo "$iso_label ${airootfs_image_tool_options[1]} ${file_permissions[/etc/shadow]}"'
    )
    bash = next((p for p in ("/opt/homebrew/bin/bash", "/usr/bin/bash") if Path(p).exists()), None)
    if bash is None:
        pytest.skip("needs bash 4 or newer")
    out = subprocess.run([bash, "-c", script], capture_output=True, text=True, check=True).stdout
    assert out.split() == ["RESCUE_20261223", "zstd", "0:0:400"]


def test_the_runtime_archive_starts(build):
    archive = build(BuildConfig()) / "airootfs/usr/local/lib/rescue/rescuekit.pyz"
    done = subprocess.run(
        [sys.executable, "-I", str(archive), "--version"], capture_output=True, text=True
    )
    assert done.returncode == 0, done.stderr


def test_an_unknown_removed_package_stops_the_build():
    with pytest.raises(ValueError, match="releng lacks"):
        merge_packages(["base"], [], ["gone"], BuildConfig())


def test_the_local_model_is_the_default_only_when_present():
    with_model = json.loads(policy_files(("opencode",), "M")["etc/opencode/opencode.json"])
    assert with_model["model"] == "local/rescue"
    assert "model" not in json.loads(policy_files(("opencode",), "")["etc/opencode/opencode.json"])


def test_opencode_asks_before_everything_else():
    rules = json.loads(policy_files(("opencode",), "")["etc/opencode/opencode.json"])["permissions"]
    # The last matching rule wins, so the general rules must come first.
    assert [rule["effect"] for rule in rules] == ["ask", "ask", "allow", "allow"]


def test_the_privileged_code_does_not_import_the_interface():
    code = (
        "import sys, rescuekit.broker.server, rescuekit.repair.approval, rescuekit.disks.storage;"
        "sys.exit(any(name.split('.')[0] in {'textual', 'rich'} for name in sys.modules))"
    )
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


def test_no_service_waits_for_a_network_at_startup(build):
    """They would keep a PC without internet from ever finishing its start."""
    units = build(load_preset("offline")) / "airootfs/etc/systemd/system"
    for name in ("systemd-time-wait-sync.service", "systemd-networkd-wait-online.service"):
        assert (units / name).readlink() == Path("/dev/null")


def test_services_that_cannot_work_here_are_masked():
    unit = ROOT / "profile/airootfs/etc/systemd/system/systemd-loop@.service"
    assert unit.readlink() == Path("/dev/null")


def test_the_credit_is_in_the_image_and_on_the_screen(build):
    from rescuekit.tui.views.system import CREDIT

    airootfs = build(load_preset("standard")) / "airootfs"
    notice = (airootfs / "usr/share/licenses/rescue-usb/NOTICE").read_text()
    for text in (notice, CREDIT, (airootfs / "etc/motd").read_text()):
        assert "Shahab Bahreini" in text
        assert "https://github.com/shahabahreini/ai-rescue-usb" in text


def test_every_source_file_names_the_licence_terms():
    root = Path(__file__).parents[2]
    for folder in ("src", "container", "scripts"):
        for path in (root / folder).rglob("*.py"):
            assert "see NOTICE" in path.read_text()[:300], path


def test_the_website_builds_and_its_links_exist(monkeypatch):
    import runpy

    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    site = runpy.run_path(str(ROOT / "scripts/build_site.py"))
    pages = {page.path: site["render_page"](page, "0") for page in site["PAGES"]}
    assert len(site["questions"]()) >= 5
    for page in site["PAGES"]:
        assert len(page.description) <= 200
        assert pages[page.path].count("<h1>") == 1
    problems = pages["startup-problems/"]
    for target in re.findall(r'href="#([^"]+)"', problems):
        assert f'id="{target}"' in problems, target
    # The titles promise a number of problems.
    from rescuekit.playbooks import all_playbooks

    count = str(len(all_playbooks()))
    for name in ("README.md", "llms.txt", "CHANGELOG.md", "scripts/build_site.py"):
        assert count in (ROOT / name).read_text(), name
