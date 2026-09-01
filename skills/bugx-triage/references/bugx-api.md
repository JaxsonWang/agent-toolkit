# BugX API Reference

## Observed Hosts

- Web app: `https://www.bugx.co/bugList.html?...`
- API: `https://bugxapi.chisalsoft.co`

Use `-k`/unverified TLS behavior when local certificate roots fail. Keep tokens out of repository files.

## Required Common Fields

Common payload fields observed in BugX calls:

```json
{
  "interfaceVersion": 19000101,
  "memberToken": "<from user/browser>",
  "selectLanguage": "0",
  "memberLoginToken": "<from user/browser>"
}
```

## List

Endpoint: `POST /smBugList.smhtml`

Useful filters:

```json
{
  "pageNumber": 1,
  "countPerPage": 99999,
  "totalPage": 1,
  "timeType": 1,
  "responsiblePersonId": 721,
  "projectId": "313",
  "state": 9,
  "idArr": []
}
```

Response list path: `bugList[]`.

Important list fields:

- `tableId`: BugX table id, required for detail/status APIs
- `bugIDInfo.bugId`: human bug id
- `bugTitleInfo.state`: state in list rows
- `bugTitleInfo.theName`: title in list rows

## Detail

Endpoint: `POST /smBugDetail.smhtml`

Payload:

```json
{ "interfaceVersion": 19000101, "bugTableId": "31011" }
```

Important detail fields:

- `bugInfo.bugId`
- `bugInfo.tableId`
- `bugInfo.state`
- `bugInfo.theName`
- `bugInfo.description`
- `bugInfo.repeatStep`
- `bugInfo.expectResult`
- `bugInfo.actualResult`
- `chatRecordInfoList[]`
- `bugOperationRecordList[]`
- `imageInfoList[]`, `imageInfoOtherList[]`

For second rejections, prioritize latest `chatRecordInfoList` over the original description.

## Status Mapping

Observed from BugX `bugList` bundle:

- state `2`: 待修复
- state `3`: 修复中
- state `4`: 待QA验收 / toQAVerified
- state `5`: 已修复 / fixed
- state `6`: 已关闭 / closed
- state `8`: 等待客户
- state `9`: 未完成 filter

Observed batch/single transition endpoints:

- `/smBugStart.smhtml`: set 修复中
- `/smBugFixed.smhtml`: set 待QA验收
- `/smBugPass.smhtml`: QA pass
- `/smBugReject.smhtml`: reject
- `/smBugRevalidate.smhtml`: revalidate / wait fix or wait approve depending role/state
- `/smBugClose.smhtml`: close

Common status payload:

```json
{
  "interfaceVersion": 19000101,
  "projectId": "313",
  "idArr": [31011]
}
```

## Discovering Remark or Reject Calls

When a remark/comment or 打回 requires text content, do not guess the payload. Use one of these:

1. Inspect the BugX bundled JS for endpoint names and payload construction
2. Use Chrome DevTools/network from the live BugX page
3. Perform the action only after confirming the exact endpoint and payload shape

Known endpoint names may not be enough because role and current state can change whether `/smBugReject.smhtml` or `/smBugRevalidate.smhtml` is correct.
