{# ESPN reuses team ids across sports, so every key carries its league. #}
{% macro league_key(id, league="'nba'") -%}
    {{ league }} || '-' || cast(cast({{ id }} as bigint) as varchar)
{%- endmacro %}

{# "Dončić Jr., Luka" and "Luka Doncic" both become "lukadoncic". #}
{% macro name_key(name) -%}
    regexp_replace(
        regexp_replace(
            lower(strip_accents(
                case
                    when contains({{ name }}, ',')
                        then regexp_extract({{ name }}, '^(.*),([^,]*)$', 2) || ' ' || regexp_extract({{ name }}, '^(.*),([^,]*)$', 1)
                    else {{ name }}
                end
            )),
            '[ ,]+(jr|sr|ii|iii|iv|v)[.]?([ ,]|$)', ' ', 'g'
        ),
        '[^a-z]', '', 'g'
    )
{%- endmacro %}
