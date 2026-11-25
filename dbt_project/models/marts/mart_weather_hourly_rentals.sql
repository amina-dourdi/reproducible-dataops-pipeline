-- Question 6: Are average rentals lower in light rain or snow than in clear
-- or partly cloudy weather for the same hour and day type?
-- Compare only groups with observations in both weather categories.
with weather_averages as (
    select
        rental_hour,
        day_type,
        avg(case when weather_code = 1 then total_rentals end) as avg_clear,
        avg(case when weather_code = 3 then total_rentals end) as avg_light_rain_or_snow,
        count(case when weather_code = 1 then 1 end) as clear_observations,
        count(case when weather_code = 3 then 1 end) as light_rain_or_snow_observations
    from {{ ref('fct_bike_rentals') }}
    where weather_code in (1, 3)
        and day_type in ('working_day', 'weekend', 'public_holiday')
    group by rental_hour, day_type
)

select
    rental_hour,
    day_type,
    avg_clear,
    avg_light_rain_or_snow,
    avg_light_rain_or_snow - avg_clear as avg_rental_difference,
    clear_observations,
    light_rain_or_snow_observations
from weather_averages
where clear_observations > 0
    and light_rain_or_snow_observations > 0