# Standalone Fig6 drawing code: no SVG input or other project plotting-code import.
# Alignment auditor below reused unmodified from nature-skills2.8.0, Apache License2.0.
# Copyright/attribution and full license accompany the package (LICENSE-nature-skills.txt).
# https://github.com/Yuan1z0825/nature-skills
# Application-specific drawing and data processing follow the embedded auditor.
#!/usr/bin/env python3
"""Audit multi-panel figure alignment from rendered layout geometry.

The core auditor consumes a small backend-neutral JSON manifest. Matplotlib
figures can call :func:`require_matplotlib_panel_alignment` directly after the
final layout draw. R/patchwork figures use ``panel_alignment.R`` to export the
same manifest and then invoke this CLI.

This gate checks the plot-area rectangles that readers perceive as panels. It
does not infer scientific equivalence: comparable row and column groups come
from Matplotlib SubplotSpec metadata, patchwork/gtable metadata, or explicit
groups supplied by the plotting script. Horizontal rows of three or four equal
grid spans must also have equal final physical widths. Asymmetric hero panels,
insets and colorbars must be excluded or exempted with a recorded reason rather
than silently weakening the tolerance.
"""

from __future__ import annotations

import argparse
import html
import json
import math
import os
import re
import tempfile
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any


SCHEMA_VERSION = 1
DEFAULT_TOLERANCE_PT = 1.5
DEFAULT_GUTTER_TOLERANCE_PT = 1.5


class PanelAlignmentError(RuntimeError):
    """Raised when a required in-memory alignment gate does not pass."""


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(content)
        temporary.replace(path)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def _bbox(value: Any) -> tuple[float, float, float, float]:
    if isinstance(value, Mapping):
        values = [value.get(key) for key in ("left", "bottom", "right", "top")]
    else:
        values = list(value) if isinstance(value, Sequence) else []
    if len(values) != 4:
        raise ValueError("panel bbox_pt must contain left, bottom, right and top")
    bbox = tuple(float(item) for item in values)
    if not all(math.isfinite(item) for item in bbox):
        raise ValueError("panel bbox_pt values must be finite")
    if bbox[2] <= bbox[0] or bbox[3] <= bbox[1]:
        raise ValueError("panel bbox_pt must have positive width and height")
    return bbox


def _group_rows(raw: Any, prefix: str) -> list[dict[str, Any]]:
    groups: list[dict[str, Any]] = []
    if raw is None:
        return groups
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        raise ValueError(f"{prefix}_groups must be a list")
    for index, item in enumerate(raw, 1):
        if isinstance(item, Mapping):
            panels = item.get("panels", [])
            group_id = str(item.get("id") or f"{prefix}-{index}")
        else:
            panels = item
            group_id = f"{prefix}-{index}"
        if not isinstance(panels, Sequence) or isinstance(panels, (str, bytes)):
            raise ValueError(f"{prefix} group {group_id} must list panel ids")
        panel_ids = [str(panel) for panel in panels]
        if len(panel_ids) < 2:
            raise ValueError(f"{prefix} group {group_id} needs at least two panels")
        if len(panel_ids) != len(set(panel_ids)):
            raise ValueError(f"{prefix} group {group_id} repeats a panel id")
        groups.append({"id": group_id, "panels": panel_ids})
    return groups


def _inferred_groups(panels: Sequence[dict[str, Any]], orientation: str) -> list[dict[str, Any]]:
    grouped: dict[tuple[Any, ...], list[str]] = defaultdict(list)
    for panel in panels:
        if orientation == "row":
            fields = (panel.get("grid_id"), panel.get("row_start"), panel.get("row_stop"))
        else:
            fields = (panel.get("grid_id"), panel.get("col_start"), panel.get("col_stop"))
        if any(value is None for value in fields):
            continue
        grouped[fields].append(str(panel["id"]))
    output: list[dict[str, Any]] = []
    for index, (_key, panel_ids) in enumerate(grouped.items(), 1):
        if len(panel_ids) >= 2:
            output.append({"id": f"inferred-{orientation}-{index}", "panels": panel_ids})
    return output


