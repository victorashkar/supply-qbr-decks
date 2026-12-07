# Roadmap

The first session built the foundation on `main`: data fetch with checksums
and a committed extract, the DuckDB quarterly rollup, findings rules, the
slide master, two slides (executive summary and inventory), the verifier,
the CLI, a benchmark and CI. Everything below is planned as one pull request
per item, in this order.

## Slides (to reach the seven in docs/DESIGN.md)

1. Demand slide: native column chart of manufacturers' new orders (done).
2. Freight slide: Transportation Services Index (done).
3. Supply chain pressure slide: GSCPI with the +1.0 and -1.0 thresholds as
   native chart series (done).
4. Risks and watch list slide driven by written rules (done).
5. Method and sources slide built from `data/extract/provenance.json` (done).

## Data and pipeline

6. Move the quarterly SQL into a dbt-duckdb project with schema tests
   (not null, unique quarter, accepted ranges, three months per quarter)
   (done).
7. Byte-identical rebuilds of the same quarter (done).
8. Fetch quarterly history in one query per series; report the timing
   change from the benchmark (done).
9. Commit example decks for several past quarters (done).
10. Per-slide verify report with JSON output (done).
11. Check that text fits its region and shapes stay on the slide (done).
12. `fetch_data.py --check` to list newly released months and revisions
    (done).
13. Dockerfile that builds and verifies the decks (done).

## Presentation of the project

14. Real slide screenshots rendered with headless LibreOffice (done).
15. Results measured on the real data for the full seven-slide deck (done).
16. Updated architecture diagram (done).
17. CHANGELOG.md with version headings (done).
18. CI badge in the README (done).
19. "What I learned" and "Next steps" sections (done).
20. v1.0.0 release (done; notes in `docs/releases/v1.0.0.md`).
