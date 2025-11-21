{{ config(materialized='table') }}


select
* except (local_datetime)
, datetime(timestamp_micros(cast(local_datetime/1000 as int64))) as local_datetime
from
{{ source('liveable_NH_raw_data', 'air_quality') }}
