from __future__ import annotations

import base64
import html
import re
import zlib
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree as ET

from .common import clean_text, sanitize_sensitive, sensitivity_level, stable_id


def parse_drawio_file(path: Path, source_id: str) -> dict[str, list[dict]]:
    """Parse Draw.io XML into pages, lanes, nodes, edges, and page-level evidence.

    Draw.io saves both plain XML and compressed base64 page payloads.  Supporting
    both formats keeps the importer usable when diagrams are later exported from
    a browser rather than the desktop editor.
    """

    root = ET.parse(path).getroot()
    diagrams: list[dict] = []
    lanes: list[dict] = []
    nodes: list[dict] = []
    edges: list[dict] = []
    evidence: list[dict] = []

    for page_index, page in enumerate(root.findall("diagram"), start=1):
        model = _page_model(page)
        if model is None:
            continue
        page_name = clean_text(page.get("name", "")) or f"page-{page_index}"
        diagram_id = stable_id("SWD", source_id, page_index, page_name)
        parsed = _parse_page(model, diagram_id)
        title = parsed["title"] or page_name
        evidence_id = stable_id("EVD", source_id, "drawio", page_index, title)
        diagrams.append(
            {
                "diagram_id": diagram_id,
                "source_id": source_id,
                "source_file": path.name,
                "source_path": str(path).replace("\\", "/"),
                "page_name": page_name,
                "page_index": page_index,
                "title": title,
                "owner_org": "",
                "owner_parent_org": "",
                "matter_id": "",
                "matter_name": "",
                "mapping_confidence": "unmapped",
                "canvas_width": parsed["canvas_width"],
                "canvas_height": parsed["canvas_height"],
                "lane_count": len(parsed["lanes"]),
                "node_count": len(parsed["nodes"]),
                "edge_count": len(parsed["edges"]),
                "evidence_id": evidence_id,
            }
        )
        lanes.extend(parsed["lanes"])
        nodes.extend(parsed["nodes"])
        edges.extend(parsed["edges"])
        node_labels = [row["label"] for row in parsed["nodes"] if row.get("label")]
        lane_labels = [row["lane_name"] for row in parsed["lanes"] if row.get("lane_name")]
        chunk_text = "\n".join(
            [
                f"泳道图事项：{title}",
                f"页面：{page_name}",
                f"泳道：{'；'.join(lane_labels)}",
                f"节点：{' → '.join(node_labels)}",
            ]
        )[:10000]
        evidence.append(
            {
                "evidence_id": evidence_id,
                "source_id": source_id,
                "chunk_type": "Draw.io泳道图页面",
                "chunk_text": sanitize_sensitive(chunk_text),
                "page_or_sheet": page_name,
                "row_number": page_index,
                "related_entity": diagram_id,
                "confidentiality_level": sensitivity_level(chunk_text),
                "embedding_id": stable_id("EMB", evidence_id),
            }
        )

    return {"diagrams": diagrams, "lanes": lanes, "nodes": nodes, "edges": edges, "evidence": evidence}


def map_swimlane_diagrams(diagrams: list[dict], matters: list[dict], orgs: list[dict]) -> list[dict]:
    """Link each page to its matter with a conservative title and owner match."""

    org_by_id = {row.get("org_id", ""): row for row in orgs}
    for diagram in diagrams:
        owner_candidates = _owner_candidates(diagram.get("source_file", ""), orgs)
        if owner_candidates:
            owner = owner_candidates[0]
            diagram["owner_org"] = owner.get("org_name", "")
            diagram["owner_parent_org"] = owner.get("parent_org", "")
        candidate_matters = [
            row for row in matters if not owner_candidates or row.get("org_id", "") in {org.get("org_id", "") for org in owner_candidates}
        ]
        best_matter: dict | None = None
        best_score = 0.0
        for matter in candidate_matters:
            score = _matter_similarity(diagram.get("title", ""), matter.get("matter_name", ""))
            owner = org_by_id.get(matter.get("org_id", ""), {})
            if owner_candidates and owner.get("org_id", "") == owner_candidates[0].get("org_id", ""):
                score += 0.04
            if score > best_score:
                best_score = score
                best_matter = matter
        if best_matter and best_score >= 0.62:
            diagram["matter_id"] = best_matter.get("matter_id", "")
            diagram["matter_name"] = best_matter.get("matter_name", "")
            diagram["mapping_confidence"] = "exact" if best_score >= 0.98 else "candidate"
            if not diagram["owner_org"]:
                owner = org_by_id.get(best_matter.get("org_id", ""), {})
                diagram["owner_org"] = owner.get("org_name", "")
                diagram["owner_parent_org"] = owner.get("parent_org", "")
    return diagrams


