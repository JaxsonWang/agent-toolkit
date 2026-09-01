---
name: figma-mcp-bridge
description: Inspect, understand, edit, create, animate, or export live Figma design files through the Figma MCP Bridge plugin and MCP server. Use for connected Figma file, selection, node, style, variable, screenshot, layout, content, or Motion API work; do not use for Figma REST API or Code Connect workflows that need capabilities outside this bridge.
metadata:
  short-description: Work with live Figma files through Figma MCP Bridge
---

# Figma MCP Bridge

This skill accompanies
[`gethopp/figma-mcp-bridge`](https://github.com/gethopp/figma-mcp-bridge).

Use the configured `figma-bridge` MCP tools to operate on Figma documents that
have the Figma MCP Bridge plugin open. Match tools by their final tool name; the
host may add an MCP namespace prefix.

## Establish the target

1. Verify that the bridge tools are available, then call `list_files` before
   any document operation.
2. If no files are listed, ask the user to open the Figma MCP Bridge plugin in
   the target Figma file and keep it running. Do not substitute the Figma REST
   API: this bridge exists to operate through the live plugin connection.
3. Resolve one exact `fileKey` from the user's request and the returned file
   names. If several files remain plausible, ask which listed file to use.
4. Pass that `fileKey` on every later tool call, even when only one file is
   currently connected. This prevents a workflow from switching files if
   another plugin connection appears mid-task.
5. Keep node IDs in Figma colon form such as `4029:12345`. Preserve instance
   child IDs such as `I12740:17806;12740:17793`; never convert them to hyphens.

## Inspect before acting

- Start focused work with `get_metadata`, `get_selection`, and
  `get_design_context`. The context tool reads the current selection when one
  exists and otherwise reads the current page; its default depth is 2.
- Prefer `get_node` for exact node state and `get_document` only when the wider
  current-page tree is genuinely needed. Increase context depth only when the
  truncated child counts show that the task requires it.
- Read `get_variable_defs` and `get_styles` before implementing or changing a
  token-driven design. Treat the returned local variables and styles as the
  design source of truth; this bridge reads but does not author them.
- Use `get_screenshot` for visual evidence. A screenshot does not replace the
  node tree, layout properties, text values, or tokens; use both structural and
  visual evidence for design-to-code or parity work.
- `get_document`, `get_selection`, and `get_design_context` reflect Figma's
  current page/selection. When another existing page cannot be inspected
  adequately by its page node ID, have the user switch to that page in Figma.

## Apply edits

- Mutating tools require the plugin to be open in Figma's design editor and the
  current user to have edit permission. Dev Mode supports reads plus
  `set_selection` and `scroll_and_zoom_into_view`, but rejects other edits.
- Before changing an existing node, fetch it with `get_node`. Use the narrowest
  mutation tool and preserve unrelated properties.
- Treat paint and effect setters as replacements: `set_solid_fill` and
  `set_gradient_fill` replace the selected fill or stroke paint, and
  `set_effects` replaces the complete effects list. Read existing values first
  when the user expects any of them to remain.
- For newly created content, retain every returned node or page ID and pass
  `parentId` explicitly. A new page's `pageId` can be used immediately as the
  parent for frames, text, shapes, and images without switching the editor.
- Work in coherent, reviewable batches. After each batch, verify returned IDs
  with `get_node`; use `get_screenshot` as well for changes affecting layout,
  paint, typography, imagery, or motion.
- Use `delete_nodes` only for the exact nodes requested for deletion and pass
  `confirm: true`. `ungroup_node` also removes its wrapper, so verify the target
  and parent before calling it.
- Let bridge errors surface. Correct the target, editor mode, node type, or
  schema named by the error rather than retrying the same call or claiming a
  successful mutation.

## Export and import images

- Prefer explicit node IDs for deterministic exports. `get_screenshot` returns
  base64 data; `save_screenshots` writes a batch of files and returns metadata.
- For `save_screenshots`, choose paths inside the MCP server's current working
  directory and inspect every item's `success` result. Relative paths resolve
  from that directory; absolute paths outside it are rejected.
- `create_image` accepts a public HTTP(S) URL, a data URI, or a local file
  inside the MCP server's current working directory. Local paths outside that
  directory are rejected. Remote or local image data is limited to 32 MiB.
- Prefer SVG for vector assets and PNG/JPG for raster output unless the user or
  target project requires another supported format. Use `clip` only when the
  requested output should follow the node's logical bounds.

## Motion API

- Treat motion tools as beta and dependent on the active Figma version.
- Call `get_motion_styles` and `get_node_motion` before writing motion. Reuse
  returned `styleId`, `timelineId`, fields, and track shapes; do not invent
  opaque Motion API records.
- After applying or removing styles, tracks, or timeline duration, read the
  node's motion state again and capture a screenshot when a static frame can
  meaningfully verify the visual state.

## Capability boundary

The bridge supports live document inspection, local styles and variables,
screenshots, common text/paint/effect/stroke/auto-layout edits, basic page and
node creation, image placement, grouping/reparenting, viewport control, and
beta motion. Its current write surface does not create components or instances,
author variables or styles, apply per-segment text styling, perform vector
boolean operations, or switch to an arbitrary existing page.

Read [references/tool-catalog.md](references/tool-catalog.md) when selecting an
exact tool, planning a multi-tool workflow, or checking mutation semantics and
unsupported operations.
