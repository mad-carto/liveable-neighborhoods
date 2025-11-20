from google.cloud import bigquery

client = bigquery.Client()

def run_query(query: str, params=None):
    """
    Execute a SQL query on BigQuery and return a pandas DataFrame.
    Supports optional query parameters.
    """
    job_config = bigquery.QueryJobConfig(
        query_parameters=params or []
    )
    job = client.query(query, job_config=job_config)
    return job.to_dataframe()


def load_sql(path: str) -> str:
    """Load a SQL file from disk and return its contents as a string."""
    with open(path, "r") as f:
        return f.read()
