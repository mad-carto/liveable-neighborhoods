{{ config(materialized='view') }}


select
* except (local_datetime, city)
, split(timezone, '/')[offset(1)] as city
, datetime(timestamp_micros(cast(local_datetime/1000 as int64))) as local_datetime
from
{{ source('liveable_NH_raw_data', 'weather') }}
