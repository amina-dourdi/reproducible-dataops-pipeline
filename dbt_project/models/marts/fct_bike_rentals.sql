-- Provide a shared starting point for rental analysis.
-- Keep one row per recorded date and hour, without aggregating rentals.

select
    record_id,
    rental_date,
    rental_hour,
    day_of_week,
    season_code,
    weather_code,
    is_holiday,
    is_working_day,
    day_type,
    casual_rentals,
    registered_rentals,
    total_rentals
from {{ ref('int_bike_rentals') }}