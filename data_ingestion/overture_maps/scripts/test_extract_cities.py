import geopandas as gpd
from overture_ingestion.config import CITIES_PARQUET, LOCAL_OUTPUT
from overture_ingestion.duckdb_init import init_duckdb
from overture_ingestion.query_city import query_land_cover_for_city


def main():
    gdf = gpd.read_parquet(CITIES_PARQUET)
    test = gdf.iloc[:5]

    con = init_duckdb()

    for _, row in test.iterrows():
        city = row["city"]
        geom = row["geometry"]
        print(f"🚀 Extracting for {city}")

        gdf_out = query_land_cover_for_city(con, city, geom)

        out_path = LOCAL_OUTPUT / f"{city.lower().replace(' ', '_')}_landcover.parquet"
        gdf_out.to_parquet(out_path)

        print(f"💾 Saved locally → {out_path}\n")


if __name__ == "__main__":
    main()
