# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""Our widgets must not overwrite attributes that Textual uses internally."""

import ast
import importlib
import inspect
import pkgutil

import pytest

import rescuebuild.tui
import rescuekit.tui

MODULES = [
    info.name
    for package in (rescuekit.tui, rescuebuild.tui)
    for info in pkgutil.walk_packages(package.__path__, package.__name__ + ".")
]


@pytest.mark.parametrize("name", MODULES)
def test_private_attributes_are_our_own(name):
    module = importlib.import_module(name)
    problems = []
    for node in ast.parse(inspect.getsource(module)).body:
        if not isinstance(node, ast.ClassDef):
            continue
        textual = [
            base for base in getattr(module, node.name).__mro__ if "textual" in base.__module__
        ]
        internal = {key for base in textual for key in vars(base)}
        for base in textual:
            for item in ast.walk(ast.parse(inspect.getsource(inspect.getmodule(base)))):
                if isinstance(item, ast.Attribute) and isinstance(item.ctx, ast.Store):
                    internal.add(item.attr)
        ours = {
            item.attr
            for item in ast.walk(node)
            if isinstance(item, ast.Attribute)
            and isinstance(item.ctx, ast.Store)
            and isinstance(item.value, ast.Name)
            and item.value.id == "self"
        } | {item.name for item in node.body if isinstance(item, ast.FunctionDef)}
        private = {attr for attr in ours if attr.startswith("_") and not attr.startswith("__")}
        problems += [f"{node.name}.{attr}" for attr in sorted(private & internal)]
    assert not problems
