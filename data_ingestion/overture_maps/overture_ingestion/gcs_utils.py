import tempfile
from google.cloud import storage
from google.oauth2 import service_account
import pyarrow as pa
import pyarrow.parquet as pq


def upload_geoparquet_to_gcs(gdf, bucket_name, blob_name, service_account_json=None):
    """
    Upload GeoParquet to a GCS bucket using an explicit service account JSON file.
    """

    if service_account_json:
        creds = service_account.Credentials.from_service_account_file(service_account_json)
        client = storage.Client(credentials=creds)
    else:
        # Fallback to ADC in case running on GCP
        client = storage.Client()

    bucket = client.bucket(bucket_name)
    blob = bucket.blob(blob_name)

    with tempfile.NamedTemporaryFile(suffix=".parquet") as tmp:
        table = pa.Table.from_pandas(gdf, preserve_index=False)
        pq.write_table(table, tmp.name)
        blob.upload_from_filename(tmp.name)

    print(f"⬆️ Uploaded → gs://{bucket_name}/{blob_name}")
