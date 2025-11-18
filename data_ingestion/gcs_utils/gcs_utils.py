from google.cloud import storage
import tempfile


# ---------------------------------------------------------------------
# GCS utils
# ---------------------------------------------------------------------

# Function to upload a file to a GCS bucket
def upload_to_gcs(file_path, bucket_name, blob_name):
    storage_client = storage.Client()
    bucket = storage_client.bucket(bucket_name)
    blob = bucket.blob(blob_name)
    blob.upload_from_filename(file_path)

# Function to delete a file from a GCS bucket
def delete_blob(bucket_name, blob_name):
    storage_client = storage.Client()
    bucket = storage_client.bucket(bucket_name)
    blob = bucket.blob(blob_name)
    blob.delete()

# Function to save Open Meteo df to parquet and upload to GCS bucket
def save_parquet_to_gcs(bucket:str, df, blob_name: str):

    with tempfile.NamedTemporaryFile(suffix=".parquet") as temp_file:
        temp_path = temp_file.name

        df.to_parquet(temp_path)

        # Try delete, then upload
        try:
            delete_blob(bucket, blob_name)
        except Exception:
            pass

        upload_to_gcs(temp_path, bucket, blob_name)

    print("Uploaded to GCS")
