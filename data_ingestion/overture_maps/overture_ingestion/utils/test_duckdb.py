import duckdb

S3_PATH = "s3://overturemaps-us-west-2/release/2025-10-22.0/theme=base/type=land_cover/*.parquet"

def main():
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs;")
    con.execute("SET s3_region='us-west-2';")
    con.execute("SET s3_endpoint='s3.amazonaws.com';")

    print("📂 Fetching land_cover Parquet metadata…")

    df = con.execute(f"SELECT * FROM parquet_metadata('{S3_PATH}') LIMIT 1").df()

    print("\n=== Columns returned by parquet_metadata() ===")
    print(df.columns.tolist())

    print("\n=== First row ===")
    print(df.iloc[0])

    # deeply inspect "geo_types" column if present
    if "geo_types" in df.columns:
        print("\n=== geo_types ===")
        print(df["geo_types"][0])

    # inspect any nested metadata fields
    for col in df.columns:
        val = df[col].iloc[0]
        if isinstance(val, dict):
            print(f"\n=== Nested dictionary in column: {col} ===")
            for k in val.keys():
                print("  -", k)

if __name__ == "__main__":
    main()
