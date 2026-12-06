# Changelog

All notable changes to this project are listed here. Version headings start
at the first release.

## [Unreleased]

### Added
- Demand slide: a native clustered column chart of manufacturers' new orders
  (AMTMNO) for 12 quarters in $bn with the reported quarter in the accent
  colour, a prior/current quarter table with QoQ and YoY percent, the orders
  finding as headline and speaker notes. The deck now has three slides.
- The verifier checks each chart's type and which point is in the accent
  colour, and compares column values read from the chart XML with DuckDB.
