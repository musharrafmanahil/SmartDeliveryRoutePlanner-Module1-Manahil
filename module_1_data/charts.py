"""Save three headless charts, using only the columns needed for plotting."""

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def plot_charts(folder, mode):
    data = pd.read_csv(folder / "traffic.csv",
                       usecols=["hour", "distance_km", "travel_time_min"])
    minutes = data.travel_time_min

    def save(name, title, xlabel, ylabel):
        plt.title(f"{title} ({mode}, n={len(data):,})")
        plt.xlabel(xlabel)
        plt.ylabel(ylabel)
        plt.tight_layout()
        plt.savefig(folder / name, dpi=140)
        plt.close()

    hourly = data.groupby("hour").travel_time_min.mean()
    plt.figure()
    plt.bar(hourly.index, hourly, color="teal")
    plt.xticks(hourly.index, [f"{h:02}:00" for h in hourly.index], rotation=45, ha="right")
    save("hour.png", "Mean link travel time by hour", "Observed hour", "Minutes")

    plt.figure()
    if len(data) > 50000:
        plt.hexbin(data.distance_km, minutes, gridsize=55, mincnt=1, bins="log")
        plt.colorbar(label="Observations (log scale)")
    else:
        plt.scatter(data.distance_km, minutes, alpha=0.5, s=12)
    save("distance.png", "Distance versus travel time", "Distance (km)", "Minutes")

    plt.figure()
    plt.hist(minutes, bins=30, color="teal", edgecolor="white")
    save("distribution.png", "Link travel time distribution", "Minutes", "Observations")
