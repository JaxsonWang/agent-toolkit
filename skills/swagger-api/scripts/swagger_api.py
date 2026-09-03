#!/usr/bin/env python3
"""Read and query a Swagger 2.0 or OpenAPI 3.x JSON document."""

from __future__ import annotations

import argparse
import ast
import base64
import json
import os
import sys
from collections import Counter, deque
from pathlib import Path
from typing import Any, Iterator
from urllib.error import HTTPError, URLError
from urllib.parse import unquote
from urllib.request import Request, urlopen


HTTP_METHODS = ("get", "post", "put", "patch", "delete", "options", "head")
REFERENCE_PREFIXES = ("#/definitions/", "#/components/schemas/")


def parse_env_value(raw_value: str) -> str:
    value = raw_value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        try:
            return str(ast.literal_eval(value))
        except (SyntaxError, ValueError):
            return value[1:-1]
    return value


def load_env_file(path: Path) -> None:
    if not path.is_file():
        return
    for line_number, raw_line in enumerate(
        path.read_text(encoding="utf-8-sig").splitlines(), start=1
    ):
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


def load_environment(explicit_path: str | None) -> None:
    if explicit_path:
        path = Path(explicit_path).expanduser()
        if not path.is_file():
            raise SystemExit(f"Environment file not found: {path}")
        load_env_file(path)
        return
    load_env_file(Path.cwd() / ".env.local")
    load_env_file(Path.cwd() / ".env")


def load_spec(url: str) -> dict[str, Any]:
    username = os.getenv("SWAGGER_USERNAME")
    password = os.getenv("SWAGGER_PASSWORD")
    authorization = os.getenv("SWAGGER_AUTHORIZATION")
    if bool(username) != bool(password):
        raise SystemExit("Set both SWAGGER_USERNAME and SWAGGER_PASSWORD")
    if authorization and username:
        raise SystemExit("Use SWAGGER_AUTHORIZATION or Basic credentials, not both")

    headers = {"Accept": "application/json"}
    if authorization:
        headers["Authorization"] = authorization
    elif username and password:
        credentials = base64.b64encode(f"{username}:{password}".encode()).decode()
        headers["Authorization"] = f"Basic {credentials}"

    try:
        with urlopen(Request(url, headers=headers), timeout=30) as response:
            payload = response.read()
    except HTTPError as error:
        if error.code == 401:
            raise SystemExit(
                "Document authentication failed; set SWAGGER_AUTHORIZATION or the Basic credential variables"
            ) from error
        raise SystemExit(f"Document request failed with HTTP {error.code}: {url}") from error
    except URLError as error:
        raise SystemExit(f"Document request failed: {error.reason}") from error

    try:
        spec = json.loads(payload)
    except json.JSONDecodeError as error:
        raise SystemExit(f"Document response is not valid JSON: {error}") from error
    if not isinstance(spec, dict) or not specification_version(spec):
        raise SystemExit("Expected a Swagger 2.0 or OpenAPI 3.x document")
    return spec


def specification_version(spec: dict[str, Any]) -> str | None:
    if spec.get("swagger") == "2.0":
        return "Swagger 2.0"
    version = spec.get("openapi")
    if isinstance(version, str) and version.startswith("3."):
        return f"OpenAPI {version}"
    return None


def schema_catalog(spec: dict[str, Any]) -> dict[str, Any]:
    if spec.get("swagger") == "2.0":
        return spec.get("definitions", {})
    return spec.get("components", {}).get("schemas", {})


def iter_operations(spec: dict[str, Any]) -> Iterator[tuple[str, str, dict[str, Any]]]:
    for path, path_item in spec.get("paths", {}).items():
        if not isinstance(path_item, dict):
            continue
        for method in HTTP_METHODS:
            operation = path_item.get(method)
            if isinstance(operation, dict):
                yield method.upper(), path, operation


def operation_line(method: str, path: str, operation: dict[str, Any]) -> str:
    tags = ", ".join(operation.get("tags", []))
    summary = operation.get("summary", "")
    return f"{method:7} {path} [{tags}] {summary}".rstrip()


def referenced_schemas(spec: dict[str, Any], value: Any) -> dict[str, Any]:
    schemas = schema_catalog(spec)
    pending: deque[str] = deque()
    found: dict[str, Any] = {}

    def enqueue_refs(node: Any) -> None:
        if isinstance(node, dict):
            reference = node.get("$ref")
            if isinstance(reference, str):
                for prefix in REFERENCE_PREFIXES:
                    if reference.startswith(prefix):
                        pending.append(unquote(reference.removeprefix(prefix)))
                        break
            for child in node.values():
                enqueue_refs(child)
        elif isinstance(node, list):
            for child in node:
                enqueue_refs(child)

    enqueue_refs(value)
    while pending:
        name = pending.popleft()
        if name in found or name not in schemas:
            continue
        found[name] = schemas[name]
        enqueue_refs(schemas[name])
    return found


def print_json(value: Any) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def command_info(spec: dict[str, Any], _args: argparse.Namespace) -> int:
    operations = list(iter_operations(spec))
    tag_counts = Counter(
        tag for _method, _path, operation in operations for tag in operation.get("tags", [])
    )
    print_json(
        {
            "format": specification_version(spec),
            "title": spec.get("info", {}).get("title"),
            "version": spec.get("info", {}).get("version"),
            "host": spec.get("host"),
            "basePath": spec.get("basePath"),
            "servers": spec.get("servers", []),
            "pathCount": len(spec.get("paths", {})),
            "operationCount": len(operations),
            "schemaCount": len(schema_catalog(spec)),
            "tags": dict(tag_counts.most_common()),
        }
    )
    return 0


