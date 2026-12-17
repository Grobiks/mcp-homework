import argparse
import asyncio
import json
import os
import runpy
import socket
import statistics
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from unittest.mock import patch

import requests
from fastmcp import Client
from fastmcp.client.transports import StdioTransport

from src.process import PARIS_URI, ROOT, SERVER, WEATHER_URI, YEKATERINBURG_URI


def stdio(variant="original"):
    return Client(StdioTransport(
        command=sys.executable,
        args=[str(SERVER)],
        env={"MCP_VARIANT": variant},
        keep_alive=False,
    ))


@contextmanager
def http_server():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    command = [sys.executable, str(SERVER), "--transport", "streamable-http", "--port", str(port)]
    env = {**os.environ, "MCP_VARIANT": "original"}
    with subprocess.Popen(command, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as process:
        try:
            deadline = time.monotonic() + 35
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError(f"HTTP-сервер завершился с кодом {process.returncode}.")
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                        break
                except OSError:
                    time.sleep(0.1)
            else:
                raise TimeoutError("HTTP-сервер не открыл порт.")
            yield f"http://127.0.0.1:{port}/mcp"
        finally:
            process.terminate()
            process.wait(timeout=10)


async def outcome(operation):
    try:
        return {"value": await operation}
    except Exception as exc:
        return {"error": str(exc), "type": type(exc).__name__}


async def call(client, name, args):
    result = await client.call_tool(name, args)
    return result.data


async def prompt(client, topic):
    result = await client.get_prompt("explain_topic", {"topic": topic})
    return "\n".join(message.content.text for message in result.messages)


async def resources(client):
    result = {}
    for uri in (WEATHER_URI, PARIS_URI, YEKATERINBURG_URI):
        contents = await client.read_resource(uri)
        result[uri] = "\n".join(item.text for item in contents)
    return result


async def inspect(client, samples):
    tools = sorted(tool.name for tool in await client.list_tools())
    prompts = sorted(item.name for item in await client.list_prompts())
    resource_uris = sorted(str(item.uri) for item in await client.list_resources())
    args = {"a": 7, "b": 5}
    for _ in range(5):
        assert await call(client, "add", args) == "12"
    elapsed = []
    for _ in range(samples):
        start = time.perf_counter()
        assert await call(client, "add", args) == "12"
        elapsed.append((time.perf_counter() - start) * 1000)
    return {
        "tools": tools, "prompts": prompts, "resources": resource_uris,
        "samples": samples,
        "median_ms": round(statistics.median(elapsed), 3),
        "p95_ms": round(statistics.quantiles(elapsed, n=20, method="inclusive")[-1], 3),
    }


async def simulated_weather_errors():
    namespace = runpy.run_path(str(SERVER), run_name="mcp_test_server")
    response = requests.Response()
    response.status_code = 503
    cases = {
        "timeout": {"side_effect": requests.Timeout()},
        "http_503": {"return_value": response},
        "invalid_payload": {"return_value": FakeJSONResponse()},
    }
    results = {}
    async with Client(namespace["server"]) as client:
        for label, kwargs in cases.items():
            with patch("requests.get", **kwargs):
                results[label] = await outcome(call(client, "get_weather", {"city": "Paris"}))
    assert "вовремя" in results["timeout"]["error"]
    assert "503" in results["http_503"]["error"]
    assert "неожиданный формат" in results["invalid_payload"]["error"]
    return results


class FakeJSONResponse:
    def raise_for_status(self):
        pass

    def json(self):
        return ["unexpected"]


async def run(samples, weather_enabled):
    original = stdio()
    async with original:
        stdio_results = await inspect(original, samples)
        prompt_cases = []
        for topic in ("Дроби", "Теорема CAP и согласованность", "", "12345"):
            prompt_cases.append({"topic": topic, **await outcome(prompt(original, topic))})
        assert all("value" in item for item in prompt_cases[:2])
        assert all("error" in item for item in prompt_cases[2:])
        original_resources = await resources(original)
        add_cases = []
        for a, b in ((2, 2), (-10, 4), (-3, -7), ("7", "8"), ("abc", "xyz")):
            result = await outcome(call(original, "add", {"a": a, "b": b}))
            add_cases.append({"a": a, "b": b, **result})
        assert [row["value"] for row in add_cases[:3]] == ["4", "-6", "-10"]
        assert "error" in add_cases[-1]
        temperatures = [
            await call(original, "convert_temperature", {"value": 20, "from_unit": "C"}),
            await call(original, "convert_temperature", {"value": 32, "from_unit": "F"}),
        ]
        assert temperatures == [{"value": 68.0, "unit": "F"}, {"value": 0.0, "unit": "C"}]
        weather = []
        if weather_enabled:
            for city in ("Paris", "PARIS", "paris", "London", "Yekaterinburg", "Zzqxxvvq"):
                result = await outcome(call(original, "get_weather", {"city": city}))
                weather.append({"city": city, **result})

    async with stdio("revised") as revised:
        revised_prompt = await prompt(revised, "Теорема CAP и согласованность")
        revised_resources = await resources(revised)
    assert revised_prompt != prompt_cases[1]["value"]
    assert all(original_resources[uri] != revised_resources[uri] for uri in (WEATHER_URI, PARIS_URI))
    assert original_resources[YEKATERINBURG_URI] == revised_resources[YEKATERINBURG_URI]

    with http_server() as url:
        async with Client(url) as client:
            http_results = await inspect(client, samples)
    for key in ("tools", "prompts", "resources"):
        assert stdio_results[key] == http_results[key]

    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "transport": {"stdio": stdio_results, "streamable-http": http_results},
        "prompts": prompt_cases,
        "revised_prompt": revised_prompt,
        "resources": {"original": original_resources, "revised": revised_resources},
        "add": add_cases,
        "temperature": temperatures,
        "weather": weather,
        "weather_errors_simulated": await simulated_weather_errors(),
    }
    directory = ROOT / "reports"
    directory.mkdir(exist_ok=True)
    path = directory / "mcp.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Результаты: {path}")
    for mode, value in report["transport"].items():
        print(f"{mode}: медиана {value['median_ms']} мс, p95 {value['p95_ms']} мс.")
    for case in weather:
        print(case["city"], case.get("value", case.get("error")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--weather", action="store_true", help="Выполнить запросы к Open-Meteo.")
    parser.add_argument("--samples", type=int, default=30)
    args = parser.parse_args()
    if args.samples < 2:
        parser.error("--samples должно быть не меньше двух.")
    asyncio.run(run(args.samples, args.weather))
