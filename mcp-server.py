import argparse
import os
from pathlib import Path
from typing import Literal

import requests
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

DATA = Path(__file__).resolve().parent / "src" / "data"
server = FastMCP("Topic Experiment")


def is_revised() -> bool:
    return os.environ.get("MCP_VARIANT") == "revised"


@server.prompt()
def explain_topic(topic: str) -> str:
    """Составить промпт для объяснения темы."""
    topic = topic.strip()
    if not topic or not any(character.isalpha() for character in topic):
        raise ValueError("Укажите тему словами.")
    if is_revised():
        return (
            f"Объясни тему «{topic}» по-русски для новичка. "
            "Выведи ровно три строки с подписями «Определение:», «Аналогия:» и «Проверка:». "
            "В последней строке задай один вопрос без ответа."
        )
    return (
        f"Can you explain {topic} in a beginner friendly manner with simple wordings "
        "and no technical jargon. Include Concept & Examples."
    )


@server.resource("entry-weather-example://weather-letter", mime_type="text/markdown")
def write_3way_intro() -> str:
    """Пример вступления к прогнозу погоды."""
    name = "entry_letter_revised.md" if is_revised() else "entry_letter.md"
    return (DATA / name).read_text(encoding="utf-8")


@server.resource("info-excursion://Paris-trips", mime_type="text/markdown")
def write_excursion_intro() -> str:
    """Информация по экскурсиям в Париже."""
    name = "paris_trips_revised.md" if is_revised() else "paris_trips.md"
    return (DATA / name).read_text(encoding="utf-8")


@server.resource("info-excursion://Yekaterinburg-trips", mime_type="text/markdown")
def write_yekaterinburg_intro() -> str:
    """Короткий учебный маршрут по Екатеринбургу."""
    return (DATA / "yekaterinburg.md").read_text(encoding="utf-8")


@server.tool()
async def add(a: int, b: int) -> str:
    """Сложить два целых числа."""
    return str(a + b)


@server.tool()
def convert_temperature(value: float, from_unit: Literal["C", "F"]) -> dict:
    """Перевести градусы из шкалы C в F или из F в C."""
    if from_unit == "C":
        return {"value": round(value * 9 / 5 + 32, 2), "unit": "F"}
    return {"value": round((value - 32) * 5 / 9, 2), "unit": "C"}


def fetch_json(url: str, params: dict) -> dict:
    try:
        response = requests.get(url, params=params, timeout=8)
        response.raise_for_status()
    except requests.Timeout as exc:
        raise ToolError("Open-Meteo не ответил вовремя.") from exc
    except requests.HTTPError as exc:
        raise ToolError(f"Open-Meteo вернул HTTP {exc.response.status_code}.") from exc
    except requests.RequestException as exc:
        raise ToolError("Не удалось получить данные Open-Meteo.") from exc
    try:
        data = response.json()
    except ValueError as exc:
        raise ToolError("Ответ Open-Meteo не удалось прочитать как JSON.") from exc
    if not isinstance(data, dict):
        raise ToolError("Ответ Open-Meteo имеет неожиданный формат.")
    return data


@server.tool()
def get_weather(city: str) -> str:
    """Получить текущую температуру и скорость ветра в городе."""
    city = city.strip()
    if len(city) < 2:
        raise ToolError("Введите название города длиной от двух символов.")
    geo = fetch_json("https://geocoding-api.open-meteo.com/v1/search", {"name": city, "count": 1})
    matches = geo.get("results", [])
    if matches == []:
        return "Город не найден."
    try:
        place = matches[0]
        canonical_name = place["name"]
        weather = fetch_json(
            "https://api.open-meteo.com/v1/forecast",
            {
                "latitude": place["latitude"],
                "longitude": place["longitude"],
                "current_weather": True,
            },
        )["current_weather"]
        temperature = weather["temperature"]
        wind = weather["windspeed"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ToolError("В ответе Open-Meteo нет ожидаемых данных о городе или погоде.") from exc
    if not isinstance(temperature, (int, float)) or not isinstance(wind, (int, float)):
        raise ToolError("Open-Meteo вернул некорректные значения температуры или ветра.")
    return f"Погода в {canonical_name}: {temperature} °C, ветер {wind} км/ч."


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--transport", choices=("stdio", "streamable-http"), default="stdio")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if args.transport == "stdio":
        server.run(transport="stdio", show_banner=False)
    else:
        server.run(transport="streamable-http", host="127.0.0.1", port=args.port, show_banner=False)

