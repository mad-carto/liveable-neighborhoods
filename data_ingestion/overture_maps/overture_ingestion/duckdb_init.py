import duckdb

def init_duckdb():
    con = duckdb.connect()

    con.execute("INSTALL httpfs; LOAD httpfs;")
    con.execute("INSTALL spatial; LOAD spatial;")

    # Required for Overture S3
    con.execute("SET s3_region='us-west-2';")
    con.execute("SET s3_use_ssl=true;")
    con.execute("SET s3_url_style='path';")

    # Performance
    con.execute("SET threads TO 8;")

    return con
