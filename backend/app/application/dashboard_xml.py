"""Dashboard <-> XML serialization.

Dashboards are persisted as XML (and loaded from it every time). ElementTree
escapes/unescapes text and attribute values, so SQL with <, >, & round-trips
safely without manual CDATA handling.
"""
from __future__ import annotations

import datetime as dt
from xml.etree import ElementTree as ET

from app.domain.dashboard import (
    ChartType,
    Dashboard,
    GridPos,
    WidgetSpec,
)


def to_xml(dash: Dashboard) -> str:
    root = ET.Element("dashboard", {
        "schema_version": dash.schema_version,
        "id": dash.dashboard_id,
        "org": dash.org_id,
        "data_source": dash.data_source_id,
        "title": dash.title,
        "version": str(dash.version),
        "created_at": dash.created_at.isoformat(),
        "updated_at": dash.updated_at.isoformat(),
    })
    if dash.domain:
        root.set("domain", dash.domain)

    widgets_el = ET.SubElement(root, "widgets")
    for w in dash.widgets:
        w_el = ET.SubElement(widgets_el, "widget",
                             {"id": w.id, "type": w.chart_type.value, "title": w.title})
        ET.SubElement(w_el, "grid", {k: str(v) for k, v in w.grid.model_dump().items()})
        enc = {k: str(v) for k, v in w.encoding.items() if v is not None}
        ET.SubElement(w_el, "encoding", enc)
        sql_el = ET.SubElement(w_el, "sql")
        sql_el.text = w.sql
        if w.rationale:
            ET.SubElement(w_el, "rationale").text = w.rationale
        if w.note:
            ET.SubElement(w_el, "note").text = w.note

    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="unicode", xml_declaration=True)


def from_xml(xml: str) -> Dashboard:
    root = ET.fromstring(xml)
    widgets: list[WidgetSpec] = []
    widgets_el = root.find("widgets")
    for w_el in (list(widgets_el) if widgets_el is not None else []):
        grid_el = w_el.find("grid")
        grid = GridPos(**{k: int(v) for k, v in (grid_el.attrib if grid_el is not None else {}).items()})
        enc_el = w_el.find("encoding")
        encoding = dict(enc_el.attrib) if enc_el is not None else {}
        sql_el = w_el.find("sql")
        rationale_el = w_el.find("rationale")
        note_el = w_el.find("note")
        widgets.append(WidgetSpec(
            id=w_el.get("id"), title=w_el.get("title", ""),
            chart_type=ChartType(w_el.get("type")),
            sql=(sql_el.text if sql_el is not None else "") or "",
            encoding=encoding, grid=grid,
            rationale=(rationale_el.text if rationale_el is not None else None),
            note=(note_el.text if note_el is not None else None)))

    return Dashboard(
        schema_version=root.get("schema_version", "1.0"),
        dashboard_id=root.get("id"),
        org_id=root.get("org"),
        data_source_id=root.get("data_source"),
        title=root.get("title", ""),
        domain=root.get("domain"),
        widgets=widgets,
        version=int(root.get("version", "1")),
        created_at=_dt(root.get("created_at")),
        updated_at=_dt(root.get("updated_at")),
    )


def _dt(value: str | None) -> dt.datetime:
    return dt.datetime.fromisoformat(value) if value else dt.datetime.now(dt.UTC)
