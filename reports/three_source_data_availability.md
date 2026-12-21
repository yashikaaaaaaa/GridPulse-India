# Three-source electricity data availability

Assessment date: 2026-12-21

This report distinguishes what the official source publishes from what is
currently present in the GridPulse repository. No missing daily, weekly, or
annual observations are synthesized here. A source's website may offer older
reports than the local database contains.

## Availability labels

- **AVAILABLE**: the source currently publishes the dataset and an official
  report or download is visible.
- **NOT AVAILABLE**: this frequency is not offered for the specific metric or
  is not in the repository's verified data.
- **GRIDPULSE-CALCULATED**: a value derived by GridPulse from source records,
  not a source-published record.
- **ACCESS RESTRICTED / NOT DOCUMENTED**: public pages show the information,
  but a supported public API or historical download was not established.

## Source frequency matrix

| Source / dataset | Metric and original unit | Published frequency | Verified reporting range in this repository | Original format / URL | Historical access / API | Data status |
|---|---|---|---|---|---|---|
| CEA Power Supply Position - Energy | Energy requirement, supplied and not supplied (MU); shortage (%) | Monthly | 2026-10 only; 42 rows in `cea_energy` | PDF; [CEA energy reports](https://cea.nic.in/reports/dashboardView?headingId=107&lang=en&subHeadingId=1003&subSubHeadingId=10010&title=Power+Supply+Position+-+Energy) | CEA page lists monthly reports and links to PDFs. No API for this report was verified. | Monthly **AVAILABLE**; daily and weekly **NOT AVAILABLE** for this monthly product; only 2026-10 is locally processed. |
| CEA Power Supply Position - Peak | Peak demand, peak met and unmet (MW); shortage (%) | Monthly | 2026-10 only; 42 rows in `cea_peak` | PDF; [CEA peak reports](https://cea.nic.in/reports/dashboardView?headingId=107&lang=en&subHeadingId=1003&subSubHeadingId=10011&title=Power+Supply+Position+-+Peak) | CEA page lists monthly reports and links to PDFs. No API for this report was verified. | Monthly **AVAILABLE**; daily and weekly **NOT AVAILABLE** for this monthly product; only 2026-10 is locally processed. |
| CEA annual reports | Annual electricity statistics may appear in separate reports, but no annual table or compatible annual file was verified in this repository during this assessment. | Annual publication varies by report | No annual period in the processed database | [CEA](https://cea.nic.in/) | Dataset-specific annual download/API availability requires separate verification before ingestion. | **NOT AVAILABLE** in the verified GridPulse database; do not aggregate monthly data into an annual source record. |
| NPP daily generation detail | Region/state/sector/type/station/unit generation and status (MU, MW, source-defined fields) | Daily | `npp_daily_generation_stations`: 2026-12-17 (532 rows); `npp_daily_generation_units`: 2026-12-17 (679); `npp_daily_generation_aggregates`: 2026-12-17 (244) | XLS/PDF; [NPP published reports](https://npp.gov.in/publishedReports), with date-filtered archive linked from that page | Public published-report downloads and an archive date filter are visible. No structured API was verified. | Daily **AVAILABLE**. These tables contain only 2026-12-17 in the current DuckDB. |
| NPP daily fuel generation | Fuel/category generation, daily program and actual values (MU) | Daily | DuckDB: 2026-12-17 (11 rows). Processed history CSV: 2026-09-18–2026-12-16, 90 distinct dates and 990 rows. | XLS/PDF; [NPP published reports](https://npp.gov.in/publishedReports) | Public XLS/PDF links and archive date filter are visible. No structured API was verified. | Daily **AVAILABLE**. History CSV is a processed GridPulse output built from source reports; it must not be mistaken for a second official source dataset. |
| NPP monthly generation actual | Monthly actual generation and plant details (source-defined GWh and percentages) | Monthly | `npp_generation`: NOV-2026 (1,035 rows) | XLS/PDF; [NPP published reports](https://npp.gov.in/publishedReports) | Monthly Actual and Tentative reports and downloads are visible. No structured API was verified. | Monthly **AVAILABLE**; actual and tentative reports must remain distinct. |
| NPP annual generation | No annual generation table or annual generation report was verified in the reviewed published-report listing or local database. | Not established for the metrics above | No annual period in processed DB | [NPP published reports](https://npp.gov.in/publishedReports) | Annual data availability is unverified; portal support for selecting dates does not itself prove annual reports exist. | **NOT AVAILABLE / UNVERIFIED**. |
| Vidyut PRAVAH national dashboard | Current and previous-day demand met (MW), previous-day peak/energy shortage (MW/MU and %), exchange price (₹/unit) and current time-block details | Current time block and previous day | No Vidyut PRAVAH records or table in the GridPulse database | HTML dashboard; [Vidyut PRAVAH](https://vidyutpravah.in/) | Public page is accessible. No documented public API or historical bulk download was verified. | Current/previous-day display **AVAILABLE** on the website; programmatic historical ingestion **ACCESS RESTRICTED / NOT DOCUMENTED**. |
| Vidyut PRAVAH state pages | State demand met (MW), exchange purchases and price, previous-day energy/peak shortage (source notes state-reported shortages) | Current time block and previous day | No Vidyut PRAVAH records or table in the GridPulse database | HTML state pages, e.g. [Karnataka](https://vidyutpravah.in/state-data/karnataka) | Public page is accessible. No documented public API or historical bulk download was verified. | Current/previous-day display **AVAILABLE**; weekly/monthly/yearly series **NOT AVAILABLE** as a verified downloadable series. |

## Frequency and calculation rules

| Frequency | CEA energy/peak position | NPP generation | Vidyut PRAVAH |
|---|---|---|---|
| Daily | **NOT AVAILABLE** for the monthly Power Supply Position products. Do not spread monthly values over days. | **AVAILABLE** from daily reports. Locally, station/unit/aggregate DuckDB tables cover only 2026-12-17; the separate daily-fuel history CSV has 90 dates from 2026-09-18 to 2026-12-16. | Current time-block and previous-day summary is displayed on public pages; no verified historical API/download. |
| Weekly | **NOT AVAILABLE** as a source frequency. | Not published as a weekly report in the inspected portal. A GridPulse-calculated weekly fuel total could be shown only for seven consecutive observed daily reports with the same metric and compatible units. Peak quantities must use a maximum, not a sum. | **NOT AVAILABLE** as a verified series. |
| Monthly | **AVAILABLE**, monthly reports; local data is 2026-10. | **AVAILABLE**, including Monthly Actual and Monthly Tentative; local monthly actual data is NOV-2026. | **NOT AVAILABLE** as a verified historical time series. A dashboard's rolling or comparative summary is not a monthly source record. |
| Yearly | Separate annual publications may exist, but annual records were not validated for these exact metrics. | Annual availability for the stated report metrics was not established; no local annual table. | **NOT AVAILABLE** as a verified historical time series. |

The local database currently has eight user tables and 2,627 rows across
`cea_energy` (42), `cea_peak` (42), `cea_power_supply` (42),
`npp_daily_fuel_generation` (11), `npp_daily_generation_aggregates` (244),
`npp_daily_generation_stations` (532), `npp_daily_generation_units` (679), and
`npp_generation` (1,035). This total counts records in separate tables, not
unique observations across sources.

No demand-versus-supply total should add generation to energy supplied.
MW is power, while MU/GWh are energy; they are not interchangeable. CEA,
NPP and Vidyut PRAVAH values may differ in definitions, reporting windows,
provenance and units, so comparisons must retain source labels and must not
merge unlike metrics.

## Weather-impact ML data feasibility

The repository contains no verified historical weather-observation dataset or
weather-impact model. The checked January 2024 generation workbook is a
monthly/cumulative generation report, not a daily demand series aligned to
weather observations by date and region. Therefore no weather-impact model was
trained or scored, and no causal relationship is claimed.

WeatherAPI.com documentation and pricing were checked on 2026-12-21:

- The Free plan includes current conditions, up to a three-day forecast, and
  only the past day of weather history.
- Starter includes seven days of history; Pro+ includes up to one year; the
  Business plan lists historical data since 2010. The Enterprise plan includes
  historical bulk export.
- Consequently, the Free plan cannot supply the long aligned history needed
  to train and evaluate a historical electricity/weather model.
- Live WeatherAPI requests require `WEATHERAPI_KEY`. This environment did not
  have a configured key during provider testing; only mocked WeatherAPI
  responses were validated.

References: [WeatherAPI documentation](https://www.weatherapi.com/docs/),
[History API](https://www.weatherapi.com/docs/history-api/), and
[plan limits](https://www.weatherapi.com/pricing).

## Ingestion and provenance in the current repository

- CEA ingestion and PDF parsing are implemented in `connectors/cea_client.py`
  and `execution/parse_cea_reports.py`.
- NPP published report discovery and retrieval are implemented in
  `connectors/npp_client.py`; daily and monthly processing is in
  `execution/process_npp_daily_generation.py`,
  `execution/process_npp_daily_fuel.py`, and
  `execution/process_npp_generation.py`.
- CEA and NPP ingestion catalogues record publisher, source page/download URL,
  reporting period/date, retrieval timestamp and file hash for the locally
  processed reports.
- Vidyut PRAVAH currently has no ingestion connector or DuckDB table. This
  assessment intentionally does not scrape undocumented/private endpoints or
  convert the live HTML display into a claimed historical data feed.
- A follow-up check on 2026-12-21 found that the public ICED API root
  (`https://icedapi.niti.gov.in/`) returned a version/status JSON document
  (`v1.0.0`) through the web reader, but did not disclose a data endpoint,
  authentication scheme, parameters, or response schema. The conventional
  public documentation paths `/swagger/v1/swagger.json`,
  `/swagger/index.html`, `/openapi.json`, and `/docs` returned 404.
- Direct requests from this application environment to the Vidyut national and
  Karnataka pages timed out; a direct request to the ICED API root failed TLS
  certificate verification. These are environment-specific access failures,
  not proof that the services are universally unavailable. The web reader can
  render the Vidyut public page, but that does not verify a supported API or
  historical data access method.
- The task cites the 2021 NITI Aayog report titled *Development of Enhanced
  Energy Data Portal for India* as documenting historical Vidyut API access.
  The linked PDF returned HTTP 403 during this verification, so its specific
  endpoint details could not be independently inspected. Historical access
  does not establish a currently working endpoint or current permissions; no
  endpoint or credential requirement was inferred.
- The account database is separate from the electricity DuckDB. No database
  migration or new source-table ingestion was performed for this assessment.

## References checked

- CEA monthly Energy and Peak report pages linked above.
- NPP [published reports](https://npp.gov.in/publishedReports) and its
  [daily-report archive date filter](https://npp.gov.in/dgrReports).
- Vidyut PRAVAH [dashboard](https://vidyutpravah.in/),
  [FAQ](https://vidyutpravah.in/FAQ), and public
  [Karnataka state page](https://vidyutpravah.in/state-data/karnataka).
- India Climate & Energy Dashboard [API root](https://icedapi.niti.gov.in/).
- NITI Aayog, *Development of Enhanced Energy Data Portal for India* (May
  2021), [official report
  PDF](https://www.niti.gov.in/sites/default/files/2023-03/Development%20of%20enhanced%20energy%20data%20portal%20for%20India.pdf).
