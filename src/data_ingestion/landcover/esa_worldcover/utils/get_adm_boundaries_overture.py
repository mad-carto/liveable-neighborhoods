import geopandas as gpd
import unidecode
from pathlib import Path

# ------------------------------------------------------------
# Load Overture file (one level above script)
# ------------------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent
OVERTURE_PATH = SCRIPT_DIR.parent / "overture_europe_divisions.parquet"

print(f"📂 Loading file: {OVERTURE_PATH}")
df = gpd.read_parquet(OVERTURE_PATH)

# ------------------------------------------------------------
# These are the subtypes that capitals may appear under
# ------------------------------------------------------------
VALID_SUBTYPES = ["locality", "localadmin", "region", "county", "city"]
VALID_CLASSES = ["land"]

df = df[df["subtype"].isin(VALID_SUBTYPES)]
df = df[df["class"].isin(VALID_CLASSES)]

# ------------------------------------------------------------
# Extract primary name from Overture structure
# ------------------------------------------------------------

def get_primary(d):
    if isinstance(d, dict):
        return d.get("primary")
    return None

df["primary_name"] = df["names"].apply(get_primary)
df["primary_norm"] = df["primary_name"].apply(
    lambda x: unidecode.unidecode(x).lower().strip() if isinstance(x, str) else None
)

# ------------------------------------------------------------
# Capital names + variants + country codes
# ------------------------------------------------------------

CAPITALS = {
    "Amsterdam": ["Amsterdam"],
    "Andorra la Vella": ["Andorra la Vella"],
    "Athens": ["Δήμος Αθηναίων","Αθήνα", "Athína", "Athens"],
    "Belgrade": ["Београд", "Beograd", "Belgrade"],
    "Berlin": ["Berlin"],
    "Bern": ["Bern", "Berne"],
    "Bratislava": ["Bratislava"],
    "Brussels": ["Brussel-Hoofdstad - Bruxelles-Capitale","Bruxelles", "Brussel", "Brussels"],
    "Bucharest": ["București", "Bucharest"],
    "Budapest": ["Budapest"],
    "Chisinau": ["Chișinău", "Chisinau"],
    "Copenhagen": ["Københavns Kommune","København", "Copenhagen"],
    "Dublin": ["Baile Átha Cliath", "Dublin"],
    "Helsinki": ["Helsinki", "Helsingfors"],
    "Kyiv": ["Київ", "Kyiv"],
    "Lisbon": ["Lisboa", "Lisbon"],
    "Ljubljana": ["Ljubljana"],
    "London": ["London"],
    "Luxembourg": ["Lëtzebuerg", "Luxembourg"],
    "Madrid": ["Madrid"],
    "Monaco": ["Monaco"],
    "Nicosia": ["Λευκωσία", "Nicosia"],
    "Oslo": ["Oslo"],
    "Paris": ["Paris"],
    "Podgorica": ["Podgorica"],
    "Prague": ["Praha", "Prague"],
    "Reykjavik": ["Reykjavíkurborg","Reykjavík", "Reykjavik"],
    "Riga": ["Rīga", "Riga"],
    "Rome": ["Roma", "Rome"],
    "San Marino": ["Città di San Marino","San Marino"],
    "Sarajevo": ["Sarajevo"],
    "Skopje": ["Скопје", "Skopje"],
    "Sofia": ["София", "Sofia"],
    "Stockholm": ["Stockholms kommun","Stockholm"],
    "Tallinn": ["Tallinn"],
    "Tirana": ["Tiranë", "Tirana"],
    "Vaduz": ["Vaduz"],
    "Valletta": ["Valletta"],
    "Vienna": ["Wien", "Vienna"],
    "Vilnius": ["Vilnius"],
    "Warsaw": ["Warszawa", "Warsaw"],
    "Zagreb": ["Zagreb"],
}

COUNTRY_CODES = {
    "Amsterdam": "NL", "Andorra la Vella": "AD", "Athens": "GR", "Belgrade": "RS",
    "Berlin": "DE", "Bern": "CH", "Bratislava": "SK", "Brussels": "BE",
    "Bucharest": "RO", "Budapest": "HU", "Chisinau": "MD", "Copenhagen": "DK",
    "Dublin": "IE", "Helsinki": "FI", "Kyiv": "UA", "Lisbon": "PT",
    "Ljubljana": "SI", "London": "GB", "Luxembourg": "LU", "Madrid": "ES",
    "Monaco": "MC", "Nicosia": "CY", "Oslo": "NO", "Paris": "FR",
    "Podgorica": "ME", "Prague": "CZ", "Reykjavik": "IS", "Riga": "LV",
    "Rome": "IT", "San Marino": "SM", "Sarajevo": "BA", "Skopje": "MK",
    "Sofia": "BG", "Stockholm": "SE", "Tallinn": "EE", "Tirana": "AL",
    "Vaduz": "LI", "Valletta": "MT", "Vienna": "AT", "Vilnius": "LT",
    "Warsaw": "PL", "Zagreb": "HR",
}

# ------------------------------------------------------------
# MATCH LOOP
# ------------------------------------------------------------

rows = []
geoms = []

for city, variants in CAPITALS.items():
    country = COUNTRY_CODES[city]

    subset = df[df["country"] == country]

    found = None
    used_name = None

    for variant in variants:
        variant_norm = unidecode.unidecode(variant).lower().strip()

        match = subset[subset["primary_norm"] == variant_norm]

        if not match.empty:
            found = match.iloc[0]
            used_name = variant
            break

    if found is None:
        print(f"❌ No match for: {city}")
        continue

    print(f"✔ FOUND {city} as '{used_name}' (subtype: {found['subtype']})")

    rows.append({
        "city": city,
        "country_code": country,
        "matched_name": used_name,
        "subtype": found["subtype"]
    })
    geoms.append(found.geometry)

# ------------------------------------------------------------
# SAVE OUTPUT
# ------------------------------------------------------------

gdf = gpd.GeoDataFrame(rows, geometry=geoms, crs="EPSG:4326")
OUTPUT = SCRIPT_DIR / "admin_boudaries_european_capitals.parquet"
gdf.to_parquet(OUTPUT)

print(f"\n💾 Saved: {OUTPUT}")
print(gdf)
