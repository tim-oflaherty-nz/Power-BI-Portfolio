# Electricity: New Zealand wholesale prices and generation

A Power BI report on what New Zealand wholesale electricity cost, where, and what was generating at the time, from January 2020 to December 2026. It holds about 30 million half-hourly prices and 10 million half-hourly generation records.

## Pages

| Page | What it shows |
|---|---|
| Overview | Prices at three reference nodes, price by year, generation by fuel |
| High prices | Half-hours above a price you choose: when they happened, how long they lasted and what was running |
| Regional prices | Every price node against the national average, with a map drawn from grid coordinates |
| Generation mix | Fuel by quarter, year and time of day, and how prices fall as the renewable share rises |
| Definitions and notes | What each term means and what the data can't show |

## The data

The data is real and public. It comes from the [Electricity Authority](https://www.emi.ea.govt.nz):

- final energy prices by node and trading period
- generation by plant and trading period
- the network supply points table, for node locations

The raw files come to about 850 MB, too large for GitHub, so they are not in this repository. `Get-ElectricityData.ps1` downloads them.

Prices were worked out after the event until 31 October 2022 and in real time from 1 November 2022, so compare across that date with care. The Definitions and notes page lists the other limits.

## Open the report

You need Windows, [Power BI Desktop](https://www.microsoft.com/power-bi/desktop) and about 2 GB of free disk space.

1. Download or clone this repository.
2. In PowerShell, from this folder, run `powershell -ExecutionPolicy Bypass -File .\Get-ElectricityData.ps1`.
3. Open `electricity.pbip`.
4. Go to **Transform data > Edit parameters** and set `DataRoot` to the full path of this folder, ending with a backslash.
5. Select **Refresh**. The first refresh reads every file, so it takes a while.

## Update it

Run the download script again. It fetches only new or changed files. Then run `python build/build_reference.py .` to name any new nodes and plants, and refresh the report.

## How it is built

`build/build_electricity.py` writes the whole project: model, measures and pages. Each measure is also saved in the `DAX` folder.

- **Star schema:** prices and generation share Date and Time tables.
- **Daylight saving:** trading periods are converted to clock time, so the 46 and 50 period days line up with the rest.
- **Half Hours table:** one row per half-hour with the national average and reference prices, so that high-price measures don't scan 30 million rows.
- **Accessibility:** every chart, table, card and slicer has alt text, and the tab order follows the layout. The alt text says what each visual shows and leaves out figures, because they change with the slicers.

I chose the topic, scope and questions. An AI assistant wrote the scripts and did much of the build and analysis, working to my direction.

## Attribution

This work is based on data from [www.emi.ea.govt.nz](https://www.emi.ea.govt.nz) provided by the Electricity Authority (New Zealand), licensed for reuse under the [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/) licence.

I left the prices unchanged, converted generation from kWh to MWh, merged the fuel codes and placed 18 nodes in regions. The Electricity Authority has not endorsed this work.

## Licence

| What | Licence |
|---|---|
| Code: the scripts, DAX, Power Query and Power BI project files | [MIT](LICENSE) |
| Writing: the README files and the Word document | [CC BY 4.0](LICENSE-CONTENT.md) |
| Electricity Authority data, including the names, regions and coordinates in `Reference` | CC BY 4.0, from the Electricity Authority. Use the attribution above |

The Power BI base theme in the report's `StaticResources` folder is Microsoft's and isn't covered either.
