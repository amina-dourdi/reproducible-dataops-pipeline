
select
    cast(instant as integer) as record_id,
    cast(dteday as date) as rental_date,
    cast(hr as integer) as rental_hour,
    cast(casual as integer) as casual_rentals,
    cast(registered as integer) as registered_rentals,
    cast(cnt as integer) as total_rentals
from {{ source('raw', 'raw_bike_hour') }}