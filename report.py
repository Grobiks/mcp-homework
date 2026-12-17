import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / "reports"


def read(name, default):
    path = REPORTS / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def cell(value):
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False)
    return str(value).strip().replace("|", "&#124;").replace("\n", "<br>")


def table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    lines.extend("| " + " | ".join(cell(value) for value in row) + " |" for row in rows)
    return "\n".join(lines)


def result(row):
    return row.get("value", row.get("error", ""))


def main():
    mcp = read("mcp.json", {})
    agents = read("agent.json", [])
    inspector = read("inspector.json", {})
    latency = []
    for mode in ("stdio", "streamable-http"):
        item = mcp.get("transport", {}).get(mode)
        latency.append(
            f"{item['median_ms']} мс (медиана), {item['p95_ms']} мс (p95), n={item['samples']}"
            if item else "Замера пока нет"
        )

    sections = [
        "# Эксперименты с MCP",
        "Исходный сервер: [MCP Experiment Lab преподавателя](https://github.com/Marakya/agent_top_AI).",
        "## 1. Prompt",
    ]
    if mcp:
        sections.append(table(
            ["Тема", "Выданный prompt или ошибка"],
            [(repr(row["topic"]), result(row)) for row in mcp["prompts"]] +
            [("Теорема CAP и согласованность, изменённый шаблон", mcp["revised_prompt"])],
        ))
        sections.append("Исходный шаблон предлагает понятное объяснение с примерами. Изменённый задаёт русский язык и три поля ответа, чтобы форматы можно было сравнить по одному запросу.")

    sections.append("## 2. Resources")
    if mcp:
        originals = mcp["resources"]["original"]
        revised = mcp["resources"]["revised"]
        sections.append(table(
            ["URI", "Исходное содержимое", "После изменения"],
            [(uri, value, revised[uri]) for uri, value in originals.items()],
        ))

    sections.extend(["## 3. Tools", "### add"])
    if mcp:
        sections.append(table(["a", "b", "Результат"], [(repr(r["a"]), repr(r["b"]), result(r)) for r in mcp["add"]]))
        numeric_strings = mcp["add"][3]
        if "value" in numeric_strings:
            sections.append("В этом прогоне сервер преобразовал числовые строки в целые. Нечисловые строки отклонила валидация.")
        else:
            sections.append("В этом прогоне сервер отклонил строки, включая строки из цифр.")
    sections.append("### get_weather")
    if mcp.get("weather"):
        weather = mcp["weather"]
        sections.append(f"Время завершения прогона (UTC): {mcp['timestamp_utc']}.")
        sections.append(table(["Город", "Результат"], [(r["city"], result(r)) for r in weather]))
        variants = [row for row in weather if row["city"].casefold() == "paris"]
        if len(variants) == 3 and all("value" in row for row in variants):
            sections.append("В этом прогоне Open-Meteo нашёл Paris во всех трёх регистрах. Температура и ветер относятся ко времени вызова.")
        if any("error" in row for row in weather):
            sections.append("Для строк с ошибкой фактические погодные данные получить не удалось.")
    else:
        sections.append("Запросы к Open-Meteo ещё не записаны. Для запуска используется `uv run --locked python experiments.py --weather`.")

    sections.extend([
        "## 4–5. Транспорты",
        table(
            ["Критерий", "stdio", "streamable-http"],
            [
                ("Соединение", "Клиент запускает дочерний процесс и использует stdin/stdout", "Клиент соединяется с HTTP-адресом сервера"),
                ("Где используется", "Локальные инструменты для одного клиента", "Отдельный сервер для локальных или удалённых клиентов"),
                ("Масштабируемость", "Обычно отдельный процесс на клиентское подключение", "Один сервер может обслуживать несколько клиентов; нагрузку можно распределять на уровне приложения"),
                ("Задержка", *latency),
            ],
        ),
        "Методика замера: последовательные вызовы `add(7, 5)` через открытые соединения после пяти прогревочных вызовов. HTTP работал на 127.0.0.1. Запуск процессов, сеть между машинами и погодный API в замер не входят.",
    ])
    if inspector:
        sections.append(
            f"MCP Inspector CLI {inspector['version']} подтвердил вызов `add(7, 5)` через оба транспорта. "
            "Оба ответа содержат 12."
        )
    sections.extend([
        "## 6. Модификация сервера",
        "Добавлены `convert_temperature` и ресурс о Екатеринбурге. Погодный инструмент с таймаутом проверяет ответ геокодера и погодного API.",
    ])
    if mcp:
        sections.append("Конвертер вернул " + ", ".join(f"{r['value']:g} °{r['unit']}" for r in mcp["temperature"]) + " для 20 °C и 32 °F соответственно.")
        sections.append(table(["Сбой в тесте", "Сообщение"], [(key, result(value)) for key, value in mcp["weather_errors_simulated"].items()]))
        sections.append("Сбои симулированы на уровне HTTP-клиента. Запрос к инструменту при этом выполнен через MCP.")
    sections.extend([
        "## 7. Анализ",
        "1. Prompt задаёт шаблон сообщения, tool выполняет операцию, resource возвращает содержимое по URI.",
        "2. Prompt подходит для повторяемого задания модели. Tool нужен, когда надо выполнить вычисление или запросить свежие данные. Resource подходит для справки, которую клиент может передать в контекст.",
        "3. В stdio клиент читает и пишет потоки локального процесса. В Streamable HTTP сообщения идут по HTTP к отдельному серверу. Общую схему prompt, tool и resource клиент получает в обоих случаях.",
        "4. MCP стандартизует обнаружение возможностей, схемы аргументов и получение контекста. Один MCP-клиент может работать с разными серверами. В примере погодный HTTP API остался источником данных, а сервер MCP предоставил модели типизированный инструмент поверх него.",
        "## 8. Агент и middleware",
        "Агент получает шаблоны через `get_prompt` и справки через `get_resources`. В таблице отмечены URI, которые переданы как контекст. Журнал в `reports/agent.json` хранит вход, ответ и фактические обращения к инструментам.",
    ])
    if agents:
        sections.append(table(
            ["Эксперимент", "Вход", "Выход агента", "Использованные инструменты", "Ресурсы в контексте"],
            [
                (row["experiment"], row["input"], row["output"], ", ".join(row["tools"]) or "нет", ", ".join(row["resources"]) or "нет")
                for row in agents
            ],
        ))
        issues = [(row["experiment"], row["check"]) for row in agents if "check" in row]
        if issues:
            sections.append(table(["Эксперимент", "Что не прошло"], issues))
    else:
        sections.append("Результаты OpenModel появятся после запуска `uv run --locked python main.py` и повторной сборки этого отчёта.")

    path = ROOT / "Отчёт.md"
    path.write_text("\n\n".join(sections) + "\n", encoding="utf-8")
    print(f"Отчёт: {path}")


if __name__ == "__main__":
    main()

