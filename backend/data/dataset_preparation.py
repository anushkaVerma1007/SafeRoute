pip install osmnx

city_coords = {
    "Ahmedabad": (23.0225, 72.5714),
    "Bengaluru": (12.9716, 77.5946),
    "Chennai": (13.0827, 80.2707),
    "Coimbatore": (11.0168, 76.9558),
    "Delhi City": (28.6139, 77.2090),
    "Ghaziabad": (28.6692, 77.4538),
    "Hyderabad": (17.3850, 78.4867),
    "Indore": (22.7196, 75.8577),
    "Jaipur": (26.9124, 75.7873),
    "Kanpur": (26.4499, 80.3319),
    "Kochi": (9.9312, 76.2673),
    "Kolkata": (22.5726, 88.3639),
    "Kozhikode": (11.2588, 75.7804),
    "Lucknow": (26.8467, 80.9462),
    "Mumbai": (19.0760, 72.8777),
    "Nagpur": (21.1458, 79.0882),
    "Patna": (25.5941, 85.1376),
    "Pune": (18.5204, 73.8567),
    "Surat": (21.1702, 72.8311)
}

import pandas as pd
from scipy.spatial import KDTree

class LightLookup:
    def __init__(self, file):
        df = pd.read_csv(file)
        self.coords = df[['lat', 'lon']].values
        self.tree = KDTree(self.coords)
        self.light = df['light_intensity'].values

    def get_light(self, lat, lon):
        _, idx = self.tree.query([lat, lon])
        return self.light[idx]


light_model = LightLookup("india_data.csv")

import pandas as pd
from sklearn.preprocessing import MinMaxScaler
from scipy.spatial import KDTree


# load and clean data
def load_clean(file, col_name):
    df = pd.read_excel(file, skiprows=2)
    print(f"Columns in {file}: {df.columns.tolist()}") 
    # Select 'City' and 2023 (as integer) columns as per the provided structure
    df = df[['City', 2023]]
    df.columns = ['city', col_name]

    # Convert crime data to numeric, coercing errors to NaN
    df[col_name] = pd.to_numeric(df[col_name], errors='coerce')

    # clean city names (remove state part)
    df['city'] = df['city'].str.split('(').str[0].str.strip()

    # Drop rows where 'city' or the crime data is NaN
    df.dropna(subset=['city', col_name], inplace=True)

    return df

ipc = load_clean("ncrb_ipc_crimes.xlsx", "ipc")
violent = load_clean("ncrb_violent_crimes.xlsx", "violent")
women = load_clean("ncrb_women_crimes.xlsx", "women")


# merge
df = ipc.merge(violent, on='city').merge(women, on='city')

# normalise
scaler = MinMaxScaler()
df[['ipc', 'violent', 'women']] = scaler.fit_transform(
    df[['ipc', 'violent', 'women']]
)

# crime score
df['crime_score'] = (
    0.25 * df['ipc'] +
    0.45 * df['violent'] +
    0.30 * df['women']
)


coords = []
scores = []

for _, row in df.iterrows():
    city = row['city']
    if city in city_coords:
        coords.append(city_coords[city])
        scores.append(row['crime_score'])

tree = KDTree(coords)

# get crime function
def get_crime(lat, lon):
    _, idx = tree.query([lat, lon])
    return float(scores[idx])

import warnings
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point
import osmnx as ox

warnings.filterwarnings("ignore", category=FutureWarning)

ox.settings.log_console = False
ox.settings.use_cache = True

# -------------------------------
# CONFIG
# -------------------------------
DIST_SMALL = 300
DIST_LARGE = 800

POI_TAGS = {
    "police": {"amenity": "police"},
    "hospital": {"amenity": ["hospital", "clinic"]},
    "food": {"amenity": ["restaurant", "cafe", "fast_food"]},
    "shop": {"shop": True},
}

HIGHWAY_ENCODING = {
    "footway": 0.9,
    "path": 0.85,
    "pedestrian": 0.85,
    "residential": 0.7,
    "living_street": 0.75,
    "service": 0.6,
    "tertiary": 0.5,
    "secondary": 0.4,
    "primary": 0.3,
    "trunk": 0.25,
    "motorway": 0.2,
    "unknown": 0.5
}

# -------------------------------
# CACHE PER CITY 🔥
# -------------------------------
city_data = {}

def preload_city(city):
    if city in city_data:
        return city_data[city]

    print(f"Loading {city}...")

    center = city_coords[city]

    DIST = 1200   # 🔥 CRITICAL FIX (was 3000)

    # -------------------------------
    # GRAPH
    # -------------------------------
    G = ox.graph_from_point(
        center,
        dist=DIST,
        network_type="all"
    )

    # -------------------------------
    # POIs
    # -------------------------------
    pois = {}
    sindex = {}

    for name, tags in POI_TAGS.items():
        print("Fetching:", name)   # 🔍 debug

        try:
            gdf = ox.features_from_point(
                center,
                tags=tags,
                dist=DIST   # 🔥 same reduced dist
            )

            gdf = gdf.to_crs(epsg=3857)
            gdf["geometry"] = gdf.geometry.centroid
            gdf = gdf.to_crs(epsg=4326)

            gdf = gdf[["geometry"]]

        except:
            gdf = gpd.GeoDataFrame(geometry=[], crs="EPSG:4326")

        pois[name] = gdf
        sindex[name] = gdf.sindex

    city_data[city] = (G, pois, sindex)
    return city_data[city]


