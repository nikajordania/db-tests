"""Database access for tests: db.person().find_by_id(5)

New query: add a method to the mapper of its table. New table: add a mapper and import it below.
The SQL is a t-string: values in {} are passed to the database separately, so do not put quotes around {}.
Writes are saved at once and skip the application's rules; a test deletes what it inserted.

PERSONS_LOG_DB = all (default: query, parameters and result), query (no result) or false
PERSONS_DB_URL, PERSONS_DB_USER, PERSONS_DB_PASSWORD = the connection
All of them can be set in the .env file, see .env.example
"""

from config.db.connection import MAX_ROWS, execute, many, one
from config.db.mapper.person_mapper import PersonMapper as person
