-- Check rental counts in staging before any filtering can hide invalid rows.
-- Return rows with missing counts or a total that differs from casual + registered.
-- The dbt test passes only when this query returns no rows. 

select
    record_id,
    casual_rentals,
    registered_rentals,
    total_rentals
from {{ ref('stg_bike_hour') }}
where casual_rentals is null
   or registered_rentals is null
   or total_rentals is null
   or total_rentals <> casual_rentals + registered_rentals