# -------------------------------
# HELPER FUNCTIONS
# -------------------------------
def count_pois(lat, lng, layer, radius, pois, sindex):
    gdf = pois[layer]
    if gdf.empty:
        return 0

    deg = radius / 111000
    point = Point(lng, lat)
    buffer = point.buffer(deg)

    idx = list(sindex[layer].query(buffer))
    return int(gdf.iloc[idx].intersects(buffer).sum())


def get_highway_score(lat, lng, G):
    try:
        u, v, k = ox.distance.nearest_edges(G, lng, lat)
        data = G[u][v][k]
        highway = data.get("highway", "unknown")

        if isinstance(highway, list):
            highway = highway[0]

        return HIGHWAY_ENCODING.get(highway, 0.5)

    except:
        return 0.5


# -------------------------------
# MAIN FUNCTION 🔥
# -------------------------------
def get_osmnx(city, lat, lng):
    G, pois, sindex = preload_city(city)

    return {
        "highway_type": get_highway_score(lat, lng, G),

        "shop_300m": count_pois(lat, lng, "shop", DIST_SMALL, pois, sindex),
        "shop_800m": count_pois(lat, lng, "shop", DIST_LARGE, pois, sindex),

        "food_300m": count_pois(lat, lng, "food", DIST_SMALL, pois, sindex),
        "food_800m": count_pois(lat, lng, "food", DIST_LARGE, pois, sindex),

        "police_800m": count_pois(lat, lng, "police", DIST_LARGE, pois, sindex),
        "hospital_800m": count_pois(lat, lng, "hospital", DIST_LARGE, pois, sindex),
    }

import pandas as pd
import random
from tqdm import tqdm

# -------------------------------
# TRAFFIC (OSM-based improved)
# -------------------------------
def get_traffic(osm):
    density = osm["shop_800m"] + osm["food_800m"]

    if density > 40:
        return round(random.uniform(1.3, 1.6), 2)
    elif density > 15:
        return round(random.uniform(1.1, 1.3), 2)
    else:
        return round(random.uniform(1.0, 1.1), 2)


# -------------------------------
# SAFETY SCORE (FIXED)
# -------------------------------
def compute_safety_score(light, crime, traffic, osm):
    """
    Higher score = safer
    Range: 0 to 1
    """

    # ✅ Safe normalization
    light_score = min(max(light, 0), 1)

    crime_score = 1 - min(max(crime, 0), 1)

    traffic_score = 1 - min(max((traffic - 1.0) / 0.6, 0), 1.0)

    highway_score = osm["highway_type"]

    police_score = min(osm["police_800m"] / 3, 1.0)
    hospital_score = min(osm["hospital_800m"] / 3, 1.0)

    density_score = min((osm["shop_300m"] + osm["food_300m"]) / 10, 1.0)

    # ✅ Balanced weights
    safety = (
        0.30 * crime_score +
        0.25 * light_score +
        0.15 * highway_score +
        0.10 * traffic_score +
        0.10 * police_score +
        0.05 * hospital_score +
        0.05 * density_score
    )

    return round(safety, 4)


# -------------------------------
# LABEL (NUMERIC - ML READY)
# -------------------------------
def assign_label(score):
    if score >= 0.60:
        return 2   # safe
    elif score >= 0.35:
        return 1   # moderate
    else:
        return 0   # unsafe


# -------------------------------
# MAIN PIPELINE
# -------------------------------
def build_dataset(input_csv, output_csv):
    base = pd.read_csv(input_csv)
    rows = []

    for _, row in tqdm(base.iterrows(), total=len(base), desc="Building dataset"):
        city = row['city']
        lat  = row['lat']
        lon  = row['lon']

        if city not in city_coords:
            print(f"Skipping unknown city: {city}")
            continue

        # -------------------------------
        # FEATURES
        # -------------------------------
        light   = light_model.get_light(lat, lon)
        crime   = get_crime(lat, lon)
        osm     = get_osmnx(city, lat, lon)
        traffic = get_traffic(osm)

        # -------------------------------
        # SAFETY
        # -------------------------------
        score = compute_safety_score(light, crime, traffic, osm)
        label = assign_label(score)

        rows.append({
            "city": city,
            "lat": lat,
            "lon": lon,

            "light_intensity": light,
            "crime_score": crime,
            "traffic_ratio": traffic,

            "shop_300m": osm["shop_300m"],
            "shop_800m": osm["shop_800m"],
            "food_300m": osm["food_300m"],
            "food_800m": osm["food_800m"],

            "police_800m": osm["police_800m"],
            "hospital_800m": osm["hospital_800m"],

            "highway_type": osm["highway_type"],

            "safety_score": score,
            "safety_label": label
        })

    final_df = pd.DataFrame(rows)
    final_df.to_csv(output_csv, index=False)

    print(f"\n✅ Done! Saved {len(final_df)} rows to {output_csv}")
    return final_df


# -------------------------------
# RUN
# -------------------------------
random.seed(42)
df = build_dataset("city_lat_lon.csv", "SafeRoute_dataset.csv")
print(df.head())