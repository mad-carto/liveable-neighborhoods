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

# AIRFLOW_HOME = os.getenv("AIRFLOW_HOME")

# Google Cloud variables
project_id = "liveable-neighbourhoods"
dataset = "mon_dataset" #To update
bucket_name_ingestion = "liveable-nh-data-ingestion"
bucket_name_geoprocessing = "" #To update
city = "Berlin"
path_openmeteo = f"Open_meteo/Historical_weather/{city}/"
path_geoprocessing = "to_define" #To update

#Docker tag
image_tag_ingestion = Variable.get("INGESTION_IMAGE_TAG")
image_tag_geoprocessing = Variable.get("GEOPROCESSING_IMAGE_TAG")

'''
def check_gcs_files(**context):
    hook = GCSHook()
    bucket = "nom-de-ton-bucket"
    prefix = "chemin/vers/parquet/"
    today = context["ds"]  # date d’exécution AAAA-MM-JJ

    files = hook.list(bucket_name=bucket, prefix=prefix)

    recent = [
        f for f in files
        if today in f  # si ton script met la date dans le nom du fichier
    ]

    if not recent:
        raise ValueError("Aucun fichier du jour trouvé dans GCS.")
'''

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

    #Image path to update if necessary
    ingestion_OpenMeteo = DockerOperator(
        task_id="ingestion_OpenMeteo",
        image=f"europe-west1-docker.pkg.dev/{project_id}/airflow-repository/data-ingestion:{image_tag_ingestion}",
        command="python /app/open_meteo.py",
        auto_remove=True,
        force_pull=True
    )
    #Image path to update if necessary
    ingestion_OpenAQ = DockerOperator(
        task_id="ingestion_OpenAQ",
        image=f"europe-west1-docker.pkg.dev/{project_id}/airflow-repository/data-ingestion:{image_tag_ingestion}",
        command="python /app/OpenAQBbox.py",
        auto_remove=True,
        force_pull=True
    )
    #Image path to update if necessary
    ingestion_Geoprocessing = DockerOperator(
        task_id="ingestion_Geoprocessing",
        image=f"europe-west1-docker.pkg.dev/{project_id}/airflow-repository/geoprocessing:{image_tag_geoprocessing}",
        command="python /app/geoprocessing.py",
        auto_remove=True,
        force_pull=True
    )

#    check_task = PythonOperator(
#       task_id="check_gcs_files",
#       python_callable=check_gcs_files,
#    )


    # List Weather parquet files
    list_files_weather = PythonOperator(
        task_id="list_files_weather",
        python_callable=list_parquet_files,
        op_kwargs={"bucket_name": bucket_name_ingestion, "path": path_openmeteo}
    )

    # Load Weather parquet files to BigQuery
    load_weather = PythonOperator(
        task_id="load_weather_to_bq",
        python_callable=load_files_to_bq,
        op_kwargs={
            "bucket_name": bucket_name_ingestion,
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
        op_kwargs={"bucket_name": bucket_name_geoprocessing, "path": path_geoprocessing}
    )

    # Load AirQuality parquet files to BigQuery
    load_air = PythonOperator(
        task_id="load_airquality_to_bq",
        python_callable=load_files_to_bq,
        op_kwargs={
            "bucket_name": bucket_name_geoprocessing,
            "project_id": project_id,
            "dataset": dataset,
            "table_name": "air_quality",
            "list_task_id": "list_files_airquality"
        }
    )

    # dbt directory to update
#    dbt_run_stagging_task=DockerOperator(
#        task_id="dbt_stagging",
#        image="gcr.io/ton-projet/ton-image:latest",
#        command="dbt run --project-dir /app/dbt_stagging",
#    )
    # dbt directory to update
#    dbt_run_intermediate_task=DockerOperator(
#        task_id="dbt_stagging",
#        image="gcr.io/ton-projet/ton-image:latest",
#        command="dbt run --project-dir /app/dbt_stagging",
#    )
    # dbt directory to update
#    dbt_run_mart_task=DockerOperator(
#        task_id="dbt_stagging",
#        image="gcr.io/ton-projet/ton-image:latest",
#        command="dbt run --project-dir /app/dbt_stagging",
#    )

# Branch 1 : Weather
#weather_branch = ingestion_OpenMeteo >> list_files_weather >> load_weather

# Branch 2 : AirQuality
#air_branch = ingestion_OpenAQ >> ingestion_Geoprocessing >> list_files_air >> load_air

# dbt tasks
#post_tasks = [dbt_run_stagging_task, dbt_run_intermediate_task, dbt_run_mart_task]
#[weather_branch, air_branch] >> post_tasks
# Global execution

[ingestion_OpenMeteo, ingestion_OpenAQ] >> ingestion_Geoprocessing >> [list_files_air, list_files_weather] >> [load_air, load_weather]
