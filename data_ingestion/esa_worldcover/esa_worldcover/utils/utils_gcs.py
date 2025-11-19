from google.cloud import storage
from esa_worldcover.config import SERVICE_ACCOUNT_JSON, GCS_OUTPUT_BUCKET


def get_client():
    return storage.Client.from_service_account_json(SERVICE_ACCOUNT_JSON)


def upload_file(local_path, remote_path):
    client = get_client()
    bucket = client.bucket(GCS_OUTPUT_BUCKET)
    blob = bucket.blob(remote_path)
    blob.upload_from_filename(str(local_path))
    print(f"Uploaded to gs://{GCS_OUTPUT_BUCKET}/{remote_path}")
