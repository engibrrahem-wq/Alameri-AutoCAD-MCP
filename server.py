"""AutoCAD MCP by Dr. Ibrahim M.A. Alameri."""
from contextlib import contextmanager
from math import isfinite
import os
from pathlib import Path
from threading import RLock
from typing import Annotated, Literal

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

mcp = FastMCP("Alameri AutoCAD", host="127.0.0.1", port=8765)
lock = RLock()
root = Path(os.environ.get("ALAMERI_CAD_ROOT", Path(__file__).parent / "drawings")).resolve()
read_only = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
write = ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False)
Point = tuple[float, float]

@contextmanager
def session(expected: str | None = None):
    if os.name != "nt":
        raise RuntimeError("A Windows PC with desktop AutoCAD is required.")
    profile = os.environ.get("LOCALAPPDATA")
    if profile and (Path(profile) / "AlameriAutoCADMCP.disabled").exists():
        raise RuntimeError("AutoCAD MCP access is OFF. Enable it on the Alameri MCP toolbar.")
    import pythoncom
    import win32com.client
    with lock:
        pythoncom.CoInitialize()
        try:
            try:
                app = win32com.client.GetActiveObject("AutoCAD.Application")
            except pythoncom.com_error as exc:
                raise RuntimeError("Open AutoCAD and run the MCP client as the same Windows user and elevation.") from exc
            if not app.Documents.Count:
                raise RuntimeError("Open a drawing in AutoCAD first.")
            doc = app.ActiveDocument
            if expected is not None and doc.FullName.casefold() != expected.casefold():
                raise ValueError("The active drawing changed. Call drawing_info again.")
            yield app, doc
        finally:
            pythoncom.CoUninitialize()

def point(xy: Point):
    import pythoncom
    from win32com.client import VARIANT
    if not all(isfinite(v) for v in xy):
        raise ValueError("Coordinates must be finite.")
    return VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, (*xy, 0.0))

def optional(obj, attr, default=None):
    try:
        return getattr(obj, attr)
    except Exception:
        return default

@mcp.tool(annotations=read_only)
def drawing_info() -> dict:
    """Get the active DWG identity and model-space unit metadata."""
    with session() as (app, doc):
        return {"name": doc.Name, "identity": doc.FullName, "acad_version": app.Version,
                "insunits": doc.GetVariable("INSUNITS"), "model_entities": doc.ModelSpace.Count,
                "drawings": [item.Name for item in app.Documents]}

def describe(entity) -> dict:
    result = {"handle": entity.Handle, "type": entity.ObjectName, "layer": entity.Layer}
    for attr in ("Area", "Length", "Closed", "TextString", "Measurement", "TextOverride",
                 "EffectiveName", "Name", "Radius", "InsertionPoint", "XScaleFactor",
                 "YScaleFactor", "Rotation", "PatternName"):
        value = optional(entity, attr)
        if value is not None:
            result[attr] = value
    try:
        result["bounds"] = entity.GetBoundingBox()
    except Exception:
        pass
    return result

@mcp.tool(annotations=read_only)
def inspect_model(offset: Annotated[int, Field(ge=0)] = 0,
                  limit: Annotated[int, Field(ge=1, le=300)] = 100,
                  layer: str | None = None) -> dict:
    """Read model-space areas, lengths, dimensions, labels and bounding boxes in drawing units. Pass along next_offset."""
    with session() as (_, doc):
        model = doc.ModelSpace
        end = min(offset + limit, model.Count)
        result = []
        for index in range(offset, end):
            entity = model.Item(index)
            if layer is None or entity.Layer.casefold() == layer.casefold():
                result.append(describe(entity))
        return {"drawing": doc.FullName, "entities": result,
                "next_offset": end if end < model.Count else None}

@mcp.tool(annotations=read_only)
def inspect_block(name: str, offset: Annotated[int, Field(ge=0)] = 0,
                  limit: Annotated[int, Field(ge=1, le=200)] = 100) -> dict:
    """Read a block definition, including nested reference names. Geometry is in definition coordinates."""
    with session() as (_, doc):
        block = doc.Blocks.Item(name)
        end = min(offset + limit, block.Count)
        return {"name": name, "entities": [describe(block.Item(i)) for i in range(offset, end)],
                "next_offset": end if end < block.Count else None}

