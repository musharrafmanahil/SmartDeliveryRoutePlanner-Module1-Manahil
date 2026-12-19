"""Validate the road table and select the approved directed network."""

import numpy as np
import pandas as pd


def check_connectivity(roads, nodes):
    # A single node must reach all nodes and be reachable from them all.
    for source, target in [("Node_Start", "Node_End"), ("Node_End", "Node_Start")]:
        reached = {min(nodes)}
        while True:
            neighbours = set(roads.loc[roads[source].isin(reached), target])
            if neighbours <= reached:
                break
            reached.update(neighbours)
        if reached != nodes:
            raise ValueError("Selected network is not strongly connected")


def load_roads(path):
    roads = pd.read_csv(path, encoding="utf-8-sig")
    columns = ["Link", "Length", "Node_Start", "Node_End", "Longitude_Start",
               "Latitude_Start", "Longitude_End", "Latitude_End"]
    if not set(columns) <= set(roads):
        raise ValueError("Missing required link.csv columns")
    roads = roads[columns].apply(pd.to_numeric, errors="coerce")
    if not np.isfinite(roads.values).all() or (roads.Length <= 0).any():
        raise ValueError("Invalid road value or non-positive length")
    for key in ["Link", "Node_Start", "Node_End"]:
        if (roads[key] < 0).any() or (roads[key] % 1 != 0).any():
            raise ValueError(f"Invalid identifier in {key}")
        roads[key] = roads[key].astype(int)
    if roads.Link.duplicated().any() or (roads.Link == 0).any():
        raise ValueError("Expected unique positive Link identifiers")

    endpoints = []
    for end in ["Start", "End"]:
        points = roads[[f"Node_{end}", f"Longitude_{end}", f"Latitude_{end}"]].copy()
        points.columns = ["node", "lon", "lat"]
        endpoints.append(points)
    points = pd.concat(endpoints).drop_duplicates().set_index("node")
    if (points.lon.abs() > 180).any() or (points.lat.abs() > 90).any():
        raise ValueError("Coordinates outside geographical bounds")
    points = points.drop([61, 115], errors="ignore")
    if points.index.has_duplicates:
        raise ValueError("Unexpected conflicting node coordinates")

    score = 0.74 * (points.lon - 104.05)**2 + (points.lat - 30.67)**2
    nodes = set(score.nsmallest(40).index)
    selected = roads.Node_Start.isin(nodes) & roads.Node_End.isin(nodes)
    subset = roads[selected].copy()
    if len(nodes) != 40 or len(subset) != 109:
        raise ValueError("Expected 40 nodes and 109 directed links")
    if subset.duplicated(["Node_Start", "Node_End"]).any() or (
            subset.Node_Start == subset.Node_End).any():
        raise ValueError("Duplicate directed edge or self-loop")
    check_connectivity(subset, nodes)
    subset["distance_km"] = subset.Length / 1000
    return subset.sort_values("Link"), pd.Index(roads.Link)
