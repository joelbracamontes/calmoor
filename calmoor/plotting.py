"""Plotting constants shared by cond.py/temp.py/press.py - colors and
markers are identical across all three. Legend-handle content differs per
file (different fits, different annotations) and stays local to each one."""

COLORS = {"pre": "tab:blue", "post": "tab:red"}
SENSOR_STYLES = {"s01": "-", "s02": "--"}      # solid=s01 (primary CTD), dashed=s02 (secondary CTD)
SENSOR_MARKERS = {"s01": "o", "s02": "^"}
