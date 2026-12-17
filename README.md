# Домашнее задание по MCP

Основа проекта: [MCP Experiment Lab](https://github.com/Marakya/agent_top_AI). Сервер сохраняет имена исходных инструментов, prompt и двух ресурсов. Изменённые шаблон и Markdown-файлы выбираются режимом `revised`.

## Запуск в PowerShell

Откройте терминал в папке проекта. Нужны Python 3.12 и `uv`.

```powershell
uv sync --locked
uv run --locked python experiments.py --weather
uv run --locked python main.py
uv run --locked python report.py
```

Первая серия запускает сервер в обоих режимах, замеряет вызовы `add` и делает пробные запросы к Open-Meteo. Для проверки без запросов погоды опустите `--weather`.

Вторая серия попросит ключ OpenModel в скрытом поле или прочитает его из `OPENMODEL_API_KEY`. Для другой модели можно задать `OPENMODEL_MODEL`. Результаты всех серий сохраняются в `reports`. Последняя команда собирает `Отчёт.md`.

## MCP Inspector

Для Windows используйте `npx.cmd`. Для stdio выполните в папке проекта:

```powershell
npx.cmd -y @modelcontextprotocol/inspector@0.21.1 uv run --locked python mcp-server.py
```

В Inspector подключитесь к STDIO и откройте Tools, Prompts и Resources. Для HTTP в одном терминале запустите сервер:

```powershell
uv run --locked python mcp-server.py --transport streamable-http --port 8000
```

В другом откройте Inspector:

```powershell
npx.cmd -y @modelcontextprotocol/inspector@0.21.1
```

Выберите Streamable HTTP, укажите `http://127.0.0.1:8000/mcp` и подключитесь. В обоих режимах можно выполнить `add` с аргументами `7` и `5`. Сервер вернёт `12`.

Для изменённой версии prompt и файлов перед запуском сервера задайте `$env:MCP_VARIANT = "revised"`. В автоматических экспериментах переключение уже предусмотрено.

