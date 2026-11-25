-- Question 4: In which months did recorded rentals increase or decrease from 2011 to 2012?
-- Compare the same calendar month across both years.
with monthly_totals as (
    select
        extract(year from rental_date) rental_year,
        extract(month from rental_date) rental_month,
        sum(total_rentals) monthly_rentals,
        count(*) recorded_hours
    from {{ ref('fct_bike_rentals') }}
    group by 1, 2
)

select
    y2011.rental_month,
    y2011.monthly_rentals rentals_2011,
    y2012.monthly_rentals rentals_2012,
    y2012.monthly_rentals - y2011.monthly_rentals rental_change,
    y2011.recorded_hours recorded_hours_2011,
    y2012.recorded_hours recorded_hours_2012
from monthly_totals y2011
inner join monthly_totals y2012
    on y2011.rental_month = y2012.rental_month
where y2011.rental_year = 2011
    and y2012.rental_year = 2012