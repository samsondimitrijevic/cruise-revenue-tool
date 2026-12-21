from pathlib import Path

import pandas as pd


def choose_region(ship_id, month):
    """Choose the region for a ship and departure month."""
    if month in (11, 12, 1, 2, 3):
        return "Caribbean"
    if ship_id == 2 and month in (6, 7, 8):
        return "Northern Europe"
    return "Mediterranean"


data_folder = Path(__file__).resolve().parent.parent / "data"
ships = pd.read_csv(data_folder / "ships.csv")
routes = pd.read_csv(data_folder / "routes.csv")

voyages = []
voyage_id = 1

# Build every ship's voyages in ship file order.
for ship_id in ships["ship_id"]:
    departure = pd.Timestamp("2024-01-06")
    route_indexes = {}

    while departure <= pd.Timestamp("2027-12-31"):
        region = choose_region(int(ship_id), departure.month)
        region_routes = routes[routes["region"] == region].reset_index(drop=True)

        if region_routes.empty:
            raise ValueError(f"No routes found for region: {region}")

        route_index = route_indexes.get(region, 0)
        route = region_routes.iloc[route_index]
        route_indexes[region] = (route_index + 1) % len(region_routes)

        voyages.append(
            {
                "voyage_id": voyage_id,
                "ship_id": int(ship_id),
                "region": region,
                "departure_port": route["departure_port"],
                "arrival_port": route["arrival_port"],
                "departure_date": departure.strftime("%Y-%m-%d"),
                "nights": int(route["nights"]),
            }
        )

        voyage_id += 1
        departure = departure + pd.Timedelta(days=int(route["nights"]))

voyages = pd.DataFrame(
    voyages,
    columns=[
        "voyage_id",
        "ship_id",
        "region",
        "departure_port",
        "arrival_port",
        "departure_date",
        "nights",
    ],
)

voyages.to_csv(data_folder / "voyages.csv", index=False)

print(f"Number of voyages: {len(voyages)}")

print("Number per ship:")
for ship_id, count in voyages.groupby("ship_id").size().items():
    print(f"Ship {ship_id}: {count}")

print("Number per ship and region:")
for (ship_id, region), count in voyages.groupby(["ship_id", "region"]).size().items():
    print(f"Ship {ship_id}, {region}: {count}")
