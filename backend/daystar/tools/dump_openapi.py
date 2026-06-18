#!/usr/bin/env python3
"""Dump the FastAPI OpenAPI schema to stdout, no running server required.

The frontend codegens ``frontend/src/api/types.gen.ts`` from this schema. The
``gen:types`` npm script normally hits a live ``/openapi.json`` over HTTP; for CI
(and offline local regen) we instead build the schema in-process via
``app.openapi()`` and feed the JSON to ``openapi-typescript`` from a file. This
touches no DB and starts no server (the connection pool stays lazy).

Usage:
    python -m daystar.tools.dump_openapi > openapi.json
"""

import json
import sys

from daystar.api.main import app


def main():
    # No sort_keys: match the insertion order FastAPI serves at /openapi.json so
    # file-based codegen is byte-identical to the HTTP-based gen:types.
    json.dump(app.openapi(), sys.stdout)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
