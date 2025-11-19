from pystac_client import Client

STAC_ENDPOINT = "https://services.terrascope.be/stac/"
COLLECTIONS = {
    2020: "urn:eop:VITO:ESA_WorldCover_10m_2020_AWS_V1",
    2021: "urn:eop:VITO:ESA_WorldCover_10m_2021_AWS_V2",
}


def query_worldcover_items(city_geom, year=2021, debug=False):
    """
    Query Terrascope STAC for ESA WorldCover tiles intersecting the city geometry.

    Uses the modern pystac-client .item_collection() method (instead of deprecated get_all_items()).

    Args:
        city_geom (shapely.Geometry)
        year (int): WorldCover year (2020 or 2021)
        debug (bool): if True, prints details about returned items

    Returns:
        List[pystac.Item]
    """

    if year not in COLLECTIONS:
        raise ValueError(f"Unsupported WorldCover year {year}. Choose 2020 or 2021.")

    # Convert geometry to bbox
    minx, miny, maxx, maxy = city_geom.bounds

    client = Client.open(STAC_ENDPOINT)

    search = client.search(
        collections=[COLLECTIONS[year]],
        bbox=[minx, miny, maxx, maxy],
    )

    # Modern way: returns a pystac.ItemCollection
    item_collection = search.item_collection()

    if item_collection is None or len(item_collection.items) == 0:
        print(f"⚠️ No WorldCover tiles found for bbox {city_geom.bounds}")
        return []

    items = item_collection.items

    if debug:
        print(f"🔎 Found {len(items)} tiles for {year}")
        for it in items:
            print(f"  • {it.id} → assets: {list(it.assets.keys())}")

    return items
