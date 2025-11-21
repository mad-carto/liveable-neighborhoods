{{ config(materialized='view') }}


select
*
from
{{ source('liveable_NH_raw_data', 'land_cover') }}
