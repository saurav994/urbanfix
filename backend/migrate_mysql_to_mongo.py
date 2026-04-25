from __future__ import annotations

import os
from datetime import date, datetime, time
from decimal import Decimal

import mysql.connector
from dotenv import load_dotenv
from pymongo import MongoClient


load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))


MYSQL_CONFIG = {
    "host": os.environ.get("DB_HOST", "localhost"),
    "port": int(os.environ.get("DB_PORT", 3306)),
    "user": os.environ.get("DB_USER", "root"),
    "password": os.environ.get("DB_PASS", ""),
    "database": "smartcity_db",
    "charset": "utf8mb4",
}

MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017/")
MONGO_DB = os.environ.get("MONGO_DB", "smartcity_db")


PREFERRED_TABLE_ORDER = [
    "priorities",
    "departments",
    "categories",
    "locations",
    "users",
    "complaints",
    "status_updates",
    "feedback",
    "analytics_logs",
    "email_templates",
    "user_email_preferences",
    "email_queue",
    "email_logs",
    "crime_types",
    "crime_incidents",
]


def normalize_value(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, time.min)
    if isinstance(value, time):
        return value.strftime("%H:%M:%S")
    if isinstance(value, bytes):
        try:
            return value.decode("utf-8")
        except Exception:
            return value.hex()
    return value


def normalize_row(row):
    return {key: normalize_value(value) for key, value in row.items()}


def get_mysql_tables(conn):
    cursor = conn.cursor()
    try:
        cursor.execute("SHOW FULL TABLES WHERE Table_type = 'BASE TABLE'")
        rows = cursor.fetchall()
        return [row[0] for row in rows]
    finally:
        cursor.close()


def migrate_table(mysql_conn, mongo_db, table_name):
    cursor = mysql_conn.cursor(dictionary=True)
    try:
        cursor.execute(f"SELECT * FROM {table_name}")
        rows = cursor.fetchall()
    finally:
        cursor.close()

    docs = [normalize_row(row) for row in rows]
    collection = mongo_db[table_name]
    collection.delete_many({})
    if docs:
        collection.insert_many(docs)
    return len(docs)


def main():
    print("Connecting to MySQL...")
    mysql_conn = mysql.connector.connect(**MYSQL_CONFIG)

    print("Connecting to MongoDB...")
    mongo_client = MongoClient(MONGO_URI)
    mongo_db = mongo_client[MONGO_DB]

    try:
        existing_tables = set(get_mysql_tables(mysql_conn))
        ordered_tables = [t for t in PREFERRED_TABLE_ORDER if t in existing_tables]
        remaining_tables = sorted(existing_tables - set(ordered_tables))
        tables_to_migrate = ordered_tables + remaining_tables

        print(f"Migrating {len(tables_to_migrate)} tables into MongoDB database '{MONGO_DB}'")
        for table_name in tables_to_migrate:
            count = migrate_table(mysql_conn, mongo_db, table_name)
            print(f"  - {table_name}: {count} documents")

        print("\nMigration complete.")
        print("MongoDB collections:")
        for name in sorted(mongo_db.list_collection_names()):
            print(f"  - {name}: {mongo_db[name].count_documents({})} documents")
    finally:
        mysql_conn.close()
        mongo_client.close()


if __name__ == "__main__":
    main()
