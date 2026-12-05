"""Export the monthly rental mart to a reproducible reference CSV."""

import argparse
import csv
from pathlib import Path

import duckdb


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, required=True)
    args = parser.parse_args()

    output_path = Path("data/processed/monthly_rentals.csv")

    # Read the validated mart without modifying the database.
    with duckdb.connect(str(args.db), read_only=True) as connection:
        rows = connection.execute("""
            select
                rental_month,
                rentals_2011,
                rentals_2012,
                rental_change,
                recorded_hours_2011,
                recorded_hours_2012
            from main.mart_monthly_rentals
            order by rental_month
        """).fetchall()

    if not rows:
        raise SystemExit("The monthly mart is empty. Nothing was exported.")

    # Keep the column order and line endings consistent for later comparisons.
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as csv_file:
        writer = csv.writer(csv_file, lineterminator="\n")
        writer.writerow([
            "rental_month", "rentals_2011", "rentals_2012",
            "rental_change", "recorded_hours_2011", "recorded_hours_2012",
        ])
        writer.writerows(rows)

    print(f"Exported {len(rows)} months to {output_path}")


if __name__ == "__main__":
    main()