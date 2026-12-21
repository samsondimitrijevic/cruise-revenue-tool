import csv
import os
from pathlib import Path

import psycopg
from psycopg import sql
from dotenv import load_dotenv


project_folder = Path(__file__).resolve().parent.parent
data_folder = project_folder / "data"
load_dotenv(project_folder / ".env")

tables = ["ships", "suite_types", "voyages", "prices", "bookings"]

with psycopg.connect(
    host="localhost",
    port=5433,
    dbname=os.environ["POSTGRES_DB"],
    user=os.environ["POSTGRES_USER"],
    password=os.environ["POSTGRES_PASSWORD"],
) as connection:
    with connection.transaction():
        table_names = sql.SQL(", ").join(sql.Identifier(table) for table in tables)
        with connection.cursor() as cursor:
            cursor.execute(sql.SQL("TRUNCATE TABLE {}").format(table_names))

            for table in tables:
                csv_path = data_folder / f"{table}.csv"
                if not csv_path.exists():
                    print(f"{table} skipped")
                    continue

                # Use the CSV header to define the COPY column order.
                with csv_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
                    header = next(csv.reader(csv_file))

                columns = sql.SQL(", ").join(sql.Identifier(column) for column in header)
                copy_statement = sql.SQL(
                    "COPY {} ({}) FROM STDIN WITH (FORMAT CSV, HEADER)"
                ).format(sql.Identifier(table), columns)

                with csv_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
                    with cursor.copy(copy_statement) as copy:
                        copy.write(csv_file.read())

                cursor.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table)))
                row_count = cursor.fetchone()[0]

                print(f"{table}: {row_count} rows")
