-- Question: Which hours of the day have the highest and lowest average rental counts?
-- Combine observations from the same hour across all recorded dates.
-- Count the observations used in each average. Missing hours are not treated as zero.

select
    rental_hour,
    avg(total_rentals) as avg_rentals,
    count(*) as recorded_hours
from {{ ref('fct_bike_rentals') }}
group by rental_hour