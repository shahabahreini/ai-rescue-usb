# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Disks and their lock state. Selecting a system mounts it read-only."""

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.widgets import DataTable, Static

from rescuekit.core.errors import RescueError
from rescuekit.core.models import BlockDevice
from rescuekit.core.paths import TARGET_ROOT
from rescuekit.core.text import human_size, visible
from rescuekit.diagnostics import smart
from rescuekit.diagnostics.report import collect_report, write_report
from rescuekit.disks.devices import (
    ancestors,
    find_boot_device,
    get_device,
    list_block_devices,
    physical_disks,
)
from rescuekit.disks.unlock import activate_volumes, is_encrypted, open_encrypted
from rescuekit.systems.selection import deselect, select
from rescuekit.tui.dialogs import ConfirmDialog, TextDialog
from rescuekit.tui.views.base import View

_CONTENTS = {
    "crypto_LUKS": "encrypted (LUKS)",
    "BitLocker": "encrypted (BitLocker)",
    "LVM2_member": "LVM",
    "linux_raid_member": "RAID member",
}


class DisksView(View):
    TITLE = "Disks"
    BINDINGS = [
        Binding("u", "unlock", "Unlock"),
        Binding("v", "volumes", "Find LVM/RAID"),
        Binding("x", "release", "Deselect"),
        Binding("r", "reload", "Refresh"),
    ]
    DEFAULT_CSS = "DisksView DataTable { height: 1fr; }"

    def compose(self) -> ComposeResult:
        yield Static("Press Enter on a partition to select the system to repair.")
        yield Static("", classes="message")
        yield DataTable(cursor_type="row", zebra_stripes=False)

    def on_mount(self) -> None:
        self.query_one(DataTable).add_columns("Device", "State", "Size", "Contents", "Label")

    def refresh_data(self) -> None:
        self.in_background("Reading the disks", self._load, self._show)

    def action_reload(self) -> None:
        self.refresh_data()

    @staticmethod
    def _load() -> tuple[list[BlockDevice], str]:
        devices = list_block_devices()
        boot = find_boot_device(devices)
        return devices, boot.path if boot else ""

    def _show(self, loaded: tuple[list[BlockDevice], str]) -> None:
        devices, boot = loaded
        table = self.query_one(DataTable)
        row = table.cursor_row
        table.clear()
        for device in devices:
            depth = len(ancestors(device, devices))
            on_stick = boot in {disk.path for disk in physical_disks(device, devices)}
            state = "locked" if device.read_only else "WRITABLE"
            if str(TARGET_ROOT) in device.mountpoints:
                state = "SELECTED"
            elif on_stick:
                state = "rescue stick"
            table.add_row(
                "  " * min(depth, 3) + device.name,
                state,
                human_size(device.size),
                _CONTENTS.get(device.fstype, device.fstype or device.model or device.kind),
                visible(device.label)[:16],
                key=device.path,
            )
        table.move_cursor(row=row)

    def _selected(self) -> BlockDevice | None:
        table = self.query_one(DataTable)
        if not table.row_count:
            return None
        key = table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value
        try:
            return get_device(str(key))
        except RescueError as error:
            self.say(str(error), "error")
            return None

    @on(DataTable.RowSelected)
    def _choose(self) -> None:
        device = self._selected()
        if device is None:
            return
        if is_encrypted(device):
            self.action_unlock()
            return
        failing = [
            disk.path
            for disk in physical_disks(device, list_block_devices())
            if smart.is_failing(smart.read_smart(disk.path))
        ]
        if not failing:
            self._mount(device)
            return

        def answered(proceed: bool | None) -> None:
            if proceed:
                self._mount(device)

        text = (
            f"{', '.join(failing)} reports that it is failing. Reading it can make it worse.\n"
            "Copy it with ddrescue to another disk first, from the root shell."
        )
        self.app.push_screen(ConfirmDialog("Failing disk", text, "Read it anyway"), answered)

    def _mount(self, device: BlockDevice) -> None:
        def work() -> tuple[list[BlockDevice], str]:
            select(device)
            self.progress("Updating the report")
            write_report(collect_report())
            return self._load()

        self.in_background(f"Selecting {device.path}", work, self._show)

    def action_release(self) -> None:
        def work() -> tuple[list[BlockDevice], str]:
            deselect()
            return self._load()

        self.in_background("Deselecting", work, self._show)

    def action_volumes(self) -> None:
        def work() -> tuple[list[BlockDevice], str]:
            activate_volumes()
            return self._load()

        self.in_background("Looking for LVM volumes and RAID arrays", work, self._show)

    def action_unlock(self) -> None:
        device = self._selected()
        if device is None:
            return
        if not is_encrypted(device):
            self.say("This device is not encrypted.", "warning")
            return
        what = "BitLocker recovery key" if device.fstype == "BitLocker" else "passphrase"

        def answered(secret: str | None) -> None:
            if not secret:
                return

            def work() -> tuple[list[BlockDevice], str]:
                open_encrypted(device, secret)
                activate_volumes()
                return self._load()

            self.in_background(f"Unlocking {device.path}", work, self._show)

        text = f"Enter the {what} of {device.path}. It is opened read-only."
        self.app.push_screen(TextDialog("Unlock", text, "Unlock", secret=True), answered)
