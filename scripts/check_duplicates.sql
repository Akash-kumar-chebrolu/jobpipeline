SELECT source_id, external_id, count(*) AS copies
FROM jobs
GROUP BY source_id, external_id
HAVING count(*) > 1
ORDER BY source_id, external_id;