def _page_model(page: ET.Element) -> ET.Element | None:
    direct = page.find("mxGraphModel")
    if direct is not None:
        return direct
    payload = clean_text(page.text)
    if not payload:
        return None
    try:
        decoded = base64.b64decode(payload)
        xml = zlib.decompress(decoded, -15).decode("utf-8")
        return ET.fromstring(unquote(xml))
    except Exception:
        return None


def _parse_page(model: ET.Element, diagram_id: str) -> dict:
    cells = []
    for cell in model.findall("./root/mxCell"):
        geometry = cell.find("mxGeometry")
        if geometry is None:
            continue
        item = {
            "cell_id": cell.get("id", ""),
            "parent": cell.get("parent", ""),
            "source": cell.get("source", ""),
            "target": cell.get("target", ""),
            "vertex": cell.get("vertex") == "1",
            "edge": cell.get("edge") == "1",
            "label": _clean_label(cell.get("value", "")),
            "style": cell.get("style", ""),
            "x": _float(geometry.get("x")),
            "y": _float(geometry.get("y")),
            "width": _float(geometry.get("width")),
            "height": _float(geometry.get("height")),
        }
        cells.append(item)

    lane_headers = _find_lane_headers(cells)
    header_ids = {lane["header_cell_id"] for lane in lane_headers}
    body_ids = {lane["body_cell_id"] for lane in lane_headers}
    lanes = [
        {
            "lane_id": stable_id("SWL", diagram_id, lane["header_cell_id"]),
            "diagram_id": diagram_id,
            "lane_name": lane["lane_name"],
            "x": lane["x"],
            "y": lane["y"],
            "width": lane["width"],
            "height": lane["height"],
            "header_cell_id": lane["header_cell_id"],
            "body_cell_id": lane["body_cell_id"],
            "body_y": lane["body_y"],
            "body_height": lane["body_height"],
        }
        for lane in lane_headers
    ]
    node_cells = [
        cell
        for cell in cells
        if cell["vertex"]
        and cell["cell_id"] not in header_ids
        and cell["cell_id"] not in body_ids
        and _is_visible_node(cell)
    ]
    node_id_by_cell = {cell["cell_id"]: stable_id("SWN", diagram_id, cell["cell_id"]) for cell in node_cells}
    nodes = [
        {
            "node_id": node_id_by_cell[cell["cell_id"]],
            "diagram_id": diagram_id,
            "original_cell_id": cell["cell_id"],
            "node_type": _node_type(cell["style"]),
            "label": cell["label"],
            "lane_id": _lane_for_cell(cell, lanes),
            "x": cell["x"],
            "y": cell["y"],
            "width": cell["width"],
            "height": cell["height"],
            "style": cell["style"],
        }
        for cell in node_cells
    ]
    edges = [
        {
            "edge_id": stable_id("SWE", diagram_id, cell["cell_id"]),
            "diagram_id": diagram_id,
            "original_cell_id": cell["cell_id"],
            "source_node_id": node_id_by_cell[cell["source"]],
            "target_node_id": node_id_by_cell[cell["target"]],
            "label": cell["label"],
            "style": cell["style"],
        }
        for cell in cells
        if cell["edge"] and cell["source"] in node_id_by_cell and cell["target"] in node_id_by_cell
    ]
    labels = [cell["label"] for cell in cells if cell["label"]]
    title = next((label.removeprefix("业务事项：").strip() for label in labels if label.startswith("业务事项：")), "")
    if not title:
        title = labels[0] if labels else ""
    width = max([cell["x"] + cell["width"] for cell in node_cells + [dict(x=lane["x"], width=lane["width"]) for lane in lanes]] or [1000]) + 40
    height = max([cell["y"] + cell["height"] for cell in node_cells + [dict(y=lane["y"], height=lane["height"]) for lane in lanes]] or [700]) + 40
    return {"title": title, "lanes": lanes, "nodes": nodes, "edges": edges, "canvas_width": width, "canvas_height": height}


