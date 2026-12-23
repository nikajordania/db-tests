"""Build hook: `uv sync` runs it to generate the API clients and database models listed in pyproject.toml.

The spec of a client is kept in openapi/<package>.json and downloaded when that file is missing.
The models of a database are read from the running database: one Pydantic model per table.
The generated code goes into .venv (and uv's cache), never into this project or git.
"""

import json
import os
import shutil
import tempfile
import urllib.request
from contextlib import closing
from itertools import groupby
from pathlib import Path

import psycopg2
from dotenv import load_dotenv
from hatchling.builders.hooks.plugin.interface import BuildHookInterface
from openapi_generator_cli import run

PYTHON_TYPES = {
    "SMALLINT": "int", "INTEGER": "int", "BIGINT": "int",
    "CHARACTER": "str", "CHARACTER VARYING": "str", "CHARACTER LARGE OBJECT": "str", "TEXT": "str", "ENUM": "str",
    "BOOLEAN": "bool",
    "REAL": "float", "DOUBLE PRECISION": "float", "NUMERIC": "decimal.Decimal",
    "DATE": "datetime.date", "TIMESTAMP": "datetime.datetime", "TIMESTAMP WITH TIME ZONE": "datetime.datetime",
    "UUID": "uuid.UUID",
}


def generate_models(prefix):
    """Source code with one Pydantic model per table of the public schema: person -> PersonRow."""
    if f"{prefix}_URL" not in os.environ:
        raise ValueError(f"{prefix}_URL is not set: copy .env.example to .env")
    connection = psycopg2.connect(os.environ[f"{prefix}_URL"], user=os.environ[f"{prefix}_USER"],
                                  password=os.environ[f"{prefix}_PASSWORD"])
    with closing(connection), connection.cursor() as cursor:
        cursor.execute("""
            select lower(table_name), lower(column_name), upper(data_type), is_nullable
            from information_schema.columns
            where lower(table_schema) = 'public' and lower(table_name) not like 'databasechangelog%'  -- Liquibase
            order by table_name, ordinal_position""")
        columns = cursor.fetchall()
    if not columns:
        raise ValueError("The database has no tables in the public schema")

    source = "import datetime\nimport decimal\nimport uuid\n\nfrom pydantic import BaseModel\n"
    for table, table_columns in groupby(columns, key=lambda column: column[0]):
        source += f"\n\nclass {table.title().replace('_', '')}Row(BaseModel):\n"
        for _, column, data_type, nullable in table_columns:
            if data_type not in PYTHON_TYPES:
                raise ValueError(f"{table}.{column} has type {data_type}: add it to PYTHON_TYPES in hatch_build.py")
            source += f"    {column}: {PYTHON_TYPES[data_type]}{' | None' if nullable == 'YES' else ''}\n"
    return source


class GenerateClients(BuildHookInterface):
    def initialize(self, version, build_data):
        self.output = Path(tempfile.mkdtemp(prefix="api-clients-"))
        for package, url in self.config["clients"].items():
            spec = Path(self.root, "openapi", f"{package}.json")
            if not spec.exists():
                with urllib.request.urlopen(url, timeout=30) as response:
                    content = json.load(response)
                spec.parent.mkdir(exist_ok=True)
                spec.write_text(json.dumps(content, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

            result = run(["generate", "-g", "python", "-i", str(spec), "-o", str(self.output / package),
                          "--package-name", package, "--additional-properties", "generateSourceCodeOnly=true"])
            if result.returncode != 0:
                raise RuntimeError(f"OpenAPI Generator failed on {spec} with exit code {result.returncode}")
            # uv installs this project as editable; the clients are copied into .venv in both modes
            for key in ("force_include", "force_include_editable"):
                build_data[key][str(self.output / package / package)] = package

        load_dotenv(Path(self.root, ".env"))
        for module, prefix in self.config["databases"].items():
            path = self.output / f"{module}.py"
            path.write_text(generate_models(prefix), encoding="utf-8")
            for key in ("force_include", "force_include_editable"):
                build_data[key][str(path)] = path.name

    def finalize(self, version, build_data, artifact_path):
        shutil.rmtree(self.output, ignore_errors=True)
