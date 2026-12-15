"""Exercise a released Groundworkers server against a read-only datathon CDM."""

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
from shutil import copyfile

import anyio
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import CallToolResult, TextContent
from oa_configurator import StackConfig, save_stack_config


@pytest.fixture
def datathon_database():
    configured = os.environ.get("SEMANTIC_PROJECTION_TEST_DUCKDB")
    if not configured:
        pytest.skip("Set SEMANTIC_PROJECTION_TEST_DUCKDB to the datathon CDM file.")
    path = Path(configured).expanduser().resolve()
    assert path.is_file(), path
    before = path.stat()
    yield path
    after = path.stat()
    assert (after.st_size, after.st_mtime_ns) == (before.st_size, before.st_mtime_ns)


@pytest.fixture
def stack_file(tmp_path, datathon_database):
    source = Path(__file__).parent / "fixtures" / "projection_shapes.yaml"
    copyfile(source, tmp_path / "site.yaml")
    (tmp_path / "status.json").write_text(
        '{"secondary": 32908, "principal": 32902}', encoding="utf-8"
    )
    return _write_stack(
        tmp_path / "stack.toml",
        datathon_database,
        site_catalogues=["site.yaml"],
        external_maps={"diagnosis-status": "status.json"},
    )


def _write_stack(path: Path, database: Path, **projection_config: object) -> Path:
    stack = StackConfig.model_validate(
        {
            "connections": {
                "datathon": {"dialect": "duckdb", "database_name": str(database)}
            },
            "databases": {"cdm_db": {"kind": "cdm", "connection": "datathon"}},
            "tools": {
                "groundworkers": {
                    "cdm_db": "cdm_db",
                    "trusted_plugins": ["omop_semantic_projection"],
                },
                "omop_semantic_projection": projection_config,
            },
        }
    )
    save_stack_config(stack, path)
    return path


def _payload(result: CallToolResult) -> dict:
    assert not result.isError, result
    if result.structuredContent is not None:
        return result.structuredContent
    (item,) = result.content
    assert isinstance(item, TextContent)
    return json.loads(item.text)


def test_live_semantic_projection_over_mcp(stack_file, tmp_path) -> None:
    asyncio.run(_run_mcp(stack_file, tmp_path / "mcp-server.log"))


async def _run_mcp(stack_file: Path, log_path: Path) -> None:
    process = StdioServerParameters(
        command=sys.executable,
        args=[
            "-m",
            "groundworkers.server",
            "--config-path",
            str(stack_file),
            "--transport",
            "stdio",
        ],
    )
    with log_path.open("w+", encoding="utf-8") as log:
        with anyio.fail_after(45):
            async with stdio_client(process, errlog=log) as (reader, writer):
                async with ClientSession(reader, writer) as client:
                    await client.initialize()
                    await _check_catalogue(client)
                    await _check_packaged_shape(client)
                    await _check_site_shape(client, stack_file.with_name("site.yaml"))
        log.seek(0)
        assert "Vocabulary registry audit:" in log.read()


async def _check_catalogue(client: ClientSession) -> None:
    tools = {tool.name: tool for tool in (await client.list_tools()).tools}
    project = tools["semantic_project"]
    assert project.annotations is not None and project.annotations.readOnlyHint
    assert set(project.inputSchema["required"]) == {"binding", "record"}
    assert set(project.inputSchema["properties"]) == {"binding", "record"}
    binding_schema = project.inputSchema["$defs"]["ShapeBinding"]
    assert binding_schema["additionalProperties"] is False
    assert binding_schema["required"] == ["shape"]
    assert set(binding_schema["properties"]) == {"shape", "roles", "context", "codes"}
    assert tools["semantic_check_binding"].inputSchema["required"] == ["binding"]
    assert not tools["semantic_list_shapes"].inputSchema["properties"]

    catalogue = _payload(await client.call_tool("semantic_list_shapes", {}))
    by_name = {shape["name"]: shape for shape in catalogue["shapes"]}
    assert by_name["numeric_measurement"]["roles"] == ["concept", "value"]
    assert by_name["criteria_gate_condition"]["code_groups"] == ["yes", "no"]
    assert by_name["cancer_diagnosis_with_tumour_size"]["optional_context"] == [
        "diagnosis_date",
        "status",
    ]


