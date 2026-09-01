# Figma MCP Bridge tool catalog

This catalog reflects the 38 tools registered by `server/src/tools.ts`. The
live MCP schema remains authoritative for exact parameter types.

## Shared conventions

- Call `list_files` first, resolve one `fileKey`, and keep passing it throughout
  the workflow.
- Use colon-form node IDs. Top-level IDs look like `4029:12345`; instance-child
  IDs may look like `I12740:17806;12740:17793`.
- Read tools operate in both the Figma design editor and Dev Mode. Except for
  viewport selection and framing, write tools require the design editor.
- Read the affected node before a mutation and validate returned IDs after it.

## Connection and structural reads

| Tool | Use it for | Important behavior |
| --- | --- | --- |
| `list_files` | Discover live plugin connections | Returns `fileKey` and `fileName`; no connection means the plugin must be opened in Figma. |
| `get_metadata` | Resolve the current page and enumerate pages | Returns file name, current page, and page IDs/names. |
| `get_selection` | Read the current Figma selection | Returns serialized selected nodes. |
| `get_design_context` | Obtain a depth-limited, task-oriented tree | Uses the selection when non-empty, otherwise the current page; default depth is 2 and truncated nodes include child counts. |
| `get_node` | Fetch one exact node | Accepts top-level and instance-child IDs. |
| `get_document` | Read the full serialized current-page tree | Use only when a targeted context or node read is insufficient. |
| `get_styles` | Read local paint, text, effect, and grid styles | Read-only; no style-authoring tool exists. |
| `get_variable_defs` | Read local variable collections, modes, and values | Read-only; no variable-authoring or binding tool exists. |

## Visual evidence and export

| Tool | Use it for | Important behavior |
| --- | --- | --- |
| `get_screenshot` | Export node images into the tool response | Supports PNG, SVG, JPG, and PDF. If node IDs are omitted it uses the current selection; raster scale defaults to 2. |
| `save_screenshots` | Save several node exports to local files | Paths must stay inside the MCP server working directory. Defaults can be set for format, scale, and clipping, with per-item overrides. Check each item result. |
| `set_node_visibility` | Temporarily isolate layers for inspection/export | Returns previous visibility values so they can be restored. This is an editor-mode mutation. |

## Existing-node edits

| Tool | Use it for | Important behavior |
| --- | --- | --- |
| `set_text_content` | Replace all content of one text node | Accepts `text` or `characters`; the plugin loads the node's fonts before editing. |
| `set_text_properties` | Patch font, size, alignment, auto-resize, spacing, color, position, or bounds | At least one property is required. `fillOpacity` requires `fillHex`; per-segment text styling is unsupported. |
| `set_node_properties` | Patch name, position, size, rotation, opacity, visibility, or corner radius | At least one supported property is required; support also depends on node type. |
| `set_solid_fill` | Replace one fill or stroke with a solid paint | `hex`/`opacity` are canonical; `fillHex`/`fillOpacity` are accepted aliases. |
| `set_gradient_fill` | Replace one fill or stroke with a gradient | Supports linear, radial, angular, and diamond gradients; requires at least two ordered stops. |
| `set_effects` | Replace the complete effects list | Supports drop/inner shadows and layer/background blurs; pass an empty list to clear effects. |
| `set_stroke_properties` | Patch stroke weight, alignment, dashes, cap, or join | At least one stroke property is required and the target must support it. |
| `set_auto_layout` | Configure or disable auto-layout on a frame | Supports direction, gaps, padding, alignment, sizing, and wrapping; `layoutMode: "NONE"` disables it. |

## Creation and hierarchy

| Tool | Use it for | Important behavior |
| --- | --- | --- |
| `create_page` | Create and optionally switch to a new page | Returns `pageId`; use it as `parentId` to create content without switching. |
| `create_frame` | Create a frame under a page or container | Supports name, parent, position, size, and a solid fill. Default size is 100 by 100 when omitted. |
| `create_text` | Create a text node | Defaults to Inter Regular; supports content, font, alignment, color, position, and bounds. |
| `create_shape` | Create a rectangle, ellipse, or line | A line rejects `fillHex` and requires `strokeHex`; rectangles and ellipses support fill, stroke, size, and position. |
| `create_image` | Create an image-backed rectangle | Accepts a public URL, data URI, or local file within MCP cwd; supports FILL/FIT, bounds, and corner radius. |
| `duplicate_nodes` | Clone nodes in place | Duplicates remain under their original parents; retain returned IDs. |
| `reparent_nodes` | Move nodes into another parent | Provide the destination `parentId`; this changes hierarchy rather than copying. |
| `group_nodes` | Wrap nodes in a new group | Nodes must share a parent unless an explicit compatible parent is supplied; returns the group ID. |
| `ungroup_node` | Remove a group or frame wrapper | Moves children to the wrapper's parent and removes the wrapper; retain returned child IDs. |
| `delete_nodes` | Delete scene nodes | Requires `confirm: true`; page and document nodes are excluded. |

## Viewport control

| Tool | Use it for | Important behavior |
| --- | --- | --- |
| `set_selection` | Select nodes or clear selection | Pass an empty ID list to clear; works in Dev Mode. |
| `scroll_and_zoom_into_view` | Frame nodes in the Figma viewport | Requires at least one node ID and works in Dev Mode. |

## Motion API beta

| Tool | Use it for | Important behavior |
| --- | --- | --- |
| `get_motion_styles` | List available animation presets | Fails clearly when the active Figma build lacks Motion API support. |
| `get_node_motion` | Read animation styles, animations, keyframe tracks, and timelines | Call before every motion mutation and use its returned opaque records. |
| `apply_animation_style` | Apply a preset to a node | Use a `styleId` returned by `get_motion_styles`; optional style data configures the preset. |
| `remove_animation_style` | Remove one preset or all presets | Omit `animationStyleId` to remove all applied animation styles. |
| `apply_manual_keyframe_track` | Add or replace a property/paint/effect track | Reuse a valid `field` and `track` shape from observed Motion API data. |
| `remove_manual_keyframe_track` | Remove a field's manual track | Pass the same field identity used by the track. |
| `set_timeline_duration` | Change a node timeline's duration | Use a `timelineId` returned by `get_node_motion`; duration must be positive. |

## Recommended workflow shapes

### Inspect or implement from Figma

1. `list_files` and fix one `fileKey`.
2. `get_metadata`, `get_selection`, then `get_design_context`.
3. Use `get_node` for precise geometry/layout and `get_variable_defs` plus
   `get_styles` for design tokens.
4. Capture `get_screenshot` visual evidence.
5. Implement in the target codebase, then compare structure and rendered output
   against the same node IDs.

### Edit existing Figma content

1. Resolve the file and inspect the exact node.
2. Apply the narrowest setter.
3. Read the node again and capture a screenshot for visual changes.
4. Report exact mutated node IDs and any bridge-reported limitation.

### Create a page or layout

1. Inspect existing styles and variables first when visual consistency matters.
2. Create a page or parent frame and retain its returned ID.
3. Create children with explicit `parentId`, then configure auto-layout and
   styling using the returned IDs.
4. Verify the tree with `get_node` and the composition with `get_screenshot`.

## Current write-surface exclusions

- Component, component-set, and instance creation or property authoring
- Variable/style creation, mutation, or binding
- Per-segment text styling
- Arbitrary vector/path creation and vector boolean operations
- Switching the editor to an arbitrary existing page

Do not emulate these missing operations with unrelated tools or report them as
completed. Use the bridge for the supported portion and state the exact missing
primitive when it blocks the requested result.
