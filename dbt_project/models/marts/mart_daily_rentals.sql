-- Question: How do total bike rentals change from day to day?
-- This model aggregates hourly records into one row per calendar date.
-- recorded_hours shows how many hourly records contribute to each daily total.

select
    rental_date,
    day_of_week,
    day_type,
    sum(casual_rentals) as daily_casual_rentals,
    sum(registered_rentals) as daily_registered_rentals,
    sum(total_rentals) as daily_total_rentals,
    count(*) as recorded_hours
from {{ ref('fct_bike_rentals') }}
group by
    rental_date,
    day_of_week,
    day_type