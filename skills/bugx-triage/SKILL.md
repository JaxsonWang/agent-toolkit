---
name: bugx-triage
description: "Use for BugX issue triage in The3rdWorld or related ChisalSoft projects: fetching BugX bug lists and details, reading chatRecordInfoList for rejections, classifying bugs as frontend-complete/backend-needed/design-needed/unfixed, and safely updating statuses such as 待QA验收 or 打回 with remarks through BugX APIs."
---

# BugX Triage

## Core Rule

Treat BugX as the source of bug state, but treat the current code/runtime evidence as the source of fix truth. Never mark a bug complete only because a code diff looks related; first compare the bug detail, rejection chats, current diff/runtime, and validation results.

## Bug IDs in User-Facing Output

- Use the page's displayed `#<bugId>` in progress updates, headings, summaries, and remarks: read `bugInfo.bugId` from details or `bugIDInfo.bugId` from list rows.
- Do not use the URL's internal ID or `tableId` as the displayed bug number. Keep `tableId` for API calls such as `bugTableId`, `idArr`, and `--table-ids`; preserve the original URL when linking to a bug.
- Example: if the URL contains `33098` but the page shows `#209` (`bugId=209`), report `#209：购买订单详情页`, not `33098：购买订单详情页`.
- When only a URL is provided, read the detail/page to obtain `bugId` before reporting a bug number. If it cannot be read, state that the page bug number is unconfirmed; do not substitute the URL ID.

## Quick Workflow

1. Configure `BUGX_MEMBER_TOKEN` and `BUGX_MEMBER_LOGIN_TOKEN` through CLI arguments, process environment variables, `.env.local`, or `.env`. Prefer an ignored `.env.local`; see `README.md`.
2. Fetch the list with `scripts/bugx_api.py list` using the user-provided list payload or token values.
3. Fetch details with `scripts/bugx_api.py details --from-list <list.json>`.
4. For each bug, extract:
   - `bugInfo.bugId`, `bugInfo.tableId`, `bugInfo.state`, `bugInfo.theName`
   - `description`, `repeatStep`, `expectResult`, `actualResult`
   - latest `chatRecordInfoList` entries, especially second rejections
   - attachments when UI details matter
5. Review local changes with `git diff --stat`, `git diff --name-only`, and focused hunks.
6. Classify bugs into:
   - `complete`: current diff/runtime directly covers the requested behavior and validation passed
   - `backend-needed`: blocked by missing/incorrect API response or server contract
   - `design-needed`: explicit Figma/UI design uncertainty blocks implementation
   - `unfixed`: still missing frontend code or current diff covers only part of the rejection
7. Validate before state changes: at minimum run `git diff --check`; run project type/lint/build checks when feasible.
8. Update BugX only for `complete` items, using `scripts/bugx_api.py fixed --table-ids ...`.
9. Re-fetch the original list filter and sample details to verify state changes.

## Status Updates

Use `fixed` only when moving bugs to 待QA验收. The BugX frontend maps this to `/smBugFixed.smhtml` with:

```json
{ "interfaceVersion": 19000101, "projectId": "313", "idArr": [31011] }
```

For QA/project-manager rejection or developer打回, first read `references/bugx-api.md`. Prefer using UI/Chrome to discover the exact live call when the action requires a human-readable remark, because reject/revalidate semantics depend on current role and source state.

## Notes and Remarks

When a user asks to write a BugX remark/comment:

- Do not invent completion claims. Mention exact evidence: file paths, validation commands, backend missing field, or design blocker.
- Keep remarks concise and operational.
- If the user asks to 打回, include why it is blocked and what backend/design needs to provide.
- If the endpoint is not already documented in `references/bugx-api.md`, use Chrome DevTools/network or BugX bundled JS to confirm it before posting.

## Safety Boundaries

- User-provided BugX tokens are task-scoped. Store local credentials only in an ignored `.env.local`, an external `--env-file`, or process environment variables. Never put real tokens in tracked files.
- Save fetched JSON under `/tmp` or another scratch path, not inside the repository.
- State-changing calls are allowed only when the user asked for them or clearly authorized the workflow.
- After any state-changing call, re-query BugX and report exact bug IDs affected.

## Resources

- `scripts/bugx_api.py`: deterministic helper for list/detail/fixed calls and detail summaries
- `references/bugx-api.md`: BugX endpoint and status mapping reference
- `README.md`: dotenv configuration and command examples
