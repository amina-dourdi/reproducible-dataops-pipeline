
-- Add a reusable day type for comparisons by weather and day type.
-- Public holidays take priority over weekends and working days.
-- Keep one row per recorded date and hour.
select
    *,
    case
        when is_holiday then 'public_holiday'
        when day_of_week in (0, 6) then 'weekend'
        when is_working_day then 'working_day'
        else 'unknown'
    end as day_type
from {{ ref('stg_bike_hour') }}