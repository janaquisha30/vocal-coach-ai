"""Registers the live pitch-trainer component once, from a real module.
Streamlit's declare_component() fails with "module is None" when it is called directly from a page script
(pages/*.py), so every page imports `pitch_trainer` from here instead."""
from pathlib import Path

import streamlit.components.v1 as components

_component = components.declare_component(
    "pitch_trainer", path=str(Path(__file__).parent / "components" / "pitch_trainer"))


def pitch_trainer(config, key):
    return _component(config=config, key=key, default=None)
