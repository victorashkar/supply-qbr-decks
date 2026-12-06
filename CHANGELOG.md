# Changelog

All notable changes to this project are listed here. Version headings start
at the first release.

## [Unreleased]

### Added
- Risks and watch list slide: four written rules (stock building while
  orders fall, inventory ratio up two quarters, freight down two quarters,
  GSCPI above +1.0) list each triggered item with the readings and
  thresholds that tripped it in a table, or "No rule triggered". The
  verifier re-reads each reading from DuckDB and re-tests its threshold. The
  deck now has six slides.
- Pressure slide: a native line chart of the New York Fed GSCPI for 12
  quarters with the reported quarter in the accent colour and the +1.0 and
  -1.0 thresholds drawn as dashed constant chart series, a prior/current
  quarter table with QoQ and YoY change in points, a count of quarters
  outside the band, and notes explaining standard deviations. The verifier
  checks every threshold point against the thresholds in findings.py. The
  deck now has five slides.
- Freight slide: a native line chart of the freight Transportation Services
  Index (TSIFRGHT) for 12 quarters with the reported quarter marked in the
  accent colour, a prior/current quarter table with QoQ and YoY percent, the
  freight finding (1 percent threshold) as headline and speaker notes. The
  deck now has four slides.
- Demand slide: a native clustered column chart of manufacturers' new orders
  (AMTMNO) for 12 quarters in $bn with the reported quarter in the accent
  colour, a prior/current quarter table with QoQ and YoY percent, the orders
  finding as headline and speaker notes. The deck now has three slides.
- The verifier checks each chart's type and which point is in the accent
  colour, and compares column values read from the chart XML with DuckDB.