def _inferred_boundary_groups(panels: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Infer shared grid boundaries across panels with unequal spans.

    This covers layouts such as two stacked panels beside one panel that spans
    both rows. Equal-span panels are handled by the ordinary row/column groups,
    so boundary groups are emitted only when at least two different spans meet
    at the same grid boundary.
    """
    specifications = (
        ("top", "row_start", "row_start", "row_stop"),
        ("bottom", "row_stop", "row_start", "row_stop"),
        ("left", "col_start", "col_start", "col_stop"),
        ("right", "col_stop", "col_start", "col_stop"),
    )
    output: list[dict[str, Any]] = []
    for edge, boundary_field, span_start, span_stop in specifications:
        grouped: dict[tuple[Any, Any], list[dict[str, Any]]] = defaultdict(list)
        for panel in panels:
            grid_id = panel.get("grid_id")
            boundary = panel.get(boundary_field)
            start = panel.get(span_start)
            stop = panel.get(span_stop)
            if any(value is None for value in (grid_id, boundary, start, stop)):
                continue
            grouped[(grid_id, boundary)].append(panel)
        edge_index = 0
        for (_grid_id, _boundary), members in grouped.items():
            spans = {(panel.get(span_start), panel.get(span_stop)) for panel in members}
            if len(members) < 2 or len(spans) < 2:
                continue
            edge_index += 1
            output.append(
                {
                    "id": f"inferred-shared-{edge}-{edge_index}",
                    "edge": edge,
                    "panels": [str(panel["id"]) for panel in members],
                }
            )
    return output


def _validated_layout(manifest: Mapping[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
    errors: list[str] = []
    if manifest.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"schema_version must be {SCHEMA_VERSION}")

    figure = manifest.get("figure")
    if not isinstance(figure, Mapping):
        errors.append("figure must be an object with width_pt and height_pt")
        figure = {}
    try:
        width_pt = float(figure.get("width_pt"))
        height_pt = float(figure.get("height_pt"))
        if not math.isfinite(width_pt) or not math.isfinite(height_pt) or width_pt <= 0 or height_pt <= 0:
            raise ValueError
    except (TypeError, ValueError):
        errors.append("figure width_pt and height_pt must be positive finite numbers")
        width_pt = height_pt = 0.0

    raw_panels = manifest.get("panels")
    panels: list[dict[str, Any]] = []
    if not isinstance(raw_panels, Sequence) or isinstance(raw_panels, (str, bytes)):
        errors.append("panels must be a list")
        raw_panels = []
    for index, raw_panel in enumerate(raw_panels, 1):
        if not isinstance(raw_panel, Mapping):
            errors.append(f"panel {index} must be an object")
            continue
        panel_id = str(raw_panel.get("id") or "").strip()
        if not panel_id:
            errors.append(f"panel {index} is missing id")
            continue
        try:
            bbox = _bbox(raw_panel.get("bbox_pt"))
        except (TypeError, ValueError) as exc:
            errors.append(f"panel {panel_id}: {exc}")
            continue
        if bbox[0] < -0.01 or bbox[1] < -0.01 or bbox[2] > width_pt + 0.01 or bbox[3] > height_pt + 0.01:
            errors.append(f"panel {panel_id} bbox_pt extends beyond the declared figure")
        panel = dict(raw_panel)
        panel["id"] = panel_id
        panel["bbox_pt"] = list(bbox)
        anchor = raw_panel.get("panel_label_anchor_pt")
        if anchor is not None:
            try:
                anchor_values = [float(value) for value in anchor]
                if len(anchor_values) != 2 or not all(math.isfinite(value) for value in anchor_values):
                    raise ValueError
                panel["panel_label_anchor_pt"] = anchor_values
            except (TypeError, ValueError):
                errors.append(f"panel {panel_id} has invalid panel_label_anchor_pt")
        panels.append(panel)

    panel_ids = [panel["id"] for panel in panels]
    if len(panel_ids) != len(set(panel_ids)):
        errors.append("panel ids must be unique")
    if not panels:
        errors.append("at least one panel rectangle is required")

    try:
        row_groups = _group_rows(manifest.get("row_groups"), "row")
        column_groups = _group_rows(manifest.get("column_groups"), "column")
    except ValueError as exc:
        errors.append(str(exc))
        row_groups = column_groups = []
    if not row_groups:
        row_groups = _inferred_groups(panels, "row")
    if not column_groups:
        column_groups = _inferred_groups(panels, "column")
    boundary_groups = _inferred_boundary_groups(panels)

    known_ids = set(panel_ids)
    for group in [*row_groups, *column_groups]:
        missing = [panel for panel in group["panels"] if panel not in known_ids]
        if missing:
            errors.append(f"group {group['id']} references unknown panels: {', '.join(missing)}")

    exemptions: list[dict[str, Any]] = []
    raw_exemptions = manifest.get("exemptions", [])
    if not isinstance(raw_exemptions, Sequence) or isinstance(raw_exemptions, (str, bytes)):
        errors.append("exemptions must be a list")
        raw_exemptions = []
    for index, exemption in enumerate(raw_exemptions, 1):
        if not isinstance(exemption, Mapping):
            errors.append(f"exemption {index} must be an object")
            continue
        exemption_panels = exemption.get("panels", [])
        checks = exemption.get("checks", [])
        reason = str(exemption.get("reason") or "").strip()
        if isinstance(exemption_panels, str):
            exemption_panels = [exemption_panels]
        if isinstance(checks, str):
            checks = [checks]
        if not exemption_panels or any(str(panel) not in known_ids for panel in exemption_panels):
            errors.append(f"exemption {index} must reference known panels")
        allowed_checks = {
            "row",
            "column",
            "panel-width",
            "horizontal-gutter",
            "vertical-gutter",
            "panel-label",
            "all",
        }
        check_names = [str(check) for check in checks]
        if not check_names or any(check not in allowed_checks for check in check_names):
            errors.append(f"exemption {index} has invalid checks")
        if not reason:
            errors.append(f"exemption {index} needs a non-empty reason")
        exemptions.append(
            {"panels": [str(panel) for panel in exemption_panels], "checks": check_names, "reason": reason}
        )

    if errors:
        return None, errors
    return {
        "schema_version": SCHEMA_VERSION,
        "backend": str(manifest.get("backend") or "unknown"),
        "figure": {"width_pt": width_pt, "height_pt": height_pt},
        "panels": panels,
        "row_groups": row_groups,
        "column_groups": column_groups,
        "boundary_groups": boundary_groups,
        "exemptions": exemptions,
    }, []


def _is_exempt(layout: Mapping[str, Any], panel_id: str, check: str) -> bool:
    for exemption in layout.get("exemptions", []):
        if panel_id in exemption["panels"] and (check in exemption["checks"] or "all" in exemption["checks"]):
            return True
    return False


def _metric_spread(values: Mapping[str, float]) -> float:
    return max(values.values()) - min(values.values()) if values else 0.0


def _finding(
    kind: str,
    group: Mapping[str, Any],
    panels: Sequence[str],
    tolerance_pt: float,
    metrics: Mapping[str, Mapping[str, float]],
    message: str,
    severity: str = "FAIL",
) -> dict[str, Any]:
    return {
        "severity": severity,
        "kind": kind,
        "group": group["id"],
        "panels": list(panels),
        "message": message,
        "tolerance_pt": tolerance_pt,
        "metric_spreads_pt": {
            metric: round(_metric_spread(values), 6) for metric, values in metrics.items()
        },
        "values_pt": {
            metric: {panel: round(value, 6) for panel, value in values.items()}
            for metric, values in metrics.items()
        },
    }


def audit_layout_manifest(
    manifest: Mapping[str, Any],
    *,
    tolerance_pt: float = DEFAULT_TOLERANCE_PT,
    gutter_tolerance_pt: float = DEFAULT_GUTTER_TOLERANCE_PT,
    require_panel_labels: bool = False,
) -> dict[str, Any]:
    """Audit a backend-neutral panel-layout manifest."""
    if tolerance_pt < 0 or gutter_tolerance_pt < 0:
        raise ValueError("alignment tolerances must be non-negative")
    layout, errors = _validated_layout(manifest)
    if layout is None:
        return {
            "schema_version": SCHEMA_VERSION,
            "auditable": False,
            "verdict": "NOT AUDITABLE",
            "summary": {"fail": 0, "warn": 0, "comparisons": 0, "exemptions": 0},
            "errors": errors,
            "findings": [],
        }

    if len(layout["panels"]) == 1:
        return {
            "schema_version": SCHEMA_VERSION,
            "applicable": False,
            "auditable": False,
            "verdict": "NOT APPLICABLE",
            "backend": layout["backend"],
            "summary": {"fail": 0, "warn": 0, "comparisons": 0, "exemptions": 0},
            "tolerances": {
                "alignment_pt": tolerance_pt,
                "gutter_pt": gutter_tolerance_pt,
            },
            "errors": [],
            "findings": [],
            "layout": layout,
        }

    panel_map = {panel["id"]: panel for panel in layout["panels"]}
    findings: list[dict[str, Any]] = []
    comparisons = 0

    for orientation, group_key, check_name in (
        ("row", "row_groups", "row"),
        ("column", "column_groups", "column"),
    ):
        for group in layout[group_key]:
            group_panel_ids = list(group["panels"])
            panel_ids = [
                panel_id for panel_id in group_panel_ids if not _is_exempt(layout, panel_id, check_name)
            ]
            if len(panel_ids) < 2:
                continue
            comparisons += 1
            boxes = {panel_id: _bbox(panel_map[panel_id]["bbox_pt"]) for panel_id in panel_ids}
            if orientation == "row":
                metrics = {
                    "top": {panel: box[3] for panel, box in boxes.items()},
                    "bottom": {panel: box[1] for panel, box in boxes.items()},
                    "height": {panel: box[3] - box[1] for panel, box in boxes.items()},
                }
                kind = "row-axes-misalignment"
                message = "Panels intended for one row do not share top/bottom edges and height"
            else:
                metrics = {
                    "left": {panel: box[0] for panel, box in boxes.items()},
                    "right": {panel: box[2] for panel, box in boxes.items()},
                    "width": {panel: box[2] - box[0] for panel, box in boxes.items()},
                }
                kind = "column-axes-misalignment"
                message = "Panels intended for one column do not share left/right edges and width"
            if max(_metric_spread(values) for values in metrics.values()) > tolerance_pt:
                findings.append(_finding(kind, group, panel_ids, tolerance_pt, metrics, message))

            if orientation == "row" and len(group_panel_ids) >= 3:
                width_candidates = [
                    panel_id
                    for panel_id in group_panel_ids
                    if not _is_exempt(layout, panel_id, "row")
                    and not _is_exempt(layout, panel_id, "panel-width")
                ]
                by_column_span: dict[Any, list[str]] = defaultdict(list)
                for panel_id in width_candidates:
                    panel = panel_map[panel_id]
                    try:
                        column_span = float(panel.get("col_stop")) - float(panel.get("col_start"))
                        if not math.isfinite(column_span) or column_span <= 0:
                            raise ValueError
                        span_key: Any = round(column_span, 9)
                    except (TypeError, ValueError):
                        span_key = "unspecified"
                    by_column_span[span_key].append(panel_id)
                for width_index, width_ids in enumerate(by_column_span.values(), 1):
                    if len(width_ids) < 2:
                        continue
                    comparisons += 1
                    width_metrics = {
                        "width": {
                            panel_id: _bbox(panel_map[panel_id]["bbox_pt"])[2]
                            - _bbox(panel_map[panel_id]["bbox_pt"])[0]
                            for panel_id in width_ids
                        }
                    }
                    if _metric_spread(width_metrics["width"]) > tolerance_pt:
                        findings.append(
                            _finding(
                                "horizontal-panel-width-misalignment",
                                {"id": f"{group['id']}-equal-span-{width_index}"},
                                width_ids,
                                tolerance_pt,
                                width_metrics,
                                "Three-or-more-panel row contains unequal final plot-area widths for equal grid spans",
                            )
                        )

            anchors = {
                panel_id: panel_map[panel_id].get("panel_label_anchor_pt") for panel_id in panel_ids
            }
            present_anchors = {panel: anchor for panel, anchor in anchors.items() if anchor is not None}
            missing_labels = [panel for panel, anchor in anchors.items() if anchor is None]
            if require_panel_labels and missing_labels:
                findings.append(
                    {
                        "severity": "WARN",
                        "kind": "panel-label-not-auditable",
                        "group": group["id"],
                        "panels": missing_labels,
                        "message": "Comparable panels are missing detectable top-left panel-label anchors",
                    }
                )
            if len(present_anchors) >= 2:
                label_check = "panel-label"
                label_ids = [
                    panel for panel in panel_ids if panel in present_anchors and not _is_exempt(layout, panel, label_check)
                ]
                if len(label_ids) >= 2:
                    coordinate = 1 if orientation == "row" else 0
                    metric_name = "label-y" if orientation == "row" else "label-x"
                    metrics = {
                        metric_name: {panel: float(present_anchors[panel][coordinate]) for panel in label_ids}
                    }
                    if _metric_spread(metrics[metric_name]) > tolerance_pt:
                        findings.append(
                            _finding(
                                f"{orientation}-panel-label-misalignment",
                                group,
                                label_ids,
                                tolerance_pt,
                                metrics,
                                "Panel-label anchors are not aligned within their comparable group",
                            )
                        )

            gutter_check = "horizontal-gutter" if orientation == "row" else "vertical-gutter"
            gutter_ids = [panel for panel in panel_ids if not _is_exempt(layout, panel, gutter_check)]
            if len(gutter_ids) >= 2:
                if orientation == "row":
                    ordered = sorted(gutter_ids, key=lambda panel: boxes[panel][0])
                    gaps = {
                        f"{first}->{second}": boxes[second][0] - boxes[first][2]
                        for first, second in zip(ordered, ordered[1:])
                    }
                else:
                    ordered = sorted(gutter_ids, key=lambda panel: boxes[panel][3], reverse=True)
                    gaps = {
                        f"{first}->{second}": boxes[first][1] - boxes[second][3]
                        for first, second in zip(ordered, ordered[1:])
                    }
                if gaps and min(gaps.values()) < -tolerance_pt:
                    findings.append(
                        _finding(
                            "panel-axes-overlap",
                            group,
                            gutter_ids,
                            tolerance_pt,
                            {"gutter": gaps},
                            "Panel plot-area rectangles overlap",
                        )
                    )
                elif len(gaps) >= 2 and _metric_spread(gaps) > gutter_tolerance_pt:
                    findings.append(
                        _finding(
                            f"{gutter_check}-misalignment",
                            group,
                            gutter_ids,
                            gutter_tolerance_pt,
                            {"gutter": gaps},
                            "Comparable inter-panel gutters are not uniform",
                        )
                    )

    edge_coordinates = {"left": 0, "bottom": 1, "right": 2, "top": 3}
    for group in layout["boundary_groups"]:
        edge = str(group["edge"])
        check_name = "row" if edge in {"top", "bottom"} else "column"
        panel_ids = [
            panel_id
            for panel_id in group["panels"]
            if not _is_exempt(layout, panel_id, check_name)
        ]
        if len(panel_ids) < 2:
            continue
        comparisons += 1
        coordinate = edge_coordinates[edge]
        metrics = {
            edge: {
                panel_id: _bbox(panel_map[panel_id]["bbox_pt"])[coordinate]
                for panel_id in panel_ids
            }
        }
        if _metric_spread(metrics[edge]) > tolerance_pt:
            findings.append(
                _finding(
                    f"shared-{edge}-edge-misalignment",
                    group,
                    panel_ids,
                    tolerance_pt,
                    metrics,
                    f"Panels meeting the same grid {edge} boundary are not aligned",
                )
            )

        if edge not in {"top", "left"}:
            continue
        anchors = {
            panel_id: panel_map[panel_id].get("panel_label_anchor_pt")
            for panel_id in panel_ids
        }
        missing_labels = [panel_id for panel_id, anchor in anchors.items() if anchor is None]
        if require_panel_labels and missing_labels:
            findings.append(
                {
                    "severity": "WARN",
                    "kind": "panel-label-not-auditable",
                    "group": group["id"],
                    "panels": missing_labels,
                    "message": "Comparable panels are missing detectable top-left panel-label anchors",
                }
            )
        label_ids = [
            panel_id
            for panel_id, anchor in anchors.items()
            if anchor is not None and not _is_exempt(layout, panel_id, "panel-label")
        ]
        if len(label_ids) < 2:
            continue
        label_coordinate = 1 if edge == "top" else 0
        metric_name = "label-y" if edge == "top" else "label-x"
        label_metrics = {
            metric_name: {
                panel_id: float(anchors[panel_id][label_coordinate])
                for panel_id in label_ids
            }
        }
        if _metric_spread(label_metrics[metric_name]) > tolerance_pt:
            findings.append(
                _finding(
                    f"shared-{edge}-panel-label-misalignment",
                    group,
                    label_ids,
                    tolerance_pt,
                    label_metrics,
                    "Panel-label anchors are not aligned at the shared grid boundary",
                )
            )
    fail_count = sum(finding["severity"] == "FAIL" for finding in findings)
    warn_count = sum(finding["severity"] == "WARN" for finding in findings)
    auditable = comparisons > 0
    verdict = "FIX BEFORE DELIVERY" if fail_count else "REVIEW REQUIRED" if warn_count else "PASS"
    if not auditable:
        verdict = "NOT AUDITABLE"
    return {
        "schema_version": SCHEMA_VERSION,
        "applicable": True,
        "auditable": auditable,
        "verdict": verdict,
        "backend": layout["backend"],
        "summary": {
            "fail": fail_count,
            "warn": warn_count,
            "comparisons": comparisons,
            "exemptions": len(layout["exemptions"]),
        },
        "tolerances": {
            "alignment_pt": tolerance_pt,
            "gutter_pt": gutter_tolerance_pt,
        },
        "layout": layout,
        "findings": findings,
        **(
            {"errors": ["No comparable row, column or shared-boundary groups were declared or inferred"]}
            if not auditable
            else {}
        ),
    }


def exit_code(report: Mapping[str, Any], strict: bool = False) -> int:
    if report.get("verdict") == "NOT APPLICABLE":
        return 0
    if not report.get("auditable") or report.get("verdict") == "NOT AUDITABLE":
        return 2
    if int(report.get("summary", {}).get("fail", 0)):
        return 1
    if strict and int(report.get("summary", {}).get("warn", 0)):
        return 1
    return 0


def render_text(report: Mapping[str, Any], strict: bool = False) -> str:
    summary = report.get("summary", {})
    lines = [
        f"Panel alignment: {report.get('verdict', 'UNKNOWN')}",
        f"  comparisons: {summary.get('comparisons', 0)}",
        f"  fail: {summary.get('fail', 0)}",
        f"  warn: {summary.get('warn', 0)}",
        f"  exemptions: {summary.get('exemptions', 0)}",
    ]
    for error in report.get("errors", []):
        lines.append(f"  ERROR: {error}")
    for finding in report.get("findings", []):
        lines.append(
            f"  {finding['severity']} {finding['kind']} [{finding.get('group', 'n/a')}]: "
            f"{finding['message']} ({', '.join(finding.get('panels', []))})"
        )
    if strict and summary.get("warn", 0):
        lines.append("  strict mode: WARN findings block delivery")
    return "\n".join(lines)


def write_json_report(report: Mapping[str, Any], path: str | Path) -> None:
    _atomic_write_text(Path(path), json.dumps(report, indent=2, ensure_ascii=False) + "\n")


def write_overlay_svg(report: Mapping[str, Any], path: str | Path) -> None:
    layout = report.get("layout")
    if not isinstance(layout, Mapping):
        raise ValueError("an auditable layout is required for the diagnostic SVG")
    width = float(layout["figure"]["width_pt"])
    height = float(layout["figure"]["height_pt"])
    failed_panels = {
        panel for finding in report.get("findings", []) if finding.get("severity") == "FAIL"
        for panel in finding.get("panels", [])
    }
    rows = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}pt" height="{height}pt" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
    ]
    for panel in layout["panels"]:
        left, bottom, right, top = _bbox(panel["bbox_pt"])
        y = height - top
        color = "#d7191c" if panel["id"] in failed_panels else "#2c7bb6"
        rows.append(
            f'<rect x="{left:.3f}" y="{y:.3f}" width="{right-left:.3f}" height="{top-bottom:.3f}" '
            f'fill="none" stroke="{color}" stroke-width="1.2"/>'
        )
        rows.append(
            f'<text x="{left+2:.3f}" y="{y+10:.3f}" font-family="Arial, sans-serif" font-size="8" '
            f'fill="{color}">{html.escape(str(panel["id"]))}</text>'
        )
    rows.append(
        f'<text x="4" y="{height-5:.3f}" font-family="Arial, sans-serif" font-size="7" fill="#333">'
        f'{report.get("verdict", "UNKNOWN")}: {report.get("summary", {}).get("fail", 0)} fail, '
        f'{report.get("summary", {}).get("warn", 0)} warn</text>'
    )
    rows.append("</svg>")
    _atomic_write_text(Path(path), "\n".join(rows) + "\n")


def _alphabetic_id(index: int) -> str:
    output = ""
    value = index + 1
    while value:
        value, remainder = divmod(value - 1, 26)
        output = chr(ord("a") + remainder) + output
    return output


def _font_is_bold(weight: Any) -> bool:
    if isinstance(weight, (int, float)):
        return float(weight) >= 600
    return str(weight).lower() in {"bold", "semibold", "demibold", "heavy", "black"}


def _matplotlib_panel_label_anchor(ax: Any) -> tuple[str, list[float]] | None:
    for artist in ax.texts:
        label = artist.get_text().strip()
        if not re.fullmatch(r"[a-z]", label) or not _font_is_bold(artist.get_fontweight()):
            continue
        display = artist.get_transform().transform(artist.get_position())
        axes_xy = ax.transAxes.inverted().transform(display)
        if not (-0.35 <= axes_xy[0] <= 0.2 and 0.8 <= axes_xy[1] <= 1.35):
            continue
        inches = ax.figure.dpi_scale_trans.inverted().transform(display)
        return label, [float(inches[0] * 72), float(inches[1] * 72)]
    return None


def matplotlib_layout_manifest(
    fig: Any,
    *,
    axes: Sequence[Any] | None = None,
    panel_ids: Mapping[Any, str] | Sequence[str] | None = None,
    row_groups: Sequence[Any] | None = None,
    column_groups: Sequence[Any] | None = None,
    exclude_axes: Iterable[Any] = (),
    exemptions: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Measure final Matplotlib axes rectangles in physical points."""
    fig.canvas.draw()
    width_in, height_in = (float(value) for value in fig.get_size_inches())
    width_pt, height_pt = width_in * 72, height_in * 72
    excluded = {id(axis) for axis in exclude_axes}
    candidates = list(axes) if axes is not None else list(fig.axes)
    selected: list[Any] = []
    seen_subplot_cells: set[tuple[int, int, int]] = set()
    for axis in candidates:
        if id(axis) in excluded or not axis.get_visible():
            continue
        axis_label = str(axis.get_label() or "")
        if axis_label.startswith("<colorbar"):
            continue
        try:
            subplot_spec = axis.get_subplotspec()
        except AttributeError:
            subplot_spec = None
        if subplot_spec is not None and panel_ids is None:
            subplot_key = (
                id(subplot_spec.get_gridspec()),
                int(subplot_spec.num1),
                int(subplot_spec.num2),
            )
            if subplot_key in seen_subplot_cells:
                continue
            seen_subplot_cells.add(subplot_key)
        selected.append(axis)

    if isinstance(panel_ids, Mapping):
        ids = [str(panel_ids.get(axis) or "") for axis in selected]
    elif panel_ids is not None:
        ids = [str(value) for value in panel_ids]
        if len(ids) != len(selected):
            raise ValueError("panel_ids length must match the selected Matplotlib axes")
    else:
        ids = []
        for index, axis in enumerate(selected):
            candidate = str(axis.get_gid() or axis.get_label() or "").strip()
            ids.append(candidate if candidate and not candidate.startswith("<") else _alphabetic_id(index))

    grid_ids: dict[int, str] = {}
    panels: list[dict[str, Any]] = []
    for axis, panel_id in zip(selected, ids):
        position = axis.get_position(original=False)
        panel: dict[str, Any] = {
            "id": panel_id,
            "bbox_pt": [
                float(position.x0 * width_pt),
                float(position.y0 * height_pt),
                float(position.x1 * width_pt),
                float(position.y1 * height_pt),
            ],
        }
        try:
            subplot_spec = axis.get_subplotspec()
        except AttributeError:
            subplot_spec = None
        if subplot_spec is not None:
            grid_spec = subplot_spec.get_gridspec()
            grid_key = id(grid_spec)
            if grid_key not in grid_ids:
                grid_ids[grid_key] = f"matplotlib-grid-{len(grid_ids) + 1}"
            panel.update(
                {
                    "grid_id": grid_ids[grid_key],
                    "row_start": int(subplot_spec.rowspan.start),
                    "row_stop": int(subplot_spec.rowspan.stop),
                    "col_start": int(subplot_spec.colspan.start),
                    "col_stop": int(subplot_spec.colspan.stop),
                }
            )
        label_anchor = _matplotlib_panel_label_anchor(axis)
        if label_anchor is not None:
            panel["panel_label"] = label_anchor[0]
            panel["panel_label_anchor_pt"] = label_anchor[1]
        panels.append(panel)

    manifest: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "backend": "python-matplotlib",
        "figure": {"width_pt": width_pt, "height_pt": height_pt},
        "panels": panels,
        "exemptions": [dict(exemption) for exemption in exemptions],
    }
    if row_groups is not None:
        manifest["row_groups"] = list(row_groups)
    if column_groups is not None:
        manifest["column_groups"] = list(column_groups)
    return manifest