@mcp.tool(annotations=read_only)
def zoom_extents(expected_drawing: str) -> str:
    """Fit the active drawing on screen."""
    with session(expected_drawing) as (app, _):
        app.ZoomExtents()
        return "Zoomed to extents."

class Mark(BaseModel):
    kind: Literal["line", "circle", "text"]
    start: Point
    end: Point | None = None
    size: Annotated[float, Field(gt=0, allow_inf_nan=False)] = 2.5
    text: Annotated[str, Field(max_length=500)] = ""

@mcp.tool(annotations=write)
def draw_marks(expected_drawing: str, marks: Annotated[list[Mark], Field(min_length=1, max_length=150)]) -> dict:
    """Add lines, circles or annotations to model space and return their handles."""
    for mark in marks:
        if mark.kind == "line" and (mark.end is None or mark.start == mark.end):
            raise ValueError("Each line needs a distinct end point.")
        if mark.kind == "text" and not mark.text.strip():
            raise ValueError("Text must be nonempty.")
        if not all(isfinite(v) for xy in (mark.start, mark.end or mark.start) for v in xy):
            raise ValueError("Coordinates must be finite.")
    with session(expected_drawing) as (_, doc):
        model = doc.ModelSpace
        items = []
        try:
            for mark in marks:
                if mark.kind == "line":
                    obj = model.AddLine(point(mark.start), point(mark.end))
                elif mark.kind == "circle":
                    obj = model.AddCircle(point(mark.start), mark.size)
                else:
                    obj = model.AddText(mark.text, point(mark.start), mark.size)
                items.append(obj)
            return {"handles": [obj.Handle for obj in items]}
        except Exception:
            for obj in reversed(items):
                obj.Delete()
            raise

Positive = Annotated[float, Field(gt=0, allow_inf_nan=False)]

@mcp.tool(annotations=write)
def add_boq_table(expected_drawing: str, insertion: Point, title: str, headers: list[str],
                  rows: list[list[str]], widths: list[Positive], row_height: Positive,
                  text_height: Positive) -> dict:
    """Create an editable native BOQ table. Sizes are in drawing units; choose a scale readable at plan extents."""
    if not 2 <= len(headers) <= 8 or len(widths) != len(headers) or not 1 <= len(rows) <= 80:
        raise ValueError("Use 2–8 columns and 1–80 body rows.")
    if any(len(row) != len(headers) for row in rows):
        raise ValueError("All rows must match the header column count.")
    if text_height > row_height / 2:
        raise ValueError("Use a text height no greater than half the row height.")
    with session(expected_drawing) as (_, doc):
        table = doc.ModelSpace.AddTable(point(insertion), len(rows) + 2, len(headers), row_height, min(widths))
        try:
            table.RegenerateTableSuppressed = True
            for col, width in enumerate(widths):
                table.SetColumnWidth(col, width)
            table.SetText(0, 0, title)
            table.SetCellTextHeight(0, 0, text_height)
            for row, values in enumerate([headers, *rows], start=1):
                for col, value in enumerate(values):
                    table.SetText(row, col, value)
                    table.SetCellTextHeight(row, col, text_height)
            table.RegenerateTableSuppressed = False
            table.Update()
            return {"handle": table.Handle, "body_rows": len(rows)}
        except Exception:
            table.Delete()
            raise

@mcp.tool(annotations=write)
def save_dwg_copy(expected_drawing: str, filename: str) -> dict:
    """Save the active drawing under a new name in the configured output folder and switch its active path to the copy."""
    parsed = Path(filename)
    if parsed.name != filename or parsed.suffix.lower() != ".dwg" or ":" in filename:
        raise ValueError("Provide a plain filename ending in .dwg.")
    with session(expected_drawing) as (_, doc):
        root.mkdir(parents=True, exist_ok=True)
        target = root / filename
        if target.exists():
            raise FileExistsError("Choose a new filename; existing files are preserved.")
        if target.resolve().parent != root:
            raise ValueError("The output path must remain in the configured folder.")
        doc.SaveAs(str(target))
        return {"saved": doc.FullName}

if __name__ == "__main__":
    import argparse
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--transport", choices=["stdio", "streamable-http"], default="stdio")
    args = cli.parse_args()
    mcp.run(transport=args.transport)
