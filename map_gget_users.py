# References:
# https://developers.google.com/analytics/devguides/reporting/data/v1/quickstart-client-libraries
# https://developers.google.com/analytics/devguides/reporting/data/v1/api-schema
# https://geopandas.org/en/stable/docs/user_guide/mapping.html

# Packages to fetch data from GA instance
import os
import sys
import json
from cryptography.fernet import Fernet
from google.analytics.data_v1beta import BetaAnalyticsDataClient
from google.analytics.data_v1beta.types import (
    DateRange,
    Dimension,
    Metric,
    RunReportRequest,
)

# Packages for plotting
import pandas as pd
import numpy as np
import geopandas
import country_converter as coco
import matplotlib
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap

# The gget website stopped sending visits to Google Analytics when its GA tag was
# removed (scverse/gget#291, deployed on December 9, 2026), so the map is frozen
# at that date and no longer updated.
FROZEN_END_DATE = "2026-12-09"
FROZEN_NOTE = (
    "This map is no longer updated. "
    "It shows active users from August 2020 to December 9, 2026."
)


def sample_run_report(
    property_id,
    datatype="activeUsers",
    dimension="country",
    start_date="2020-08-01",
    end_date=FROZEN_END_DATE,
):
    """
    Returns the number of [datatype] per [dimension] from [start_date] to [end_date]
    from a Google Analytics 4 property (defined by [property_id]).
    
    Possible values for start_date/end_date: 365daysAgo, 30daysAgo, 7daysAgo, 2daysAgo, yesterday, today
    (Alternatively: specify date, e.g. 2020-08-01)
    """

    # Using a default constructor instructs the client to use the credentials
    # specified in GOOGLE_APPLICATION_CREDENTIALS environment variable
    client = BetaAnalyticsDataClient()

    request = RunReportRequest(
        property=f"properties/{property_id}",
        dimensions=[Dimension(name=dimension)],
        metrics=[Metric(name=datatype)],
        date_ranges=[DateRange(start_date=start_date, end_date=end_date)],
    )
    response = client.run_report(request)

    return response


def get_GA_data(property_id):
    """
    Wrapper function to fetch and clean up data returned by the sample_run_report function.
    """

    response = sample_run_report(property_id)

    countries = []
    counts = []
    for row in response.rows:
        countries.append(row.dimension_values[0].value)
        counts.append(row.metric_values[0].value)

    df = pd.DataFrame()
    df["country"] = countries
    df["user_count"] = counts

    return df


def plot_gget_user(property_id):
    """
    Plot number of visitors to the gget visitors during the last 30 days
    by country.
    """
    # Get latest data from gget GA property
    df = get_GA_data(property_id)

    # Load world dataframe
    # geopandas 1.0 removed its bundled datasets, so the same Natural Earth
    # low-res countries file (copied from geopandas 0.12.2) is kept in this repo
    world = geopandas.read_file(
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "naturalearth_lowres", "naturalearth_lowres.shp")
    )

    # Drop Antarctica because it takes up a lot of space on the map
    world = world[(world.pop_est > 0) & (world.name != "Antarctica")]

    # Convert country names to ISO3 standard
    df["iso_a3"] = coco.convert(df["country"].values, to="ISO3")

    # Add user counts to world data frame and replace NaNs with 0s
    world = pd.merge(world, df, how="left", on="iso_a3")
    world["user_count"] = world["user_count"].fillna(0)
    world["user_count"] = world["user_count"].astype(int)

    # Uncomment for country name labels
    # Get coordinates from polygon for country labels
    world["coords"] = world["geometry"].apply(
        lambda x: x.representative_point().coords[:]
    )
    world["coords"] = [coords[0] for coords in world["coords"]]
    # Add column defining whether user count > 0
    world["show_name"] = world["user_count"] > 0

    # Create world plot
    fig, ax = plt.subplots(1, figsize=(20, 10))

    fontsize = 15
    cmap = "OrRd"  # Alternative color maps: OrRd YlGn Greens YlOrRd
    # cmap="Blues"
    col = "user_count"
    world[col] = world[col].astype(int)
    vmax = world[col].max()
    # vmax=1000

    # Remove the axes
    ax.axis("off")

    # Define normalization for colormap
    if vmax > 1 and vmax < 20:
        norm = matplotlib.colors.Normalize(0, vmax)
        
        #  Make 0 values transparent (LogNorm does this automatically)
        colormap = matplotlib.colormaps[cmap].resampled(256)
        new_cmap = colormap(np.linspace(0, 1, 256))
        trans = np.array([0/256, 0/256, 0/256, 0])
        new_cmap[0, :] = trans
        cmap = ListedColormap(new_cmap)

    elif vmax >= 20:
        norm = matplotlib.colors.LogNorm(1, vmax)
        
    else:
        norm = matplotlib.colors.Normalize(0, 3)
        
        #  Make 0 values transparent
        colormap = matplotlib.colormaps[cmap].resampled(256)
        new_cmap = colormap(np.linspace(0, 1, 256))
        trans = np.array([0/256, 0/256, 0/256, 0])
        new_cmap[0, :] = trans
        cmap = ListedColormap(new_cmap)

    # Plot world
    world.plot(
        column=col, ax=ax, edgecolor="grey", linewidth=0.5, cmap=cmap, norm=norm
    )

    # Add colormap legend
    cbaxes = fig.add_axes([0.15, 0.25, 0.01, 0.4])
    cbar = fig.colorbar(matplotlib.cm.ScalarMappable(norm=norm, cmap=cmap), cax=cbaxes)
    cbar.set_label(label="Number of active users", size=fontsize, labelpad=-65, c="grey")
    cbar.ax.tick_params(which="both", labelsize=fontsize - 2, color="grey", labelcolor="grey")

    # Note that the map is frozen
    ax.text(
        0.5,
        -0.02,
        FROZEN_NOTE,
        transform=ax.transAxes,
        ha="center",
        va="top",
        fontsize=fontsize,
        c="grey",
    )

#     # Label all countries where user count > 0
#     for idx, row in world[world["show_name"] == True].iterrows():
#         ax.annotate(row["name"], xy=row["coords"], horizontalalignment="center", color="#58a5ff", weight="bold")

#     # Set figure title
#     ax.set_title(
#         "Number of active users of the gget website in the last 30 days",
#         fontsize=fontsize + 2,
#     )

    fig.savefig("gget_user_map.png", bbox_inches="tight", dpi=300, transparent=True)


if __name__ == "__main__" :
    # Decrypt GA credentials
    key = sys.argv[2]
    fernet = Fernet(key)

    with open("ga_creds_encrypted.json","rb") as file:
        ga_creds_encrypted = file.read()

    ga_creds = fernet.decrypt(ga_creds_encrypted)

    with open("ga_creds.json", "w") as outfile:
        json.dump(json.loads(ga_creds.decode("utf-8")), outfile)
    
    # Set path to GA credential as environment variable
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = "ga_creds.json"
    
    # Generate user per country heatmap world
    plot_gget_user(property_id=sys.argv[1])
    
    # Delete GA credentials environment variable
    del os.environ["GOOGLE_APPLICATION_CREDENTIALS"]
    # Delete GA creds json
    os.remove("ga_creds.json")