async def _check_packaged_shape(client: ClientSession) -> None:
    binding = {
        "shape": "numeric_measurement",
        "roles": {"concept": "test", "value": "result"},
    }
    assert _payload(
        await client.call_tool("semantic_check_binding", {"binding": binding})
    ) == {"valid": True, "issues": []}
    response = await client.call_tool(
        "semantic_project",
        {
            "binding": binding,
            "record": {"test": 3024653, "result": "2.25"},
        },
    )
    result = _payload(response)
    assert result["status"] == "ok"
    assert result["rows"][0]["fields"] == {
        "measurement_concept_id": 3024653,
        "value_as_number": 2.25,
    }
    assert result["shape_source"] == "omop_semantics:schema/instances/shapes.yaml"
    (check,) = result["constraint_checks"]
    assert (check["origin"], check["status"], check["reference"]) == (
        "cdm",
        "passed",
        "Measurement",
    )

    invalid = _payload(
        await client.call_tool(
            "semantic_project",
            {
                "binding": binding,
                "record": {"test": 8582, "result": 2.25},
            },
        )
    )
    assert invalid["status"] == "invalid"
    assert invalid["rows"] == []
    assert invalid["constraint_checks"][0]["status"] == "failed"

    # Some Groundworkers releases return tool failures as MCP errors (isError),
    # others as ordinary replies. Accept either.
    failed = await client.call_tool(
        "semantic_project",
        {
            "binding": {
                "shape": "numeric_measurement",
                "roles": {"concept": "test"},
            },
            "record": {},
        },
    )
    if failed.isError:
        (item,) = failed.content
        assert isinstance(item, TextContent)
        error = json.loads(item.text)
    else:
        error = _payload(failed)
    assert error["error"] is True
    assert error["code"] == "INVALID_INPUT"
    assert "unbound_role: value" in error["message"]


async def _check_site_shape(client: ClientSession, site_path: Path) -> None:
    response = await client.call_tool(
        "semantic_project",
        {
            "binding": {
                "shape": "cancer_diagnosis_with_tumour_size",
                "roles": {"diagnosis": "dx", "size_test": "size_test", "size": "size"},
                "context": {
                    "visit_date": "date",
                    "visit": "visit",
                    "status": "status",
                    "size_unit": "unit",
                },
            },
            "record": {
                "dx": 4112853,
                "date": "2026-03-04",
                "visit": 1207,
                "status": "principal",
                "size_test": 3018102,
                "size": 2.4,
                "unit": 8582,
            },
        },
    )
    result = _payload(response)
    assert result["status"] == "ok"
    assert result["shape_source"] == str(site_path.resolve())
    assert result["rows"][0]["fields"]["condition_status_concept_id"] == 32902
    assert all(check["status"] == "passed" for check in result["constraint_checks"])
    (link,) = result["links"]
    assert link["fields"]["measurement_event_id"] == {"row": "diagnosis"}
    assert result["maps"] == {
        "diagnosis-status": "cc144e10948e8f6bc935aaf9666d94d58e749cb3d3a79a135c9b6be3ff9511ce"
    }


@pytest.mark.parametrize("failure", ["catalogue", "map"])
def test_live_build_failure_is_logged_for_operators(
    tmp_path, datathon_database, failure
) -> None:
    if failure == "catalogue":
        bad_asset = tmp_path / "bad_shapes.yaml"
        bad_asset.write_text(
            'shapes: [{name: bad_shape, version: "1", rows: []}]', encoding="utf-8"
        )
        settings = {"site_catalogues": [bad_asset.name]}
        detail = "shapes.bad_shape.rows"
    else:
        bad_asset = tmp_path / "bad_map.json"
        bad_asset.write_text('{"one": true}', encoding="utf-8")
        settings = {"external_maps": {"diagnosis-status": bad_asset.name}}
        detail = "Invalid external map 'diagnosis-status'"

    path = _write_stack(tmp_path / "stack.toml", datathon_database, **settings)
    server = subprocess.run(
        [
            sys.executable,
            "-m",
            "groundworkers.server",
            "--config-path",
            str(path),
            "--describe",
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=45,
    )
    description = json.loads(server.stdout)
    assert description["tools"]
    assert all(not name.startswith("semantic_") for name in description["tools"])
    assert description["plugin_issues"]["omop_semantic_projection"].startswith(
        "plugin build failed"
    )
    assert str(bad_asset) not in server.stdout
    assert str(bad_asset) in server.stderr
    assert detail in server.stderr
