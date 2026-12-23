# Student tests

A test project for the person app. The code in `config/` is ready. Your job is to connect the project
to the app, write the first queries and write a test.

You need [uv](https://docs.astral.sh/uv/) and Java on your `PATH`. Start the Spring Boot app first and keep it running.

## Tasks

Search the project for `TODO` to find every place.

| TODO | File | What to do |
|---|---|---|
| 1 | `.env` | copy `.env.example` to `.env`, then set the database and API addresses, the user and the password |
| 2 | `pyproject.toml` | set the address of the OpenAPI specification |
| 3 | terminal | run `uv sync` to generate the API client and the database models |
| 4 | `config/db/mapper/person_mapper.py` | write the select for `find_by_id` |
| 5 | `config/db/mapper/person_mapper.py` | write the select for `find_by_group` |
| 6 | `tests/test_first.py` | write a test that compares the API with the database |

Run the tests after every task from 3 on. One more test passes each time:

```powershell
uv run pytest
```

## Where to find the values

- **Database:** `src/main/resources/application.properties` of the Spring Boot app has the user, the password,
  the database name (`app.h2.db-name`) and the port (`app.h2.pg-port`).
- **API:** the app runs on port 8080, unless `server.port` is set in the same file.
- **OpenAPI specification:** springdoc publishes it at the path `/v3/api-docs`. Open the address in a browser to check it.

## Writing a query

`uv sync` creates a model for every table: table `person` has `PersonRow`.
You can see them in `.venv\Lib\site-packages\persons_db_models.py`.

| Function | Use it for | Returns |
|---|---|---|
| `one(Model, t"...")` | a select that finds at most one row | the row or `None` |
| `many(Model, t"...")` | a select that finds several rows | a list |
| `execute(t"...")` | insert, update, delete | the number of changed rows |

Put values in `{}` without quotes. This example is for another table:

```python
many(CourseRow, t"select * from course where level = {level} order by id")
```

## Problems

| Message | What to do |
|---|---|
| `unknown url type: 'TODO'` | do TODO 2 |
| `PERSONS_DB_URL is not set` | do TODO 1: `.env` does not exist yet |
| `missing "=" after "TODO"` | do TODO 1: `PERSONS_DB_URL` in `.env` is still `TODO` |
| `No module named 'persons_db_models'` | do TODO 3 |
| `Connection refused` | start the Spring Boot app and check the ports |