def require_matplotlib_panel_alignment(
    fig: Any,
    *,
    json_out: str | Path | None = None,
    overlay_svg: str | Path | None = None,
    tolerance_pt: float = DEFAULT_TOLERANCE_PT,
    gutter_tolerance_pt: float = DEFAULT_GUTTER_TOLERANCE_PT,
    require_panel_labels: bool = False,
    strict: bool = False,
    **manifest_options: Any,
) -> dict[str, Any]:
    """Measure and block delivery when a Matplotlib multi-panel layout is misaligned."""
    manifest = matplotlib_layout_manifest(fig, **manifest_options)
    report = audit_layout_manifest(
        manifest,
        tolerance_pt=tolerance_pt,
        gutter_tolerance_pt=gutter_tolerance_pt,
        require_panel_labels=require_panel_labels,
    )
    if json_out is not None:
        write_json_report(report, json_out)
    if overlay_svg is not None and report.get("layout"):
        write_overlay_svg(report, overlay_svg)
    code = exit_code(report, strict=strict)
    if code:
        raise PanelAlignmentError(render_text(report, strict=strict))
    return report



# ===== Native cNDI/W90 application =====
# Native Fig6 application. The distributed file also embeds its alignment auditor.
import hashlib
import platform
import shutil
import sys
import warnings

