import os
from datetime import datetime
from google.cloud import storage
from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.providers.docker.operators.docker import DockerOperator
# from airflow.providers.google.cloud.hooks.gcs import GCSHook
from airflow.operators.python import PythonOperator
from airflow.providers.google.cloud.operators.bigquery import BigQueryInsertJobOperator
from airflow.providers.google.cloud.transfers.gcs_to_bigquery import GCSToBigQueryOperator
from airflow.models import Variable


# Google Cloud variables
project_id = "liveable-neighbourhoods"
dataset = "liveable_NH_raw_data"
bucket_name = "liveable-nh-data-ingestion"
city = "Berlin"
path_openmeteo = f"Open_meteo/Historical_weather/{city}/"
path_geoprocessing = f"Geoprocessed/AQ/{city}/"

#Docker tag NOT WORKING
# image_tag_ingestion = Variable.get("INGESTION_IMAGE_TAG")
# image_tag_geoprocessing = Variable.get("GEOPROCESSING_IMAGE_TAG")


def list_parquet_files(bucket_name, path, **kwargs):
    """
    List all parquet files under a given path in a GCS bucket, including all subfolders.
    Returns a list of blob names.
    """
    client = storage.Client()
    bucket = client.bucket(bucket_name)
    blobs = bucket.list_blobs(prefix=path)
    parquet_files = [blob.name for blob in blobs if blob.name.endswith(".parquet")]
    kwargs['ti'].xcom_push(key='parquet_files', value=parquet_files)

# To load data from parquet files into BigQuery
def load_files_to_bq(bucket_name, project_id, dataset, table_name, list_task_id, **kwargs):
    """
    Load parquet files from list of files provided in list_files_task.
    """
    parquet_files = kwargs['ti'].xcom_pull(task_ids=list_task_id, key='parquet_files')
    for file in parquet_files:
        GCSToBigQueryOperator(
            task_id=f"load_{table_name}_{file.replace('/', '_').replace('.parquet','')}_to_bq",
            gcp_conn_id='google_cloud_connection',
            bucket=bucket_name,
            source_objects=[file],
            destination_project_dataset_table=f"{project_id}.{dataset}.{table_name}",
            source_format="PARQUET",
            write_disposition="WRITE_APPEND"
        ).execute(context=kwargs)

with DAG(
    "liveable-NH-DAG",
    start_date=datetime(2025, 6, 1),
    end_date=datetime(2025, 12, 31),
    schedule_interval='@monthly',
    catchup=False
) as dag:


    ingestion_OpenMeteo = DockerOperator(
        task_id="ingestion_OpenMeteo",
        image=f"europe-west1-docker.pkg.dev/{project_id}/airflow-repository/data_ingestion:latest",
        command="poetry run python /app/open_meteo.py",
        auto_remove='force',
        force_pull=True
    )

    ingestion_OpenAQ = DockerOperator(
        task_id="ingestion_OpenAQ",
        image=f"europe-west1-docker.pkg.dev/{project_id}/airflow-repository/data_ingestion:latest",
        command="poetry run python /app/OpenAQBbox.py",
        auto_remove='force',
        force_pull=True
    )

    ingestion_Geoprocessing = DockerOperator(
        task_id="ingestion_Geoprocessing",
        image=f"europe-west1-docker.pkg.dev/{project_id}/airflow-repository/geoprocessing:latest",
        command="poetry run python /app/AQ_geoprocessing.py",
        auto_remove='force',
        force_pull=True
    )

    # List Weather parquet files
    list_files_weather = PythonOperator(
        task_id="list_files_weather",
        python_callable=list_parquet_files,
        op_kwargs={"bucket_name": bucket_name, "path": path_openmeteo}
    )

    # Load Weather parquet files to BigQuery
    load_weather = PythonOperator(
        task_id="load_weather_to_bq",
        python_callable=load_files_to_bq,
        op_kwargs={
            "bucket_name": bucket_name,
            "project_id": project_id,
            "dataset": dataset,
            "table_name": "weather",
            "list_task_id": "list_files_weather"
        }
    )

    # List AirQuality parquet files
    list_files_air = PythonOperator(
        task_id="list_files_airquality",
        python_callable=list_parquet_files,
        op_kwargs={"bucket_name": bucket_name, "path": path_geoprocessing}
    )

    # Load AirQuality parquet files to BigQuery
    load_air = PythonOperator(
        task_id="load_airquality_to_bq",
        python_callable=load_files_to_bq,
        op_kwargs={
            "bucket_name": bucket_name,
            "project_id": project_id,
            "dataset": dataset,
            "table_name": "air_quality",
            "list_task_id": "list_files_airquality"
        }
    )


    dbt_run_task=DockerOperator(
        task_id="dbt_sta_int_mart",
        image="europe-west1-docker.pkg.dev/{project_id}/airflow-repository/dbt:latest",
        command="dbt run --project-dir /app/dbt_stagging",
    )



# Branch 1 : Weather
#weather_branch = ingestion_OpenMeteo >> list_files_weather >> load_weather

# Branch 2 : AirQuality
#air_branch = ingestion_OpenAQ >> ingestion_Geoprocessing >> list_files_air >> load_air

# dbt tasks
#post_tasks = [dbt_run_stagging_task, dbt_run_intermediate_task, dbt_run_mart_task]
#[weather_branch, air_branch] >> post_tasks
# Global execution

ingestion_OpenMeteo >> ingestion_OpenAQ >> ingestion_Geoprocessing >> list_files_air >> list_files_weather >> load_air >> load_weather >> dbt_run_task
