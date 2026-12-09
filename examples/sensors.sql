CREATE TABLE sensors (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    temperature_c double precision NOT NULL,
    vibration_mm_s double precision NOT NULL,
    pressure_bar double precision NOT NULL
);
INSERT INTO sensors (temperature_c, vibration_mm_s, pressure_bar)
SELECT 52 + i % 23, round((2.1 + (i % 19) * 0.13)::numeric, 2),
       round((4.0 + (i % 11) * 0.09)::numeric, 2)
FROM generate_series(1, 150) AS t(i);