os.environ.setdefault('OMP_NUM_THREADS', '1')
os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
os.environ.setdefault('MKL_NUM_THREADS', '1')
import numpy as np
import pandas as pd
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, PathPatch
from matplotlib.collections import PathCollection
from matplotlib.textpath import TextPath
from matplotlib import font_manager
from sklearn.cluster import KMeans
import sklearn

HERE = Path(__file__).resolve().parent

FIGURE_TAG = 'Fig6_native_style_v015'
SCENARIOS = ['Malaria', 'Junction', 'Reactor', 'Aircraft', 'Corridor', 'WFG3']
CNDI_SCENARIOS = {'Malaria': 'Malaria', 'Junction': 'CitySim', 'Reactor': 'Reactor',
                  'Aircraft': 'Aircraft', 'Corridor': 'Songshanhu', 'WFG3': 'WFG3'}
DISPLAY_NAMES = {scene: scene for scene in SCENARIOS}
DIMENSIONS = {'Malaria': 23, 'Junction': 29, 'Reactor': 50, 'Aircraft': 55, 'Corridor': 60, 'WFG3': 100}
REPRESENTATIVES = {'Malaria': [4, 9, 12, 15, 20], 'Junction': [1, 3, 4, 6, 7],
    'Reactor': [1, 3], 'Aircraft': [8, 9, 10, 45, 47],
    'Corridor': [1, 2, 3, 4, 5, 7, 8, 22, 26], 'WFG3': [1, 2, 3, 4]}
ALGORITHMS = ['NSGA-Full', 'MOBO-Full', 'NSGA-Reduced', 'MOBO-Reduced', 'XLO-Reduced']
ALGORITHM_DISPLAY_NAMES = {'MOBO': 'MOBO', 'NSGA': 'NSGA-II', 'XLO': 'XLO'}
FACTOR_COLORS = {'Representative': '#4C72B0', 'Redundant': '#C44E52'}
LINE_STYLES = {'MOBO': '-', 'NSGA': '--'}
MARKERS = {'MOBO': 'o', 'NSGA': 'D'}
LINE_COLORS = {'MOBO': '#7A66B9', 'NSGA': '#6F9952'}
BAND_COLORS = {'MOBO': '#7A66B9', 'NSGA': '#6F9952'}
SIDE_MARGIN_MM = 3.0
COLUMN_PITCH_MM = 72.0
WIDTH_MM, HEIGHT_MM = 2 * SIDE_MARGIN_MM + 3 * COLUMN_PITCH_MM, 234.0
PANEL_WIDTH_MM = 62.0
RADAR_DIAMETER_MM = 52.0
RADAR_TO_CNDI_WIDTH_RATIO = RADAR_DIAMETER_MM / PANEL_WIDTH_MM
RADAR_RADIUS_MM = RADAR_DIAMETER_MM / 2
ROW_PITCH_MM = 111.0
RADAR_CENTER_TOP_MM = 91.0
RADAR_ARROW_TIP_RADIUS = .91
# WFG3 variable 4 has markers near the outer ring on both curves.
RADAR_ARROW_TIP_OVERRIDES = {('WFG3', 4): .927}
RADAR_ARROW_LINEWIDTH_PT = .75
RADAR_ARROW_HEAD_SCALE = 5.5
SOURCE_SCALE = .4489626531971222
EPSILON = 1e-12


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def linear_quantiles(values, probabilities=(.25, .5, .75)):
    ordered = np.sort(np.asarray(values, dtype=float))
    if not len(ordered):
        return [float('nan')] * len(probabilities)
    result = []
    for probability in probabilities:
        location = (len(ordered) - 1) * probability
        lower, upper = math.floor(location), math.ceil(location)
        result.append(float(ordered[lower] + (location - lower) * (ordered[upper] - ordered[lower])))
    return result


def significance_marker(p):
    if not np.isfinite(p):
        return 'n.s.'
    for threshold, label in [(1e-4, '****'), (1e-3, '***'), (1e-2, '**'), (.05, '*')]:
        if p < threshold:
            return label
    return 'n.s.'


