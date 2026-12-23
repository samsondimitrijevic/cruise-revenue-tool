# Cruise Revenue Tool

A small revenue management tool for cruises. It shows which voyages need action, suggests a price, and lets a manager decide.

![The app](images/app.png)

**All prices, bookings and voyage dates are synthetic.** The two ships are fictional. The suite mix and routes come from public sources, listed in `data/ships.csv` and `data/routes.csv`. This project is not connected to or endorsed by any cruise line.

## What it does

1. Compares each future voyage with past voyages at the same number of days before departure (82 ahead, 78 behind, 216 on pace).
2. Forecasts the final occupancy with a low, middle and high value.
3. Suggests to raise, lower or keep each price, always between 85% and 130% of the first price.
4. Lets a manager approve or reject each suggestion in a small app, with bookings by country.

The tool never changes a price by itself. A person decides.

## Results

**Forecast test** on 360 voyage and suite type pairs of 2026. Errors are in points of occupancy. The simple guess is the usual final occupancy of past voyages.

| Days before departure | Forecast error | Simple guess error |
| --------------------- | -------------- | ------------------ |
| 28                    | 1.8            | 7.9                |
| 91                    | 4.1            | 7.9                |
| 182                   | 6.3            | 7.9                |
| 273                   | 7.6            | 7.9                |

**Revenue test** in a simulation of the same 360 pairs, repeated 20 times, with price sensitivity -1.2.

| Method                    | Revenue (million EUR) | Occupancy | Compared with fixed price |
| ------------------------- | --------------------- | --------- | ------------------------- |
| Fixed price               | 393.5                 | 89.5%     | 0.0%                      |
| Price advice of this tool | 403.6                 | 91.9%     | +2.6%                     |
| Simple rule               | 408.6                 | 88.2%     | +3.8%                     |

The advice earns more than a fixed price, but less than the simple rule. The simple rule uses the booking pattern that created the data, which nobody knows in real life. The tool also aims for a 90% full ship, not for the most revenue. This is the first thing to improve.

## Limits

- Results on synthetic data do not show how the tool would work on real bookings.
- The price sensitivity is an assumption. With -0.6 the advice earns 1.5% more than a fixed price, and with -1.8 it earns 3.4% more.
- The forecast helps little 9 months before departure.
- Port changes between seasons are ignored.

## Run it

You need Docker and Python 3.14. The commands are for Git Bash on Windows.

Create a file named `.env` with your own password:

```
POSTGRES_USER=cruise
POSTGRES_DB=cruise
POSTGRES_PASSWORD=choose_a_password
```

Then run:

```bash
py -m venv .venv
source .venv/Scripts/activate
python -m pip install -r requirements.txt
docker compose up -d
docker compose exec -T db psql -U cruise -d cruise < sql/schema.sql
python src/load_data.py
docker compose exec -T db psql -U cruise -d cruise < sql/booking_curve.sql
docker compose exec -T db psql -U cruise -d cruise < sql/booking_pace.sql
python src/forecast.py
python src/price_rules.py
python -m streamlit run src/app.py --server.address localhost
```

Run the tests with `python -m pytest`. Run the two studies with `python src/backtest.py` and `python src/value_test.py`.

## How AI was used

GitHub Copilot wrote the code from written prompts, one file at a time. Claude helped with the plan, the prompts and the code review. Each file was checked and run before it was saved. Corrections made to the Copilot code:

- `src/load_data.py`: count the rows in the database, not in the CSV file.
- `src/app.py`: a price cut was shown with a green up arrow, the forecast had a misleading green arrow, and a long table pushed the buttons down the page.
- `sql/schema.sql`: a new index made the country table much faster (from 5.6 seconds to 0.1 second in one test).

## Tools

Python, pandas, PostgreSQL, SQL, Docker, Streamlit, Power BI, pytest, GitHub Actions, GitHub Copilot
