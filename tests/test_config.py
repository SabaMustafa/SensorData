"""Choosing the database from the settings in .env."""
from sqlalchemy.engine import make_url

from config import SQLITE_URL, database_url


def test_no_settings_means_the_sqlite_file():
    assert database_url({}) == SQLITE_URL


def test_password_alone_means_local_postgresql():
    url = make_url(database_url({"DB_PASSWORD": "p@ss:w/rd#1"}))
    assert url.drivername == "postgresql+psycopg"
    assert (url.username, url.host, url.port, url.database) == (
        "postgres", "localhost", 5432, "hivewatch",
    )
    # Special characters survive the trip through the address.
    assert url.password == "p@ss:w/rd#1"


def test_other_names_and_full_addresses():
    url = make_url(database_url({"DB_PASSWORD": "x", "DB_NAME": "beehive", "DB_PORT": "5433"}))
    assert (url.database, url.port) == ("beehive", 5433)
    hosted = database_url({"DATABASE_URL": "postgres://u:p@db.example.com/hive", "DB_PASSWORD": "x"})
    assert hosted == "postgresql+psycopg://u:p@db.example.com/hive"
