# Interview practice

Use these questions to explain the code from memory. Check the implementation after answering.

1. How do the source ID and external ID prevent duplicate listings? Why is an external ID alone insufficient?
2. Trace a salary change through the normalized hash, upsert, return flags and audit counts.
3. Why does an unchanged listing get a new last-seen time but keep its edit time?
4. What does PostgreSQL's xmax flag indicate in this upsert? Which integration tests exercise both outcomes?
5. What can the original JSON tell you that the normalized record cannot? Why prune it?
6. How do naive ISO dates and Unix timestamps become comparable? What goes wrong if you assume local time?
7. Why can a complete Remotive run deactivate a missing listing while a partial run cannot?
8. Which tags and URLs survive sanitization? Why clean the description again on the job page?
9. What does the cursor contain? Explain how two listings with identical publication times are ordered.
10. Why does the app have a different database role from the migration owner?
11. Why use GitHub Actions and a dedicated direct connection for a session-level advisory lock?
12. How do the database guard, transaction rollback and MockTransport protect tests?
13. Why store a generated search vector and index it with GIN?
14. What happens after a Remotive 503, a 404 or a timeout?
15. Why remove duplicate Arbeitnow slugs before the database statement?
16. How does a locked tracker row prevent two conflicting changes? What would you improve with two more weeks?
