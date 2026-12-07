# Alameri AutoCAD MCP

**Dr. Ibrahim M.A. Alameri** · AutoCAD integration for Windows

Use the active desktop AutoCAD drawing from Claude Code, OpenAI Codex, or an eligible ChatGPT workspace. The training workflow reads drawing geometry and annotations, drafts a quantity takeoff, and inserts an editable AutoCAD table with explicit text sizing.

## Requirements

- Windows with desktop AutoCAD installed, licensed and already open.
- Python 3.11+ and [uv](https://docs.astral.sh/uv/getting-started/installation/).
- AutoCAD and the local MCP client must run in the same Windows interactive session, as the same user and at the same elevation level.

Extract the project to a local folder, open PowerShell in that folder, and run:

```powershell
uv sync
```

## Claude Code and Codex (local)

In the same PowerShell directory, run the command for your client:

```powershell
$project = (Get-Location).Path
claude mcp add --transport stdio --scope user alameri-autocad -- uv run --directory "$project" python server.py
codex mcp add alameri-autocad -- uv run --directory "$project" python server.py
```

Use `claude mcp list` or `codex mcp list` to check registration. Open a DWG and call `drawing_info` before drawing or saving.

## ChatGPT web

With [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels) and custom MCP access enabled for your workspace, start the local HTTP server:

```powershell
uv run python server.py --transport streamable-http
```

Point your workspace's tunnel to `http://127.0.0.1:8765/mcp` and select that tunnel when adding a custom MCP server in ChatGPT. The HTTP listener binds only to loopback. Each instructor runs their own local instance and creates their own workspace connection. GitHub serves the source files.

## Tools and files

| Tool | Action |
| --- | --- |
| drawing_info | Active drawing name and identity, unit metadata and entity count |
| inspect_model | Read model-space entities, displayed annotations, measurements and available bounds |
| inspect_block | Inspect block-definition entities and nested references |
| draw_marks | Draw lines, circles and text |
| add_boq_table | Insert an editable native AutoCAD table with widths and text sizing |
| zoom_extents | Fit the active drawing to its window |
| save_dwg_copy | Save a new DWG in the output folder |

Output defaults to the project's `drawings` folder. Set `ALAMERI_CAD_ROOT` before launching the MCP client to change the output folder. Writes require the current drawing identity returned by `drawing_info`. Save-copy changes the active document path to the copy. Existing files are preserved. CAD operations use explicit tools and require a local AutoCAD session.

## Live training prompt

> Read the active AutoCAD drawing. Verify units against one written dimension. Measure available closed boundaries and openings, record the source and calculation for each quantity, and flag ambiguous boundaries or missing dimensions. Inspect block definitions separately and avoid double-counting their contents. Add an editable BOQ table beside the plan with readable text and save a new DWG. Report the available and pending quantities.

For nested blocks, apply each reference's insertion, scale and rotation before using definition geometry as instance geometry. Check AutoCAD's reported hatch area against visible loops where possible. Drawings with proxy objects, unresolved references or ambiguous boundaries can require a manual check in AutoCAD. Treat quantity totals as takeoff results scoped to the inspected sheets.

## AutoCAD toolbar (v0.2.0)

In desktop AutoCAD on Windows, run `APPLOAD` and load `Alameri-MCP-Toolbar.lsp` from an approved trusted folder. Use the Startup Suite in APPLOAD to load it in future sessions.

- **MCP On / Off** enables or blocks new CAD requests from the running MCP server for the current Windows user. It does not start the Python process or interrupt a request already in progress.
- **MCP Status** shows the local access switch. The client still starts its own stdio server, or uses the running HTTP server for a tunnel.
- **Contact Dr. Alameri** displays the author and opens the project's GitHub Issues for support.
- **MCP Updates** opens the GitHub Releases page. In GitHub, select Watch > Custom > Releases for notifications about newly published versions. Install new versions manually.

Toolbar commands are also available at the AutoCAD command line: ALAMERIMCPBAR, ALAMERIMCPTOGGLE, ALAMERIMCPSTATUS, ALAMERIMCPCONTACT, ALAMERIMCPUPDATES.

If you previously loaded the preview toolbar, reload the updated LSP to repair its existing buttons. The toolbar docks at the top of AutoCAD. Run ALAMERIMCPICONS once and select alameri-power-16.bmp from the extracted folder if the buttons show question marks. This remembers the icon folder in your AutoCAD profile. Keep all BMP files beside one another.