def load_cndi_data(data_dir, output_dir):
    """Read saved numerical cNDI; calculate only its missing WFG3-XLO group."""
    raw = pd.read_csv(HERE / 'cNDI_raw_cNDI.csv')
    tests = pd.read_csv(HERE / 'cNDI_rep_vs_red_tests.csv')
    assert raw.cNDI.notna().all() and np.isfinite(raw.cNDI).all()
    keys = ['Scenario', 'Algorithm', 'Run', 'Local_Parameter_Index']
    assert not raw.duplicated(keys).any()
    raw['Data_Source'] = 'saved_cndi_csv'
    additions, run_info, memberships = [], [], []
    has_xlo = ((raw.Scenario == 'WFG3') & (raw.Algorithm == 'XLO-Reduced')).any()
    if not has_xlo:
        bounds = json.loads((data_dir / 'wfg3_pf_bounds.json').read_text())
        lower, upper = np.asarray(bounds['lower']), np.asarray(bounds['upper'])
        assert np.all(upper > lower)
        for repetition in range(10):
            ps_path = HERE.parent / 'WFG3/Optimization/XLO/Results' / f'PS-XLO-WFG3-repetition-{repetition}.npy'
            pf_path = HERE.parent / 'WFG3/Optimization/XLO/Results' / f'PF-XLO-WFG3-repetition-{repetition}.npy'
            ps, pf = np.load(ps_path, allow_pickle=False), np.load(pf_path, allow_pickle=False)
            assert ps.ndim == pf.ndim == 2 and ps.shape[0] == pf.shape[0] and ps.shape[1] in [4, 100]
            # Original reduced_auto semantics: normalize the four representative columns.
            x = ps[:, :4] / np.arange(2, 10, 2, dtype=float)
            outside_x = int(np.count_nonzero((x < 0) | (x > 1)))
            x = np.clip(x, 0, 1)
            # Bounds are the unchanged scenario-level pooled bounds from the original four algorithms.
            y_unclipped = (pf - lower) / (upper - lower + EPSILON)
            y = np.clip(y_unclipped, 0, 1)
            n, m = y.shape
            n_min = max(5, 2 * m)
            k = max(1, min(5, n // n_min, len(np.unique(y, axis=0))))
            labels = (KMeans(n_clusters=k, n_init=20, random_state=42).fit_predict(y)
                      if k > 1 else np.zeros(n, dtype=int))
            memberships.extend({'repetition': repetition, 'PS_row': i, 'cluster': int(label)}
                               for i, label in enumerate(labels))
            variance = np.zeros(4)
            for label in np.unique(labels):
                mask = labels == label
                variance += mask.mean() * np.var(x[mask], axis=0, ddof=0)
            cndi = np.sqrt(12 * np.maximum(variance, 0))
            for variable in range(4):
                additions.append({'Scenario': 'WFG3', 'Scenario_Display': 'WFG 3', 'Algorithm': 'XLO-Reduced',
                    'Run': repetition, 'Local_Parameter_Index': variable, 'Global_Parameter_Index': variable,
                    'Parameter_Type': 'Representative', 'cNDI': cndi[variable],
                    'Within_Niche_Variance': variance[variable], 'Num_Pareto': n, 'K_eff': k,
                    'Data_Source': 'computed_WFG3_XLO_from_saved_PS_PF'})
            run_info.append({'repetition': repetition, 'n_PS': n, 'n_min': n_min, 'K_eff': k,
                'PS_values_clipped': outside_x,
                'PF_values_clipped': int(np.count_nonzero((y_unclipped < 0) | (y_unclipped > 1))),
                'PS_sha256': sha256_file(ps_path), 'PF_sha256': sha256_file(pf_path)})
        assert len(additions) == 40
    completed = pd.concat([raw, pd.DataFrame(additions)], ignore_index=True) if additions else raw.copy()
    # Saved annotations are retained; count and median-ratio checks bind them to the numerical data.
    for record in tests.itertuples():
        group = completed[(completed.Scenario == record.Scenario) & (completed.Algorithm == record.Algorithm)]
        rep = group[group.Parameter_Type == 'Representative'].cNDI.to_numpy()
        weak = group[group.Parameter_Type == 'Redundant'].cNDI.to_numpy()
        assert len(rep) == record.N_Representative and len(weak) == record.N_Redundant
        ratio = np.median(weak) / (np.median(rep) + EPSILON)
        assert abs(ratio - record.Redundant_over_Representative_Median_Ratio) < 1e-12
        assert significance_marker(record.P_value_Representative_less_Redundant) == record.Significance
    completed.to_csv(output_dir / 'cndi_plotted_data.csv', index=False)
    tests.to_csv(output_dir / 'cndi_saved_annotations.csv', index=False)
    if additions:
        pd.DataFrame(additions).to_csv(output_dir / 'cndi_WFG3_XLO_supplement.csv', index=False)
        pd.DataFrame(memberships).to_csv(output_dir / 'cndi_WFG3_XLO_memberships.csv', index=False)
    pd.DataFrame(run_info).to_csv(output_dir / 'cndi_WFG3_XLO_run_info.csv', index=False)
    return completed, tests, len(additions)


def summarize_w90(data_dir, output_dir):
    data = pd.read_csv(data_dir / 'w90_per_run.csv')
    assert not data.duplicated(['scenario', 'algorithm', 'repetition', 'variable']).any()
    result = []
    for scene in SCENARIOS:
        for algorithm in ['MOBO', 'NSGA']:
            case = data[(data.scenario == scene) & (data.algorithm == algorithm)]
            total = int(case.repetition.nunique())
            for variable in range(1, DIMENSIONS[scene] + 1):
                rows = case[case.variable == variable]
                assert len(rows) == total
                expected_type = 'Representative' if variable in REPRESENTATIVES[scene] else 'Weak'
                assert set(rows.factor_type) == {expected_type}
                # Preserve previously NA primary runs; do not replace them by zero.
                values = rows.W90_primary.to_numpy(dtype=float)
                values = values[np.isfinite(values)]
                assert len(values) >= 2 and np.all((values >= 0) & (values <= 1))
                q25, median, q75 = linear_quantiles(values)
                result.append({'scenario': scene, 'algorithm': algorithm, 'variable': variable,
                    'factor_type': expected_type, 'q25': q25, 'median': median, 'q75': q75,
                    'n_runs_available': len(values), 'n_runs_total': total})
    summary = pd.DataFrame(result)
    assert len(summary) == 634
    summary.to_csv(output_dir / 'W90_plotted_statistics.csv', index=False)
    return summary


def half_violin(ax, values, position, side, color, width):
    values = np.asarray(values, dtype=float)
    if len(values) < 2 or np.allclose(values, values[0]):
        return  # The box and the observed points are still drawn below.
    parts = ax.violinplot(values, positions=[position], widths=width,
                         showmeans=False, showmedians=False, showextrema=False)
    for body in parts['bodies']:
        body.set_facecolor(color)
        body.set_edgecolor(color)
        body.set_alpha(.32)
        vertices = body.get_paths()[0].vertices
        vertices[:, 0] = (np.minimum(vertices[:, 0], position) if side == 'left'
                          else np.maximum(vertices[:, 0], position))


def box_scatter(ax, values, position, color, seed):
    width_scale = SOURCE_SCALE
    ax.boxplot(values, positions=[position], widths=.15, patch_artist=True, showfliers=False,
        medianprops={'color': 'black', 'linewidth': 1.25 * width_scale},
        boxprops={'facecolor': 'white', 'edgecolor': color, 'linewidth': 1.25 * width_scale},
        whiskerprops={'color': color, 'linewidth': width_scale},
        capprops={'color': color, 'linewidth': width_scale})
    jitter = np.random.default_rng(seed).normal(0, .035, size=len(values))
    ax.scatter(np.full(len(values), position) + jitter, values,
               s=18 * width_scale ** 2, color=color, alpha=.58,
               edgecolors='black', linewidths=.4 * width_scale, zorder=4)
    return len(values)


def draw_cndi(ax, scene, index, raw, tests):
    group = raw[raw.Scenario == CNDI_SCENARIOS[scene]]
    annotations, maximum, plotted = [], 1.0, 0
    for x, algorithm in enumerate(ALGORITHMS, start=1):
        subset = group[group.Algorithm == algorithm]
        assert len(subset), (scene, algorithm)
        rep = subset[subset.Parameter_Type == 'Representative'].cNDI.to_numpy()
        weak = subset[subset.Parameter_Type == 'Redundant'].cNDI.to_numpy()
        maximum = max(maximum, float(np.max(subset.cNDI)))
        if len(weak):
            a = tests[(tests.Scenario == CNDI_SCENARIOS[scene]) & (tests.Algorithm == algorithm)].iloc[0]
            annotations.append({'x': x, 'group_max': float(np.max(subset.cNDI)),
                'ratio': a.Redundant_over_Representative_Median_Ratio,
                'p': a.P_value_Representative_less_Redundant})
            for values, position, side, factor, seed in [
                (rep, x - .16, 'left', 'Representative', 1000 + index * 100 + x),
                (weak, x + .16, 'right', 'Redundant', 2000 + index * 100 + x)]:
                half_violin(ax, values, position, side, FACTOR_COLORS[factor], .50)
                plotted += box_scatter(ax, values, position, FACTOR_COLORS[factor], seed)
        else:
            half_violin(ax, rep, x, 'left', FACTOR_COLORS['Representative'], .55)
            plotted += box_scatter(ax, rep, x, FACTOR_COLORS['Representative'], 3000 + index * 100 + x)
    offset = max(.025, .035 * maximum)
    # Keep the current y limits, but place annotations as in the original cNDI figure.
    top = max(1.12, (maximum + offset + .05 * .14) / (1 - .14))
    top = float(np.ceil(top * 10) / 10)
    for item in annotations:
        ax.text(item['x'], item['group_max'] + offset,
                f"{item['ratio']:.2f}×\n{significance_marker(item['p'])}",
                ha='center', va='bottom', fontsize=5.4, color='black', linespacing=.95, zorder=10)
    ax.axhline(1, color='gray', linestyle='--', linewidth=1.25 * SOURCE_SCALE, alpha=.75, zorder=0)
    ax.set_ylim(-.05, top)
    ax.set_xlim(.42, 5.58)
    dims = [DIMENSIONS[scene]] * 2 + [len(REPRESENTATIVES[scene])] * 3
    names = ['NSGA', 'MOBO', 'NSGA', 'MOBO', 'XLO']
    ax.set_xticks(range(1, 6))
    ax.set_xticklabels([f'{ALGORITHM_DISPLAY_NAMES[name]} ({dimension})'
                        for name, dimension in zip(names, dims)], fontsize=5.4)
    ax.set_ylabel('cNDI', fontsize=6.3)
    # Preserve the original 5.7 mm label offset as the panels become wider.
    ax.yaxis.set_label_coords(-5.7 / PANEL_WIDTH_MM, .5)
    # A common figure-level title is added with the scene and subpanel labels below.
    # Draw the data grid below the annotation strip so no grid stroke crosses annotation text.
    ax.grid(False)
    for level in ax.get_yticks():
        if 0 <= level <= maximum:
            ax.axhline(level, color='#B0B0B0', alpha=.22, linewidth=.9 * SOURCE_SCALE, zorder=0)
    ax.tick_params(axis='both', labelsize=5.4, length=4.5 * SOURCE_SCALE, width=1.2 * SOURCE_SCALE, pad=1.5)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.spines['left'].set_linewidth(1.25 * SOURCE_SCALE)
    ax.spines['bottom'].set_linewidth(1.25 * SOURCE_SCALE)
    assert plotted == len(group)
    actual_y = np.concatenate([collection.get_offsets()[:, 1].data for collection in ax.collections
                               if isinstance(collection, PathCollection)])
    assert len(actual_y) == len(group) and np.allclose(np.sort(actual_y), np.sort(group.cNDI), atol=1e-14, rtol=0)
    return {'scenario': scene, 'n_cNDI_observations': plotted, 'y_limits': [-.05, top],
            'drawn_values_match_input': True}


def draw_w90(ax, scene, summary):
    dimension = DIMENSIONS[scene]
    theta = np.arange(dimension) * 2 * np.pi / dimension
    closed = np.r_[theta, 2 * np.pi]
    ax.set_theta_zero_location('N')
    ax.set_theta_direction(-1)
    ax.set_ylim(0, 1.025)
    ax.set_xticks(theta)
    ax.set_xticklabels([''] * dimension)
    ax.set_yticks([.25, .5, .75, 1])
    ax.set_yticklabels([])
    ax.tick_params(axis='both', length=0)
    ax.xaxis.grid(False)
    # Spokes end at the normalized domain boundary, leaving the label padding clear.
    for angle in theta:
        ax.plot([angle, angle], [0, 1], color='#D3D6DA', linewidth=.23, zorder=0)
    ax.yaxis.grid(True, color='#B0B0B0', alpha=.38, linewidth=.4)
    # The r=1 gridline is the outer ring; the polar spine lies beyond it.
    outer_ring = ax.get_ygridlines()[-1]
    outer_ring.set(color='black', alpha=1, linewidth=.7)
    ax.spines['polar'].set_visible(False)
    ax.set_axisbelow(True)
    counts = []
    for algorithm in ['MOBO', 'NSGA']:
        rows = summary[(summary.scenario == scene) & (summary.algorithm == algorithm)].sort_values('variable')
        assert list(rows.variable) == list(range(1, dimension + 1))
        lo, med, hi = [rows[key].to_numpy() for key in ['q25', 'median', 'q75']]
        ax.fill_between(closed, np.r_[lo, lo[0]], np.r_[hi, hi[0]], facecolor=BAND_COLORS[algorithm],
                        alpha=.18, edgecolor='none', zorder=1)
        for envelope in [lo, hi]:
            ax.plot(closed, np.r_[envelope, envelope[0]], color=BAND_COLORS[algorithm],
                    linestyle=LINE_STYLES[algorithm], linewidth=.35, alpha=.72, zorder=2)
        ax.plot(closed, np.r_[med, med[0]], color=LINE_COLORS[algorithm],
                linestyle=LINE_STYLES[algorithm], linewidth=.8, zorder=3)
        # Highlight only important variables; keep the full numerical curves and IQR.
        mask = rows.factor_type.to_numpy() == 'Representative'
        ax.scatter(theta[mask], med[mask], marker=MARKERS[algorithm], s=8,
                   color=FACTOR_COLORS['Representative'], edgecolors='white',
                   linewidths=.45, zorder=4)
        counts.append(f'{ALGORITHM_DISPLAY_NAMES[algorithm]}: {int(rows.n_runs_available.iloc[0])}/{int(rows.n_runs_total.iloc[0])}')
    # Each important-variable axis has one short arrow from the outer ring inward.
    for variable in REPRESENTATIVES[scene]:
        angle = theta[variable - 1]
        tip_radius = RADAR_ARROW_TIP_OVERRIDES.get((scene, variable), RADAR_ARROW_TIP_RADIUS)
        arrow = ax.annotate('', xy=(angle, tip_radius), xytext=(angle, 1.0),
                           arrowprops={'arrowstyle': '-|>',
                                       'color': FACTOR_COLORS['Representative'],
                                       'linewidth': RADAR_ARROW_LINEWIDTH_PT,
                                       'mutation_scale': RADAR_ARROW_HEAD_SCALE,
                                       'shrinkA': 0, 'shrinkB': 0}, zorder=5)
        arrow.set_gid(f'important_axis_arrow_{scene}_{variable}')
    # Separate neighboring angular labels in the PDF text stream; their positions stay unchanged.
    remaining = list(REPRESENTATIVES[scene])
    label_order = [remaining.pop(0)]
    while remaining:
        previous = label_order[-1]
        variable = max(remaining, key=lambda v: min(abs(v - previous), dimension - abs(v - previous)))
        remaining.remove(variable)
        label_order.append(variable)
    for variable in label_order:
        ax.text(theta[variable - 1], 1.07, str(variable), ha='center', va='center', fontsize=5.8,
                color='black', clip_on=False)
    return 'W90 | ' + ' | '.join(counts) + ' runs'


def register_cambria_math(cache_dir, requested_math=None):
    """Use installed Cambria Math without modifying or installing system fonts.

    Office on macOS stores CambriaMath as face1 of Cambria.ttc. Extract that
    existing local face only into the local render cache; raw font files must
    not be redistributed with the code/data package. Standard font subsets
    embedded by PDF/SVG export remain document content.
    """
    from fontTools.ttLib import TTCollection, TTFont
    cache_dir.mkdir(parents=True, exist_ok=True)
    office_dirs = [Path('/Applications') / app / 'Contents/Resources/DFonts'
                   for app in ['Microsoft Word.app', 'Microsoft PowerPoint.app', 'Microsoft Excel.app']]
    font_dirs = office_dirs + [Path('/Library/Fonts'), Path.home() / 'Library/Fonts',
                              Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts']
    math_candidates = ([Path(requested_math)] if requested_math else [])
    math_candidates += [Path(f.fname) for f in font_manager.fontManager.ttflist if 'cambria math' in f.name.lower()]
    math_candidates += [directory / name for directory in font_dirs
                        for name in ['Cambria.ttc', 'cambria.ttc', 'CambriaMath.ttf', 'cambria math.ttf']]
    for candidate in dict.fromkeys(math_candidates):
        if not candidate.is_file():
            continue
        collection = TTCollection(str(candidate)) if candidate.suffix.lower() == '.ttc' else None
        faces = collection.fonts if collection else [TTFont(str(candidate))]
        try:
            for index, face in enumerate(faces):
                family = face['name'].getDebugName(1) or ''
                fullname = face['name'].getDebugName(4) or ''
                if 'cambria math' not in (family + ' ' + fullname).lower():
                    continue
                if ord('𝑑') not in face.getBestCmap():
                    continue
                target = candidate
                if collection:
                    target = cache_dir / 'CambriaMath.ttf'
                    face.save(str(target))
                font_manager.fontManager.addfont(str(target))
                return {'math': {'source': str(candidate), 'face_index': index, 'full_name': fullname,
                                 'render_file': str(target), 'source_sha256': sha256_file(candidate)},
                        'registration_scope': 'current Python process only; raw fonts excluded from distribution'}
        finally:
            if collection:
                collection.close()
            else:
                faces[0].close()
    raise RuntimeError('Cambria Math with U+1D451 was not found. Set --cambria-font to its local TTF or TTC.')


def build_figure(data_dir, output_dir, qa_dir, cambria_font=None, cambria_italic_font=None):
    font = font_manager.findfont('Arial', fallback_to_default=False)
    math_fonts = register_cambria_math(qa_dir / 'font_cache', cambria_font)
    mpl.rcParams.update({'font.family': 'Arial', 'font.sans-serif': ['Arial'], 'font.size': 6,
        'svg.fonttype': 'none', 'pdf.fonttype': 42, 'ps.fonttype': 42, 'path.simplify': False,
        'legend.frameon': False, 'axes.unicode_minus': False, 'text.usetex': False})
    raw, tests, additions = load_cndi_data(data_dir, output_dir)
    summary = summarize_w90(data_dir, output_dir)
    fig = plt.figure(figsize=(WIDTH_MM / 25.4, HEIGHT_MM / 25.4), facecolor='white')
    title_renderer = fig.canvas.get_renderer()
    name_font = font_manager.FontProperties(family='Arial', weight='bold', size=8.1)
    dimension_font = font_manager.FontProperties(fname=math_fonts['math']['render_file'], size=8.1)
    title_gap = title_renderer.points_to_pixels(1.7) / fig.bbox.width
    axes, ids, counts, centers = [], [], [], []
    header_groups = []
    dimension_labels = []
    for index, scene in enumerate(SCENARIOS):
        row, col = index // 3, index % 3
        # Use a shared column center with room for the cNDI y-axis labels.
        center = SIDE_MARGIN_MM + 8.7 + PANEL_WIDTH_MM / 2 + col * COLUMN_PITCH_MM
        width = PANEL_WIDTH_MM
        left = center - width / 2
        centers.append(center)
        cndi_top = 17.2 + row * ROW_PITCH_MM
        cndi_height = 39.65
        ax = fig.add_axes([left / WIDTH_MM, 1 - (cndi_top + cndi_height) / HEIGHT_MM,
                           width / WIDTH_MM, cndi_height / HEIGHT_MM])
        ax.set_gid(f'cNDI_{scene}')
        axes.append(ax)
        ids.append(f'cNDI_{scene}')
        counts.append(draw_cndi(ax, scene, index, raw, tests))
        radar_top = RADAR_CENTER_TOP_MM + row * ROW_PITCH_MM
        radius = RADAR_RADIUS_MM
        radar = fig.add_axes([(center - radius) / WIDTH_MM,
            1 - (radar_top + radius) / HEIGHT_MM, 2 * radius / WIDTH_MM, 2 * radius / HEIGHT_MM], projection='polar')
        radar.set_gid(f'W90_{scene}')
        axes.append(radar)
        ids.append(f'W90_{scene}')
        draw_w90(radar, scene, summary)
        scene_letter = 'abcdef'[index]
        title_baseline_top = 14.6 + row * ROW_PITCH_MM
        radar_label_top = radar_top - radius - 2.3
        left_label = fig.text((SIDE_MARGIN_MM + col * COLUMN_PITCH_MM + 1.2) / WIDTH_MM, 1 - title_baseline_top / HEIGHT_MM,
                 scene_letter, fontsize=8.1, fontweight='bold', ha='left', va='baseline')
        name = DISPLAY_NAMES[scene]
        dimension = f'(𝑑 = {DIMENSIONS[scene]})'
        name_width = title_renderer.get_text_width_height_descent(name, name_font, False)[0] / fig.bbox.width
        dimension_width = title_renderer.get_text_width_height_descent(
            dimension, dimension_font, False)[0] / fig.bbox.width
        title_left = center / WIDTH_MM - (name_width + title_gap + dimension_width) / 2
        title_y = 1 - title_baseline_top / HEIGHT_MM
        name_label = fig.text(title_left, title_y, name, fontproperties=name_font, va='baseline')
        dimension_label = fig.text(title_left + name_width + title_gap, title_y,
                                   dimension, fontproperties=dimension_font, va='baseline')
        dimension_labels.append(dimension_label)
        top_subpanel = fig.text((SIDE_MARGIN_MM + (col + 1) * COLUMN_PITCH_MM - 1.2) / WIDTH_MM, 1 - title_baseline_top / HEIGHT_MM,
                 scene_letter + '1', fontsize=8.1, fontweight='bold', ha='right', va='baseline')
        fig.text(top_subpanel.get_position()[0], 1 - radar_label_top / HEIGHT_MM,
                 scene_letter + '2', fontsize=8.1, fontweight='bold', ha='right', va='center')
        header_groups.append((scene, [left_label, name_label, dimension_label, top_subpanel]))
    factor_handles = [Line2D([0], [0], linestyle='none', marker='o', markerfacecolor=FACTOR_COLORS[factor],
        markeredgecolor='black', markeredgewidth=.45, markersize=4.25,
        label='Representative factors' if factor == 'Representative' else 'Weakly contributing factors')
        for factor in ['Representative', 'Redundant']]
    factor_handles.append(Line2D([0], [0], color='gray', linestyle='--', lw=.6, label='Uniform-drift reference'))
    fig.legend(handles=factor_handles, ncol=3, loc='center', bbox_to_anchor=(.5, 1 - 3.5 / HEIGHT_MM),
               fontsize=6.3, handlelength=1.8, columnspacing=1.6, handletextpad=.6)
    algorithm_handles = [Line2D([0], [0], color=LINE_COLORS[a], linestyle=LINE_STYLES[a], marker=MARKERS[a],
        markersize=2.8, markerfacecolor='white', markeredgewidth=.45, linewidth=.75,
        label='vanilla ' + ALGORITHM_DISPLAY_NAMES[a]) for a in ['MOBO', 'NSGA']]
    from matplotlib.legend_handler import HandlerTuple
    algorithm_handles.append(tuple(Patch(facecolor=BAND_COLORS[a], alpha=.18,
        edgecolor=BAND_COLORS[a], linewidth=.35) for a in ['MOBO', 'NSGA']))
    fig.legend(handles=algorithm_handles,
               labels=['vanilla MOBO', 'vanilla NSGA-II', 'Across-run IQR (25–75%)'],
               handler_map={tuple: HandlerTuple(ndivide=None, pad=.2)},
               ncol=3, loc='center', bbox_to_anchor=(.5, 1 - 9 / HEIGHT_MM),
               fontsize=6.1, handlelength=1.8, columnspacing=1.4, handletextpad=.6)
    fig.canvas.draw()
    header_alignment = []
    renderer = fig.canvas.get_renderer()
    width_and_label_checks = []
    for index, scene in enumerate(SCENARIOS):
        cndi_axis, radar_axis = axes[2 * index:2 * index + 2]
        cndi_box, radar_box = cndi_axis.get_position(), radar_axis.get_position()
        assert np.isclose((cndi_box.x0 + cndi_box.x1) / 2,
                          (radar_box.x0 + radar_box.x1) / 2, atol=1e-10)
        assert np.isclose(radar_box.width / cndi_box.width, RADAR_TO_CNDI_WIDTH_RATIO, atol=1e-10)
        label_boxes = [label.get_window_extent(renderer) for label in cndi_axis.get_xticklabels()]
        gaps_pt = [(right.x0 - left.x1) * 72 / fig.dpi
                   for left, right in zip(label_boxes, label_boxes[1:])]
        assert min(gaps_pt) >= 1.0, (scene, gaps_pt)
        visible_labels = [cndi_axis.yaxis.label, *cndi_axis.get_xticklabels(),
                          *[text for text in radar_axis.texts if text.get_text()]]
        for label in visible_labels:
            box = label.get_window_extent(renderer)
            assert 0 <= box.x0 < box.x1 <= fig.bbox.x1, (scene, label.get_text(), box)
            assert 0 <= box.y0 < box.y1 <= fig.bbox.y1, (scene, label.get_text(), box)
        width_and_label_checks.append({'scene': scene,
            'cNDI_width_mm': cndi_box.width * WIDTH_MM,
            'radar_width_mm': radar_box.width * WIDTH_MM,
            'horizontal_centers_aligned': True,
            'radar_to_cNDI_width_ratio': radar_box.width / cndi_box.width,
            'axis_labels_inside_canvas': True,
            'adjacent_x_tick_label_gaps_pt': gaps_pt})
    for scene, artists in header_groups:
        bottoms = [artist.get_window_extent(renderer).y0 * 72 / fig.dpi for artist in artists]
        baselines = [artist.get_position()[1] * fig.get_figheight() * 72 for artist in artists]
        spread = max(baselines) - min(baselines)
        assert spread < .01, (scene, baselines)
        header_alignment.append({'scene': scene, 'labels': [artist.get_text() for artist in artists],
                                 'baseline_pt': baselines, 'baseline_spread_pt': spread,
                                 'renderer_outer_bbox_bottom_pt': bottoms,
                                 'note': 'Shared baseline at 8.1 pt. Dimension set in Cambria Math with U+1D451, as in Fig4 v042.'})
    layout_clearances = {'cNDI_to_radar_pt': [], 'between_scene_rows_pt': [],
                         'between_columns_pt': []}
    for index, scene in enumerate(SCENARIOS):
        cndi_axis, radar_axis = axes[2 * index:2 * index + 2]
        tick_bottom = min(label.get_window_extent(renderer).y0
                          for label in cndi_axis.get_xticklabels())
        radar_text_boxes = [text.get_window_extent(renderer) for text in radar_axis.texts
                            if text.get_text()]
        radar_top = max([radar_axis.get_window_extent(renderer).y1]
                        + [box.y1 for box in radar_text_boxes])
        gap = (tick_bottom - radar_top) * 72 / fig.dpi
        assert gap >= 4, (scene, 'cNDI-to-radar', gap)
        layout_clearances['cNDI_to_radar_pt'].append(gap)
        if index < 3:
            radar_bottom = min([radar_axis.get_window_extent(renderer).y0]
                               + [box.y0 for box in radar_text_boxes])
            next_header_top = max(text.get_window_extent(renderer).y1
                                  for text in header_groups[index + 3][1])
            gap = (radar_bottom - next_header_top) * 72 / fig.dpi
            assert gap >= 4, (scene, 'between scene rows', gap)
            layout_clearances['between_scene_rows_pt'].append(gap)
        if index % 3 < 2:
            right_neighbor = axes[2 * (index + 1)]
            gap = (right_neighbor.get_tightbbox(renderer).x0
                   - cndi_axis.get_tightbbox(renderer).x1) * 72 / fig.dpi
            assert gap >= 3, (scene, 'between columns', gap)
            layout_clearances['between_columns_pt'].append(gap)
    cndi_ids, radar_ids = ids[::2], ids[1::2]
    row_groups = [cndi_ids[:3], radar_ids[:3], cndi_ids[3:], radar_ids[3:]]
    column_groups = [[group[j], group[j + 3]] for group in [cndi_ids, radar_ids] for j in range(3)]
    require_matplotlib_panel_alignment(fig, axes=axes, panel_ids=ids, row_groups=row_groups,
        column_groups=column_groups, json_out=qa_dir / 'alignment.json', overlay_svg=qa_dir / 'alignment.svg',
        tolerance_pt=1.5, gutter_tolerance_pt=1.5, strict=True)
    stem = output_dir / 'Fig6_cNDI_W90_native'
    fig.savefig(str(stem) + '.svg')
    # Older PDF backends can split the non-BMP mathematical d into two missing glyphs.
    # Outline only the dimension texts in PDF and keep them editable in SVG.
    pdf_dimension_paths = []
    for label in dimension_labels:
        x, y = label.get_position()
        transform = (mpl.transforms.Affine2D().scale(1 / 72) + fig.dpi_scale_trans
                     + mpl.transforms.ScaledTranslation(x, y, fig.transFigure))
        path = TextPath((0, 0), label.get_text(), prop=dimension_font)
        patch = PathPatch(path, transform=transform, facecolor=label.get_color(), edgecolor='none')
        fig.add_artist(patch)
        pdf_dimension_paths.append(patch)
        label.set_visible(False)
    try:
        fig.savefig(str(stem) + '.pdf')
    finally:
        for patch, label in zip(pdf_dimension_paths, dimension_labels):
            patch.remove()
            label.set_visible(True)
    fig.savefig(str(stem) + '.png', dpi=600)
    fig.savefig(str(stem) + '.tiff', dpi=600, pil_kwargs={'compression': 'tiff_lzw'})
    fig.savefig(str(stem) + '.preview.png', dpi=300)
    plt.close(fig)
    manifest = [{'path': str(path.relative_to(data_dir)), 'sha256': sha256_file(path)}
                for path in sorted(data_dir.rglob('*')) if path.is_file()]
    metadata = {'input_manifest': manifest, 'cNDI_saved_rows': len(raw) - additions, 'cNDI_added_rows': additions,
        'cNDI_total_rows_plotted': len(raw), 'cNDI_observations_by_scene': counts,
        'W90_summaries': len(summary), 'data_input_only': True, 'SVG_inputs': 0,
        'imports_other_project_plot_scripts': False, 'font_path': font,
        'title_math_fonts': math_fonts, 'footer_displayed': False,
        'algorithm_line_colors': LINE_COLORS, 'algorithm_band_colors': BAND_COLORS,
        'algorithm_line_styles': LINE_STYLES, 'IQR_band_alpha': .18,
        'IQR_boundary_linewidth_pt': .35, 'IQR_boundary_alpha': .72,
        'median_linewidth_pt': .8, 'size_mm': [WIDTH_MM, HEIGHT_MM],
        'panel_width_mm': PANEL_WIDTH_MM,
        'radar_to_cNDI_width_ratio': RADAR_TO_CNDI_WIDTH_RATIO,
        'width_and_label_checks': width_and_label_checks,
        'layout_clearances_pt': layout_clearances,
        'row_pitch_mm': ROW_PITCH_MM,
        'side_margin_mm': SIDE_MARGIN_MM,
        'column_pitch_mm': COLUMN_PITCH_MM,
        'panel_label_layout': 'Scene letter and cNDI label share header baseline; paired cNDI/radar labels share the same right edge',
        'radar_variable_label_radius': 1.07, 'radar_radius_mm': RADAR_RADIUS_MM,
        'radar_markers': {'factor_type': 'Representative', 'facecolor': FACTOR_COLORS['Representative'],
                          'edgecolor': 'white', 'edgewidth_pt': .45, 'size_pt2': 8,
                          'redundant_markers_displayed': False},
        'radar_important_axis_arrows': {'variables': REPRESENTATIVES, 'tail_radius': 1.0,
                                       'tip_radius': RADAR_ARROW_TIP_RADIUS, 'direction': 'toward origin',
                                       'tip_radius_overrides': [
                                           {'scene': scene, 'variable': variable, 'tip_radius': radius}
                                           for (scene, variable), radius in RADAR_ARROW_TIP_OVERRIDES.items()],
                                       'linewidth_pt': RADAR_ARROW_LINEWIDTH_PT,
                                       'mutation_scale': RADAR_ARROW_HEAD_SCALE,
                                       'color': FACTOR_COLORS['Representative']},
        'header_alignment': header_alignment, 'W90_run_captions_displayed': False,
        'legend_algorithm_names': ['vanilla MOBO', 'vanilla NSGA-II'],
        'algorithm_display_names': ALGORITHM_DISPLAY_NAMES,
        'IQR_legend': 'Across-run IQR (25–75%)',
        'radar_centers_x_mm': centers,
        'radar_centers_top_mm': [RADAR_CENTER_TOP_MM] * 3 + [RADAR_CENTER_TOP_MM + ROW_PITCH_MM] * 3,
        'versions': {'python': platform.python_version(), 'numpy': np.__version__, 'pandas': pd.__version__,
                     'matplotlib': mpl.__version__, 'sklearn': sklearn.__version__},
        'annotation_method': 'Saved original one-sided factor-run tests retained; no new inference on independence.',
        'WFG3_XLO': 'Supplement computed from saved PS/PF; may differ from legacy SVG; original5845rows unchanged.',
        'partition_scope': 'cNDI original adaptive per-run regions; W90 frozen commonK5 primary per-run summaries.'}
    (qa_dir / 'render_metadata.json').write_text(json.dumps(metadata, indent=2) + '\n')
    print(f'Native figure completed: {len(raw)} cNDI observations, {len(summary)} W90 summaries; no SVG input.')


def figure_main():
    default_data = HERE / 'data'
    default_output = HERE / 'output'
    parser = argparse.ArgumentParser(description='Draw cNDI and W90 natively from numerical CSV/NPY data.')
    parser.add_argument('--data-dir', type=Path, default=default_data)
    parser.add_argument('--out-dir', type=Path, default=default_output)
    parser.add_argument('--qa-dir', type=Path)
    parser.add_argument('--cambria-font', type=Path, help='Optional CambriaMathTTF or CambriaTTC file.')
    parser.add_argument('--cambria-italic-font', type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    qa = args.qa_dir or args.out_dir / 'qa'
    args.out_dir.mkdir(parents=True, exist_ok=True)
    qa.mkdir(parents=True, exist_ok=True)
    build_figure(args.data_dir.resolve(), args.out_dir.resolve(), qa.resolve(), args.cambria_font, args.cambria_italic_font)


if __name__ == '__main__':
    figure_main()
