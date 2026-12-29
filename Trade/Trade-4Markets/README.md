# Trade-4Markets: New Zealand imports and exports, four ASEAN markets

One Power BI report that combines New Zealand merchandise imports and exports with Singapore, Indonesia, Malaysia and Viet Nam, by month, product and country, from January 2015 to October 2026. It is intended to replace the separate Imports and Exports reports and adds trade balance, price and freight, seasonality and imports by end use.

It runs from the sample data in this repository and one small file that a script downloads for you. Every total covers the four markets, not all New Zealand trade. There is also an all-countries version, Trade-AllCountries, which isn't in this repository because its files are too large for GitHub. Both are built by the same script and share one model design.

## Pages

| Page | What it shows |
|---|---|
| Overview | A one-sentence finding, year to date exports, imports, balance and re-exports, monthly trend, top 10 chapters |
| Rankings | Top 10 export and import chapters in each year, and the five smallest chapters |
| Movers | Chapters with the biggest changes, change against size, years of growth in a row, and volatility |
| Products | Chapter to HS10 item with share and yearly change |
| Countries | Trade with each of the four markets |
| Balance | Trade balance by chapter and month, change over the selected period |
| Price and freight | Unit values, price and volume effects, CIF against VFD freight gap by chapter |
| Import use | Imports as capital, intermediate and consumption goods, using BEC, and fuel imports split into crude and refined oil |
| Seasonality | Each month's share of its year, seasonal index, peak months, October to December imports |
| Detail | HS10 lines by month and country |
| Definitions and notes | Definitions, scope and caveats |

The all-countries report adds Partners, Concentration and Sectors and hub pages, which need more than four markets to mean anything.

## Slicers

- **Period** (1, 2, 5 or 10 years) and **Window** (rolling 12 months or calendar years) set the dates used for rankings and changes. Calendar years leaves out the part year; the Overview year to date measures cover it.
- **Import basis** switches imports, balance and total trade between CIF and VFD. Exports are always FOB.
- **Min base** hides a percentage change when the comparison value is below the chosen amount.
- The report opens on 1 year, rolling 12 months, CIF and a $1 million minimum base, and the slicers show those choices.
- **Year** (Products and Countries) picks the years to add up. The change columns always compare the latest year chosen with the year before, and the table title says which. A part year is compared with the same months of the year before.

## Fuel

Fuel (HS chapter 27) went from 18% of imports from these four markets in 2021 to 53% in 2023. New Zealand's only oil refinery, Marsden Point, [stopped refining on 31 March 2022](https://www.mbie.govt.nz/building-and-energy/energy-and-natural-resources/energy-statistics-and-modelling/energy-publications-and-technical-papers/energy-in-new-zealand/energy-in-new-zealand-2023/oil). Since then the country has bought refined fuel, much of it from Singapore, instead of crude oil. World prices also moved over the period, so the refinery doesn't explain all of the change in value.

## Import use (BEC)

Imports only. The first six digits of each HS10 code are matched to the World Bank WITS concordance from HS to BEC, using the HS version in force: HS 2012 for 2015 and 2016, HS 2017 for 2017 to 2021, HS 2022 from 2022. BEC codes group as follows.

| Group | BEC codes |
|---|---|
| Capital goods | 41, 521 |
| Intermediate goods | 111, 121, 21, 22, 31, 32, 322, 42, 53 |
| Consumption goods | 112, 122, 51, 522, 61, 62, 63 |
| Other and unclassified | 7, 11, 12 and codes not in the concordance (for example chapter 98 and coins) |

Codes 11 and 12 are food and beverage parent codes with no stated use. Code 32 (processed fuels) is grouped with intermediate goods. These are my choices; change them in `BEC_ROWS` in the build script if you disagree.

## The data

Stats NZ overseas merchandise trade, filtered to the four markets with nothing else changed. Imports and exports are in `Imports/SampleData` and `Exports/SampleData`, with `HSC10.csv` (the current HS10 classification) beside the imports. `Get-Concordance.ps1` adds `BEC_Concordance.csv`, the three WITS concordances combined into one file. The latest months are provisional.

This work is based on/includes Stats NZ's data which are licensed by [Stats NZ](https://www.stats.govt.nz/) for reuse under the [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/) licence. The [Trade README](../README.md) has the full attribution and the licence for the code.

## Open it

1. Install [Power BI Desktop](https://www.microsoft.com/power-bi/desktop).
2. Clone this repository.
3. In PowerShell, from the `Trade` folder, run `powershell -ExecutionPolicy Bypass -File .\Get-Concordance.ps1`.
4. Open `Trade-4Markets/trade-4markets.pbip`.
5. Go to **Transform data > Edit parameters** and set `DataRoot` to the full path of the `Trade` folder, ending with a backslash.
6. Select **Refresh**.

## Rebuild it

The report and model are generated: `python build/build_trade.py <path to Trade folder>` writes both projects. Edit the script, not the project files, or the next build overwrites the change. Every measure is also saved as a `.dax` file under [DAX](DAX), grouped by display folder.
