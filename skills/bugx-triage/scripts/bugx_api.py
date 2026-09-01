#!/usr/bin/env python3
"""BugX API helper for list/detail/fixed triage calls.

Tokens are intentionally passed by CLI/env/payload file and are never persisted by this script.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import ssl
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

API_BASE = "https://bugxapi.chisalsoft.co"
DEFAULT_INTERFACE_VERSION = 19000101
SKILL_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ENV_FILES = (
    Path.cwd() / ".env.local",
    SKILL_ROOT / ".env.local",
    Path.cwd() / ".env",
    SKILL_ROOT / ".env",
)

DEFAULT_HEADERS = {
    "accept": "application/json, text/plain, */*",
    "accept-language": "zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7",
    "content-type": "application/json;charset=UTF-8",
    "dnt": "1",
    "origin": "https://www.bugx.co",
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "cross-site",
    "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36",
}


def load_json(path: str | None) -> dict[str, Any]:
    if not path:
        return {}
    return json.loads(Path(path).read_text(encoding="utf-8"))


def parse_env_value(raw_value: str) -> str:
    """解析 dotenv 值，同时保留未加引号 token 中的特殊字符"""
    value = raw_value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        try:
            parsed = ast.literal_eval(value)
        except (SyntaxError, ValueError):
            return value[1:-1]
        return str(parsed)
    return value


def load_env_file(path: Path) -> None:
    """加载单个 dotenv 文件，且不覆盖已存在的进程环境变量"""
    if not path.is_file():
        return
    for line_number, raw_line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line.removeprefix("export ").lstrip()
        if "=" not in line:
            raise SystemExit(f"Invalid dotenv entry at {path}:{line_number}")
        key, raw_value = line.split("=", 1)
        key = key.strip()
        if not key or not key.replace("_", "a").isalnum() or key[0].isdigit():
            raise SystemExit(f"Invalid dotenv key at {path}:{line_number}")
        os.environ.setdefault(key, parse_env_value(raw_value))


def load_env_files(explicit_path: str | None) -> None:
    """按显式文件、.env.local、.env 的优先级加载环境配置"""
    if explicit_path:
        path = Path(explicit_path).expanduser()
        if not path.is_file():
            raise SystemExit(f"Environment file not found: {path}")
        load_env_file(path)
        return
    for path in DEFAULT_ENV_FILES:
        load_env_file(path)


def common_payload(args: argparse.Namespace) -> dict[str, Any]:
    load_env_files(args.env_file)
    payload = load_json(args.common_json)
    payload.setdefault("interfaceVersion", DEFAULT_INTERFACE_VERSION)

    member_token = args.member_token or os.getenv("BUGX_MEMBER_TOKEN")
    login_token = args.member_login_token or os.getenv("BUGX_MEMBER_LOGIN_TOKEN")
    if member_token:
        payload["memberToken"] = member_token
    if login_token:
        payload["memberLoginToken"] = login_token
    if args.select_language is not None:
        payload["selectLanguage"] = args.select_language
    else:
        payload.setdefault("selectLanguage", "0")
    return payload


def post(endpoint: str, payload: dict[str, Any], insecure: bool = True) -> dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    req = urllib.request.Request(f"{API_BASE}{endpoint}", data=body, headers=DEFAULT_HEADERS, method="POST")
    context = ssl._create_unverified_context() if insecure else None
    with urllib.request.urlopen(req, timeout=30, context=context) as response:
        return json.loads(response.read().decode("utf-8"))


def write_output(data: Any, output: str | None) -> None:
    text = json.dumps(data, ensure_ascii=False, indent=2)
    if output:
        Path(output).write_text(text, encoding="utf-8")
    else:
        print(text)


def get_bug_list(args: argparse.Namespace) -> None:
    payload = common_payload(args)
    payload.update(load_json(args.payload_json))
    if args.project_id:
        payload["projectId"] = args.project_id
    if args.state is not None:
        payload["state"] = args.state
    payload.setdefault("pageNumber", 1)
    payload.setdefault("countPerPage", 99999)
    payload.setdefault("totalPage", 1)
    payload.setdefault("timeType", 1)
    payload.setdefault("idArr", [])
    data = post("/smBugList.smhtml", payload, insecure=args.insecure)
    write_output(data, args.output)


def iter_table_ids_from_list(path: str) -> list[int]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    table_ids: list[int] = []
    for item in data.get("bugList", []):
        table_id = item.get("tableId")
        if table_id is not None:
            table_ids.append(int(table_id))
    return table_ids


def get_details(args: argparse.Namespace) -> None:
    payload = common_payload(args)
    table_ids = [int(item) for item in args.table_ids]
    if args.from_list:
        table_ids.extend(iter_table_ids_from_list(args.from_list))
    seen: set[int] = set()
    details: list[dict[str, Any]] = []
    for table_id in table_ids:
        if table_id in seen:
            continue
        seen.add(table_id)
        detail_payload = {**payload, "bugTableId": str(table_id)}
        details.append(post("/smBugDetail.smhtml", detail_payload, insecure=args.insecure))
        if args.sleep > 0:
            time.sleep(args.sleep)
    write_output(details, args.output)


def summarize(args: argparse.Namespace) -> None:
    details = json.loads(Path(args.details_json).read_text(encoding="utf-8"))
    for detail in details:
        bug = detail.get("bugInfo", {})
        print(f"#{bug.get('bugId')} tableId={bug.get('tableId')} state={bug.get('state')} title={bug.get('theName')}")
        for key in ("description", "repeatStep", "expectResult", "actualResult"):
            value = (bug.get(key) or "").strip()
            if value:
                print(f"  {key}: {value[:500]}")
        chats = detail.get("chatRecordInfoList") or []
        for chat in chats[-args.chat_count :]:
            text = chat.get("content") or chat.get("chatContent") or chat.get("message") or chat.get("theContent") or chat.get("text")
            if text:
                print(f"  chat: {' '.join(str(text).split())[:500]}")
        print()


def set_fixed(args: argparse.Namespace) -> None:
    payload = common_payload(args)
    if not args.project_id:
        raise SystemExit("--project-id is required for fixed")
    table_ids = [int(item) for item in args.table_ids]
    payload.update({"projectId": args.project_id, "idArr": table_ids})
    data = post("/smBugFixed.smhtml", payload, insecure=args.insecure)
    write_output(data, args.output)


def add_common_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--env-file", help="Explicit dotenv file; defaults to .env.local then .env")
    parser.add_argument("--common-json", help="JSON file with common token fields")
    parser.add_argument("--member-token", help="BugX memberToken; can also use BUGX_MEMBER_TOKEN")
    parser.add_argument("--member-login-token", help="BugX memberLoginToken; can also use BUGX_MEMBER_LOGIN_TOKEN")
    parser.add_argument("--select-language", default=None)
    parser.add_argument("--secure", dest="insecure", action="store_false", help="Verify TLS certificates")
    parser.set_defaults(insecure=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="BugX triage API helper")
    sub = parser.add_subparsers(dest="command", required=True)

    list_parser = sub.add_parser("list", help="Fetch BugX list")
    add_common_flags(list_parser)
    list_parser.add_argument("--payload-json", help="Full or partial list payload JSON")
    list_parser.add_argument("--project-id")
    list_parser.add_argument("--state", type=int)
    list_parser.add_argument("--output")
    list_parser.set_defaults(func=get_bug_list)

    details_parser = sub.add_parser("details", help="Fetch BugX details")
    add_common_flags(details_parser)
    details_parser.add_argument("--from-list", help="Path to list JSON")
    details_parser.add_argument("--table-ids", nargs="*", default=[])
    details_parser.add_argument("--sleep", type=float, default=0.05)
    details_parser.add_argument("--output")
    details_parser.set_defaults(func=get_details)

    summary_parser = sub.add_parser("summary", help="Summarize detail JSON")
    summary_parser.add_argument("details_json")
    summary_parser.add_argument("--chat-count", type=int, default=4)
    summary_parser.set_defaults(func=summarize)

    fixed_parser = sub.add_parser("fixed", help="Move bugs to 待QA验收 via smBugFixed")
    add_common_flags(fixed_parser)
    fixed_parser.add_argument("--project-id", required=True)
    fixed_parser.add_argument("--table-ids", nargs="+", required=True)
    fixed_parser.add_argument("--output")
    fixed_parser.set_defaults(func=set_fixed)

    args = parser.parse_args()
    args.func(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