def _find_lane_headers(cells: list[dict]) -> list[dict]:
    vertices = [cell for cell in cells if cell["vertex"]]
    bodies = [cell for cell in vertices if not cell["label"] and cell["width"] >= 100 and cell["height"] >= 100]
    lanes = []
    for header in vertices:
        if not header["label"] or header["width"] < 100 or header["height"] > 90:
            continue
        body = next(
            (
                candidate
                for candidate in bodies
                if abs(candidate["x"] - header["x"]) <= 2
                and abs(candidate["width"] - header["width"]) <= 2
                and 0 <= candidate["y"] - (header["y"] + header["height"]) <= 4
            ),
            None,
        )
        if body is None:
            continue
        lanes.append(
            {
                "header_cell_id": header["cell_id"],
                "body_cell_id": body["cell_id"],
                "lane_name": header["label"],
                "x": header["x"],
                "y": header["y"],
                "width": header["width"],
                "height": header["height"] + body["height"],
                "body_y": body["y"],
                "body_height": body["height"],
            }
        )
    return lanes


def _is_visible_node(cell: dict) -> bool:
    if cell["width"] <= 0 or cell["height"] <= 0:
        return False
    if cell["label"].startswith("业务事项："):
        return False
    style = cell["style"]
    return bool(cell["label"] or "ellipse" in style or "rhombus" in style or "shape=" in style)


def _node_type(style: str) -> str:
    if "rhombus" in style:
        return "gateway"
    if "ellipse" in style:
        return "event"
    if "document" in style:
        return "document"
    return "activity"


def _lane_for_cell(cell: dict, lanes: list[dict]) -> str:
    center_x = cell["x"] + cell["width"] / 2
    center_y = cell["y"] + cell["height"] / 2
    for lane in lanes:
        if lane["x"] <= center_x <= lane["x"] + lane["width"] and lane["body_y"] <= center_y <= lane["body_y"] + lane["body_height"]:
            return lane["lane_id"]
    return ""


def _owner_candidates(source_file: str, orgs: list[dict]) -> list[dict]:
    name = _compact(source_file.removesuffix(".drawio"))
    scored = []
    for org in orgs:
        org_name = _compact(org.get("org_name", ""))
        if not org_name or org_name not in name:
            continue
        score = 1.0
        parent = _compact(org.get("parent_org", ""))
        if parent and parent in name:
            score += 0.2
        if "厅" in name and "交通运输厅" in parent:
            score += 0.1
        scored.append((score, org))
    return [row for _, row in sorted(scored, key=lambda item: item[0], reverse=True)]


def _matter_similarity(title: str, matter_name: str) -> float:
    a = _compact(re.sub(r"^(业务事项|事项)：?", "", title))
    b = _compact(matter_name)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if a in b or b in a:
        return 0.92
    return SequenceMatcher(None, a, b).ratio()


def _clean_label(value: str) -> str:
    text = html.unescape(value or "")
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    return clean_text(text)


def _compact(value: str) -> str:
    return "".join(ch for ch in str(value or "") if not ch.isspace() and ch not in "，。；;、（）()")


def _float(value: str | None) -> float:
    try:
        return float(value or 0)
    except ValueError:
        return 0.0