def command_list(spec: dict[str, Any], args: argparse.Namespace) -> int:
    matches = [
        operation_line(method, path, operation)
        for method, path, operation in iter_operations(spec)
        if not args.tag or args.tag in operation.get("tags", [])
    ]
    if not matches:
        print("No matching operations.")
        return 1
    print("\n".join(matches))
    return 0


def command_search(spec: dict[str, Any], args: argparse.Namespace) -> int:
    query = args.query.casefold()
    matches = []
    for method, path, operation in iter_operations(spec):
        searchable = " ".join(
            [
                method,
                path,
                operation.get("summary", ""),
                operation.get("description", ""),
                operation.get("operationId", ""),
            ]
        ).casefold()
        if query in searchable:
            matches.append(operation_line(method, path, operation))
    if not matches:
        print("No matching operations.")
        return 1
    print("\n".join(matches))
    return 0


def command_show(spec: dict[str, Any], args: argparse.Namespace) -> int:
    method_filter = args.method.upper() if args.method else None
    matches = []
    for method, path, operation in iter_operations(spec):
        if path != args.path or (method_filter and method != method_filter):
            continue
        matches.append(
            {
                "method": method,
                "path": path,
                "operation": operation,
                "schemas": referenced_schemas(spec, operation),
            }
        )
    if not matches:
        raise SystemExit(f"Operation not found: {method_filter or '*'} {args.path}")
    print_json(
        {
            "document": {
                "title": spec.get("info", {}).get("title"),
                "format": specification_version(spec),
                "host": spec.get("host"),
                "basePath": spec.get("basePath"),
                "servers": spec.get("servers", []),
                "schemes": spec.get("schemes", []),
                "consumes": spec.get("consumes", []),
                "produces": spec.get("produces", []),
            },
            "operations": matches,
        }
    )
    return 0


def command_self_test(_spec: dict[str, Any] | None, _args: argparse.Namespace) -> int:
    swagger_fixture = {
        "swagger": "2.0",
        "info": {"title": "Fixture", "version": "1"},
        "paths": {
            "/login": {
                "post": {
                    "summary": "Login",
                    "tags": ["public"],
                    "parameters": [{"schema": {"$ref": "#/definitions/LoginRequest"}}],
                    "responses": {"200": {"schema": {"$ref": "#/definitions/LoginResponse"}}},
                }
            }
        },
        "definitions": {
            "LoginRequest": {
                "type": "object",
                "properties": {"client": {"$ref": "#/definitions/Client"}},
            },
            "LoginResponse": {"type": "object"},
            "Client": {"type": "object"},
        },
    }
    operations = list(iter_operations(swagger_fixture))
    assert [(method, path) for method, path, _operation in operations] == [("POST", "/login")]
    assert set(referenced_schemas(swagger_fixture, operations[0][2])) == {
        "LoginRequest",
        "LoginResponse",
        "Client",
    }
    openapi_fixture = {
        "openapi": "3.1.0",
        "info": {"title": "Fixture", "version": "1"},
        "paths": {
            "/pets": {
                "post": {
                    "requestBody": {
                        "content": {
                            "application/json": {"schema": {"$ref": "#/components/schemas/Pet"}}
                        }
                    },
                    "responses": {
                        "200": {
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "#/components/schemas/PetPage"}
                                }
                            }
                        }
                    },
                }
            }
        },
        "components": {
            "schemas": {
                "Pet": {"type": "object"},
                "PetPage": {
                    "type": "array",
                    "items": {"$ref": "#/components/schemas/Pet"},
                },
            }
        },
    }
    openapi_operation = list(iter_operations(openapi_fixture))[0][2]
    assert specification_version(openapi_fixture) == "OpenAPI 3.1.0"
    assert set(referenced_schemas(openapi_fixture, openapi_operation)) == {"Pet", "PetPage"}
    print("self-test passed")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--url",
        help="Swagger/OpenAPI JSON URL; defaults to SWAGGER_DOC_URL",
    )
    parser.add_argument("--env-file", help="Explicit dotenv file; defaults to .env.local then .env")
    subparsers = parser.add_subparsers(dest="command", required=True)

    info_parser = subparsers.add_parser("info", help="Show document and group counts")
    info_parser.set_defaults(func=command_info)

    list_parser = subparsers.add_parser("list", help="List operations")
    list_parser.add_argument("--tag", help="Only include this exact Swagger tag")
    list_parser.set_defaults(func=command_list)

    search_parser = subparsers.add_parser("search", help="Search operation metadata")
    search_parser.add_argument("query")
    search_parser.set_defaults(func=command_search)

    show_parser = subparsers.add_parser("show", help="Show an operation and referenced schemas")
    show_parser.add_argument("path")
    show_parser.add_argument("--method", choices=[method.upper() for method in HTTP_METHODS])
    show_parser.set_defaults(func=command_show)

    self_test_parser = subparsers.add_parser("self-test", help="Run the parser self-check")
    self_test_parser.set_defaults(func=command_self_test)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.command == "self-test":
        return args.func(None, args)
    load_environment(args.env_file)
    url = args.url or os.getenv("SWAGGER_DOC_URL")
    if not url:
        parser.error("--url or SWAGGER_DOC_URL is required")
    spec = load_spec(url)
    return args.func(spec, args)


if __name__ == "__main__":
    sys.exit(main())
