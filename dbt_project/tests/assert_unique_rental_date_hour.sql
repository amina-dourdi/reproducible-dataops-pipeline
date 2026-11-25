-- Return date-hour pairs that appear more than once in staging.
select
    rental_date,
    rental_hour,
    count(*) as row_count
from {{ ref('stg_bike_hour') }}
group by rental_date, rental_hour
having count(*) > 1