select
    cast(instant as integer) as record_id,
    cast(dteday as date) as rental_date,
    cast(hr as integer) as rental_hour,
    cast(weekday as integer) as day_of_week,
    cast(season as integer) as season_code,
    cast(weathersit as integer) as weather_code,
    cast(holiday as boolean) as is_holiday,
    cast(workingday as boolean) as is_working_day,
    cast(casual as integer) as casual_rentals,
    cast(registered as integer) as registered_rentals,
    cast(cnt as integer) as total_rentals
from {{ source('raw', 'raw_bike_hour') }}