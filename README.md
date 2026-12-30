# QueryPilot

A local text-to-SQL workspace by [INZAMAM428](https://github.com/INZAMAM428). Ask a question, review the proposed SQLite query and run it against a demo, a local database or a PostgreSQL snapshot.

![QueryPilot showing monthly revenue, SQL and a line chart](dashboard.png)

## Start in Windows

Install Python 3.12, extract this repository and double-click **Start-Windows.cmd**. The launcher creates a virtual environment and installs dependencies. Open [localhost:8001](http://127.0.0.1:8001) when the server starts. The first installation needs internet access. Press Ctrl+C in the terminal to stop.

To run manually on macOS or Linux, use the following commands from the repository directory.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

## Try the demo

The workspace opens with a fixed monthly revenue query on 1,600 synthetic orders across 120 customers and eight products. It needs no API key or external model.

1. Enter **Top 5 products by revenue**, then click **Generate SQL**. The assistant compiles a preview. Review the date filters, aggregation and joins before execution.
2. Click **Query plan** to see SQLite's plan or **Run query** to fetch results. Ctrl+Enter also runs the editor.
3. Choose **Chart** or **Table**. Change the axes, hover for values or sort by a column header. Charts display up to 60 numeric rows. CSV and JSON contain the returned batch only.
4. **History** restores the last 20 executed statements in this tab. Refreshing clears them.

## How question answering works

**Offline assistant** uses character n-gram TF-IDF and cosine similarity to match a retail metric. Rules then compose the joins, region or month filters, grouping and ranking. Supported measures are revenue, order count, units, average order value and distinct buyers. This mode is specific to the included retail schema. Unrecognized constraints can be missed.

**Ollama** supports questions against other schemas. Start the local Ollama service and install a model with JSON support, for example with `ollama pull qwen2.5:3b`. Select Ollama and enter the exact model name. QueryPilot sends the question and table/column metadata to the local chat endpoint. It sends a failed SQL preview and validation error for one correction if needed. Use a locally hosted model if you want processing to stay on your device. The app does not include model weights.

## Bring your data

### SQLite

From an activated environment, run `python app.py --db "path/to/sales.sqlite"`. On Windows, you can also run `.\Start-Windows.cmd --db "C:\Data\sales.sqlite"`. Select the new database in the sidebar. Ordinary tables are supported. Use the SQL editor directly or choose Ollama.

### PostgreSQL

Set **QP_POSTGRES** to a PostgreSQL connection string using your local environment or secret manager. Use a dedicated account with read access only to the intended data. Set **QP_TABLES** to comma-separated public table names such as `orders,customers` before starting the server.

At startup the app copies those tables into a temporary SQLite database under a read-only PostgreSQL transaction. The import stops if a table exceeds 50,000 rows or a PostgreSQL statement exceeds five seconds. Restart to refresh. Numeric values use SQLite numeric affinity. Other values become text, and relationships, indexes and native PostgreSQL semantics are not copied. Check decimal precision for sensitive calculations. The application executes user queries on the snapshot.

## Validation and boundaries

SQLGlot checks the syntax tree for a single query. SQLite opens in read-only mode with query-only enforcement, a table and function authorizer, a progress deadline of roughly three seconds, and limits on result length and expression depth. The default preview is 500 rows, configurable up to 1,000. A second approximate size cap limits large responses. CSV export prefixes potential spreadsheet formula strings. JSON preserves the returned row structure.

This is a single-user application bound to loopback. It does not implement login, row-level permissions or a hardened sandbox. Use trusted databases, keep it off public networks and inspect generated SQL. A valid query can still answer the wrong question. The API reference is available at [localhost:8001/docs](http://127.0.0.1:8001/docs).

## Evaluation

The offline assistant matched the ordered output of **20 of 20** reference SQL queries on the seeded retail database. The first run matched 18. Two cases were used to improve date filtering and ranking, so this is a development regression suite. It does not estimate accuracy on unseen databases or evaluate an Ollama model. Inspect [all questions, generated queries and reference SQL](benchmark.json).

```bash
python benchmark.py
python -m unittest -v
```

For the optional browser test, stop the app first so port 8001 is free.

```bash
python -m pip install playwright
python -m playwright install chromium
python browser_test.py
```

The test starts its own server, exercises the UI, checks the two downloads and mobile width, and refreshes dashboard.png using the demo. Run it with QP_POSTGRES unset so screenshots contain only demo metadata.

## Project structure

| File | Responsibility |
| --- | --- |
| app.py | FastAPI routes, preview and correction workflow |
| assistant.py | Metric retrieval, SQL composition and Ollama adapter |
| database.py | Synthetic data, PostgreSQL import, validation and execution |
| web/ | Browser workspace, charts, history and exports |
| benchmark.py | Execution comparison against reference SQL |
| test_app.py, browser_test.py | API, database and browser checks |
