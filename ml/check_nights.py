"""Find the nights that look wrong, so you only have to check a few by hand.

Usage (from the NightFlight folder, after data_cleaning.py):
    uv run ml/check_nights.py

The idea: the radars do not share equipment, but they do share the birds.
If one radar disagrees with the others, something may be wrong.
"""

import pandas as pd

from data_cleaning import OUTPUT_FILE

SHOW = 10              # longest list to print
BUSY = 0.90            # busier than 90% of this radar's own nights
FAIRLY_BUSY = 0.75
QUIET = 0.50
MIN_NIGHTS = 10        # a month needs this many nights to be compared
MONTH_FACTOR = 4       # a month is strange if it is 4 times lower or higher than usual


def add_ranks(nights):
    """rank = 0.95 means busier than 95% of the good nights at the same radar.

    Radars count differently, so we compare ranks and not the bird numbers themselves.
    """
    tables = []
    for _, table in nights.groupby("radar"):
        good = table.loc[table["reliable"], "birds"].sort_values().to_numpy()
        value = table["birds"].fillna(table["birds_unfiltered"])
        rank = pd.Series(good.searchsorted(value.fillna(0)), index=table.index) / max(len(good), 1)
        tables.append(table.assign(rank=rank.where(value.notna()).round(2)))
    return pd.concat(tables)


def add_other_radars(nights):
    """For each night: what did the other radars see? Only their reliable nights count."""
    ranks = nights[nights["reliable"]].pivot(index="night", columns="radar", values="rank")
    parts = []
    for radar, table in nights.groupby("radar"):
        others = ranks.drop(columns=radar, errors="ignore").reindex(table["night"])
        parts.append(table.assign(
            others=others.notna().sum(axis=1).to_numpy(),
            others_highest=others.max(axis=1).to_numpy(),
        ))
    return pd.concat(parts)


def find_strange_months(nights):
    """Compare each month with the same month in other years at the same radar."""
    table = nights.dropna(subset=["birds_unfiltered"]).copy()
    table["year"], table["month"] = table["night"].str[:4], table["night"].str[5:7]
    months = table.groupby(["radar", "month", "year"])["birds_unfiltered"].agg(["median", "size"])
    months = months[months["size"] >= MIN_NIGHTS].reset_index()

    strange = []
    for _, group in months.groupby(["radar", "month"]):
        for index, row in group.iterrows():
            usual = group.drop(index)["median"].median()
            if usual > 0 and not usual / MONTH_FACTOR <= row["median"] <= usual * MONTH_FACTOR:
                strange.append({"radar": row["radar"], "month": f"{row['year']}-{row['month']}",
                                "birds": round(row["median"], 1), "usual": round(usual, 1)})
    return pd.DataFrame(strange)


def show(title, table, columns=None):
    print(f"\n=== {title}: {len(table)} ===")
    if len(table):
        print(table[columns or list(table.columns)].head(SHOW).to_string(index=False))
        if len(table) > SHOW:
            print(f"... and {len(table) - SHOW} more")


def main():
    nights = pd.read_csv(OUTPUT_FILE)
    if "birds_unfiltered" not in nights:
        raise SystemExit("nights.csv is from an older version, run data_cleaning.py again first")
    nights = add_other_radars(add_ranks(nights))

    impossible = nights[(nights["birds"] < 0) | nights.duplicated(["radar", "night"], keep=False)]
    show("IMPOSSIBLE (negative or double)", impossible, ["radar", "night", "birds"])

    # removed by us, but it looked busy here and another radar was busy too
    lost = nights[
        ~nights["reliable"] & (nights["good_share"] > 0)
        & (nights["rank"] >= BUSY) & (nights["others_highest"] >= FAIRLY_BUSY)
    ].sort_values("rank", ascending=False)
    show("REMOVED, BUT MAYBE A REAL BIG NIGHT", lost,
         ["radar", "night", "birds_unfiltered", "good_share", "rank", "others_highest"])

    # kept by us, but every other radar was quiet
    noise = nights[
        nights["reliable"] & (nights["rank"] >= BUSY)
        & (nights["others"] >= 2) & (nights["others_highest"] < QUIET)
    ].sort_values("rank", ascending=False)
    show("KEPT, BUT MAYBE NOISE", noise,
         ["radar", "night", "birds", "good_share", "rank", "others_highest"])

    show("STRANGE MONTHS (middle night compared with other years)", find_strange_months(nights))

    top = nights[nights["reliable"]].sort_values("birds", ascending=False)
    top = top.groupby("radar").head(3).sort_values(["radar", "birds"], ascending=[True, False])
    print("\n=== BUSIEST 3 NIGHTS PER RADAR ===")
    print(top[["radar", "night", "birds", "good_share", "others_highest"]].to_string(index=False))

    busy = nights[nights["rank"] >= BUSY]
    print(f"\n{len(busy)} busy nights in total, {len(lost)} maybe lost, {len(noise)} maybe noise")


if __name__ == "__main__":
    main()