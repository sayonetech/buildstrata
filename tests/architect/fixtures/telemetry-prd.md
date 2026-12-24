# ColdChain Watch (PRD)

Refrigerated trucks carry vaccines and food. Each truck has a sensor box that posts temperature, door state and GPS.

## Scale
- 4,000 trucks at launch, growing to 15,000 in year 2. Each box posts a reading every 10 seconds over HTTPS (JSON, ~300 bytes). Boxes buffer offline and burst-upload up to 1 hour of readings when they reconnect.
- Fleet managers (about 800 users) watch a live map and get an alert within 30 seconds when a truck goes out of range (2-8 °C for vaccines).
- Drivers use a mobile app (Android and iOS) to acknowledge alerts and record actions; they work in areas with poor signal.

## Features
1. Ingest readings, store 13 months of raw data, downsample older data.
2. Live fleet map and per-truck temperature chart.
3. Rules engine: thresholds per cargo type, alert by push, SMS and email.
4. Compliance reports (PDF) per shipment for regulators, kept 5 years.
5. Customer API so large shippers can pull their shipment data.

## Constraints
- Markets: EU and UK. GDPR applies (driver location is personal data). Data must stay in the EU.
- Downtime: alerts must keep working; "no more than a few minutes a month".
- Customer insists on AWS.
