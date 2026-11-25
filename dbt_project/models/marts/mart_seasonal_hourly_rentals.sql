-- Question 5: Do peak rental hours vary by season?
-- Rank hours within each season and keep all tied peak hours.
with seasonal_hourly_averages as (
    select
        season_code,
        rental_hour,
        avg(total_rentals) as avg_rentals,
        count(*) as recorded_hours
    from {{ ref('fct_bike_rentals') }}
    group by season_code, rental_hour
),

ranked_hours as (
    select
        season_code,
        rental_hour,
        avg_rentals,
        recorded_hours,
        dense_rank() over (
            partition by season_code
            order by avg_rentals desc
        ) as peak_rank
    from seasonal_hourly_averages
)

select
    season_code,
    rental_hour as peak_hour,
    avg_rentals,
    recorded_hours
from ranked_hours
where peak_rank = 1