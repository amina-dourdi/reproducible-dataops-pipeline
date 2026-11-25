-- Question: Which day of the week has the highest average daily rental count?
-- First, sum the recorded hourly rentals for each date.
-- If some hours are missing, the daily total only covers the recorded hours.
with daily_totals as (
    select
        rental_date,
        day_of_week,
        sum(total_rentals) as daily_rentals
    from {{ ref('fct_bike_rentals') }}
    group by rental_date, day_of_week
)

-- Then average the daily totals by weekday, not the individual hourly counts.
-- Count the recorded dates used in each average.
select
    day_of_week,
    avg(daily_rentals) as avg_daily_rentals,
    count(*) as recorded_days
from daily_totals
group by day_of_week