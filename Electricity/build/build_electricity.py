"""Build the Electricity Power BI project (NZ wholesale prices and generation).

Usage:  python3 build_electricity.py <Electricity folder> [--win-root C:\\path\\to\\Electricity]

Writes electricity.pbip with its Report and SemanticModel folders, and one .dax file per measure.
A rebuild overwrites the report and model files, so make lasting changes here, not in Desktop.
Run build_reference.py first if new data has been downloaded.
"""
import json, os, re, shutil, sys, textwrap, uuid

ROOT = sys.argv[1]
WIN_ROOT = r"C:\Users\Tim\source\repos\Power-BI-Portfolio\Electricity"
if "--win-root" in sys.argv:
    WIN_ROOT = sys.argv[sys.argv.index("--win-root") + 1]
SLUG = "electricity"
NS = uuid.UUID("8c0b5a52-3d5e-4d0a-9b1f-6e2f7a90c411")


def lt(name):
    return str(uuid.uuid5(NS, name))


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def jwrite(path, obj):
    write(path, json.dumps(obj, indent=2) + "\n")


def qn(name):
    return name if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", name) else "'%s'" % name


# =====================================================================
# MEASURES
# =====================================================================
MEASURES = []  # (name, expr, fmt, folder, desc)

def M(name, expr, fmt=None, folder="Value", desc=None):
    assert name not in [m[0] for m in MEASURES], name
    MEASURES.append((name, textwrap.dedent(expr).strip("\n"), fmt, folder, desc))


MONEY = r"\$#,0.00;-\$#,0.00;\$0.00"
PCT = "0.0%"
CHG = "+0.0%;-0.0%;0.0%"
INT = "#,0"
GWH = "#,0"

# ---- info ----
M("Latest Price Date", "CALCULATE ( MAX ( Prices[Date] ), REMOVEFILTERS () )", "d mmm yyyy", "Info")
M("Latest Generation Date", "CALCULATE ( MAX ( Generation[Date] ), REMOVEFILTERS () )", "d mmm yyyy", "Info")
M("Price Rows", "COUNTROWS ( Prices )", INT, "Info", "Rows in the Prices table: one per node and half-hour")
M("Price Days", "DISTINCTCOUNT ( Prices[Date] )", INT, "Info", "Days with at least one price")
M("Price Days Missing", """
    CALCULATE (
        VAR First = MIN ( Prices[Date] )
        VAR Last = MAX ( Prices[Date] )
        RETURN DATEDIFF ( First, Last, DAY ) + 1 - DISTINCTCOUNT ( Prices[Date] ),
        REMOVEFILTERS ()
    )""", INT, "Info", "Days between the first and last price date that have no price data")
M("Unplaced Price Rows", "CALCULATE ( COUNTROWS ( Prices ), REMOVEFILTERS (), ISBLANK ( Nodes[Node] ) ) + 0", INT, "Info",
  "Rows whose node is not in Nodes.csv. Should be 0. If not, run build_reference.py")
M("Data Note", """
    VAR Missing = [Price Days Missing]
    RETURN
        "Prices to " & FORMAT ( [Latest Price Date], "d mmmm yyyy" )
            & IF ( Missing > 0, " (" & FORMAT ( Missing, "#,0" ) & " days missing)" )
            & ". Generation to " & FORMAT ( [Latest Generation Date], "d mmmm yyyy" ) & ". Prices in NZD per MWh."
    """, None, "Info")

# ---- prices by node ----
M("Average Price", "AVERAGE ( Prices[Price] )", MONEY, "Price", "Simple average over nodes and half-hours, NZD per MWh. Not weighted by demand.")
M("Average Price Previous Year", """
    IF (
        HASONEVALUE ( 'Date'[Year] ),
        VAR LastDay = [Latest Price Date]
        RETURN
            CALCULATE (
                [Average Price],
                SAMEPERIODLASTYEAR ( CALCULATETABLE ( VALUES ( 'Date'[Date] ), KEEPFILTERS ( 'Date'[Date] <= LastDay ) ) )
            )
    )""", MONEY, "Price", "Same dates one year earlier. A part year is compared with the same part of the year before.")
M("Average Price Change %", "DIVIDE ( [Average Price] - [Average Price Previous Year], [Average Price Previous Year] )", CHG, "Price",
  "Change on the same dates one year earlier. Needs a single year.")
M("Highest Node Price", "MAX ( Prices[Price] )", MONEY, "Price", "Highest price at any one node in any one half-hour")
M("Lowest Node Price", "MIN ( Prices[Price] )", MONEY, "Price")
M("National Average, Same Dates", "CALCULATE ( [Average Price], REMOVEFILTERS ( Nodes ), VALUES ( Prices[Date] ) )", MONEY, "Price",
  "All-node average over the dates the selected nodes have prices, so nodes that opened or closed part-way are compared fairly")
M("Latest Year Change %", """
    VAR Y = YEAR ( MAX ( Prices[Date] ) )
    RETURN CALCULATE ( [Average Price Change %], 'Date'[Year] = Y )""", CHG, "Price",
  "Change for the latest year in the selection, on the same dates one year earlier")
M("Latest Year Price", """
    VAR Y = YEAR ( MAX ( Prices[Date] ) )
    RETURN CALCULATE ( [Average Price], 'Date'[Year] = Y )""", MONEY, "Price", "Average price in the latest year of the selection")
M("Priced Most Days", """
    VAR AllDays = CALCULATE ( [Price Days], REMOVEFILTERS ( Nodes ) )
    RETURN IF ( [Price Days] >= 0.9 * AllDays, 1 )""", INT, "Price", "1 when a node has prices on at least 90% of the days selected. Filters the node table.")
M("Difference from National %", "DIVIDE ( [Average Price] - [National Average, Same Dates], [National Average, Same Dates] )", CHG, "Price")
for lab, order, word in (("Highest", "DESC", "above"), ("Lowest", "ASC", "below")):
    M("%s Priced Node" % lab, """
        VAR AllDays = CALCULATE ( [Price Days], REMOVEFILTERS ( Nodes ) )
        VAR Established = FILTER ( VALUES ( Nodes[Node Name] ), [Price Days] >= 0.9 * AllDays )
        RETURN CONCATENATEX ( TOPN ( 1, Established, [Difference from National %%], %s ), Nodes[Node Name], ", " )""" % order, None, "Price",
      "Node furthest %s the national average, among nodes priced on at least 90%% of the days selected" % word)
M("Node Easting", "IF ( NOT ISBLANK ( [Average Price] ), AVERAGE ( Nodes[Easting] ) )", "0", "Price", "Map position (NZTM)")
M("Node Northing", "IF ( NOT ISBLANK ( [Average Price] ), AVERAGE ( Nodes[Northing] ) )", "0", "Price", "Map position (NZTM)")
M("Node Colour", """
    VAR D = [Difference from National %]
    RETURN SWITCH ( TRUE (), D > 0.05, "#8C3B4A", D < -0.05, "#25455F", "#D9C08A" )""", None, "Price",
  "Burgundy: more than 5% above the national average. Navy: more than 5% below. Light gold: within 5%.")

# ---- half-hour prices (national average and the three reference nodes) ----
M("National Price", "AVERAGE ( 'Half Hours'[National Price] )", MONEY, "Half-hour price", "Average of the half-hourly all-node average price")
M("Median Half-hour Price", "MEDIAN ( 'Half Hours'[National Price] )", MONEY, "Half-hour price")
M("95th Percentile Price", "PERCENTILE.INC ( 'Half Hours'[National Price], 0.95 )", MONEY, "Half-hour price", "One half-hour in 20 was above this price")
for nm in ("Otahuhu", "Haywards", "Benmore"):
    M("%s Price" % nm, "AVERAGE ( 'Half Hours'[%s Price] )" % nm, MONEY, "Half-hour price", "Average price at the %s 220 kV reference node" % nm)
M("Otahuhu-Benmore Gap", "[Otahuhu Price] - [Benmore Price]", MONEY, "Half-hour price",
  "Auckland reference price less the Waitaki reference price. Positive means the upper North Island paid more.")
M("Half-hours", "COUNTROWS ( 'Half Hours' )", INT, "Half-hour price")

# ---- spikes ----
M("Threshold", "SELECTEDVALUE ( 'Spike Threshold'[Threshold], 300 )", r"\$#,0", "Spikes", "Chosen in the slicer. Defaults to $300 per MWh.")
SPK = "KEEPFILTERS ( FILTER ( ALL ( 'Half Hours'[National Price] ), 'Half Hours'[National Price] >= T ) )"
M("Spike Half-hours", "VAR T = [Threshold] RETURN CALCULATE ( COUNTROWS ( 'Half Hours' ), %s )" % SPK, INT, "Spikes",
  "Half-hours when the all-node average price was at or above the threshold")
M("Spike Share of Time", "DIVIDE ( [Spike Half-hours] + 0, [Half-hours] )", PCT, "Spikes")
M("Spike Days", "VAR T = [Threshold] RETURN CALCULATE ( DISTINCTCOUNT ( 'Half Hours'[Date] ), %s )" % SPK, INT, "Spikes", "Days with at least one spike half-hour")
M("Spike Share of Cost", """
    VAR T = [Threshold]
    RETURN DIVIDE ( CALCULATE ( SUM ( 'Half Hours'[National Price] ), %s ) + 0, SUM ( 'Half Hours'[National Price] ) )""" % SPK, PCT, "Spikes",
  "Share of the total bill that falls in spike half-hours, for a user drawing the same power all the time")
for nm, c in (("National", "National Price"), ("Otahuhu", "Otahuhu Price"), ("Benmore", "Benmore Price"), ("Highest Node", "Highest Node Price")):
    M("Spike %s Price" % nm, "VAR T = [Threshold] RETURN CALCULATE ( MAX ( 'Half Hours'[%s] ), %s )" % (c, SPK), MONEY, "Spikes",
      "Highest value in spike half-hours only; blank otherwise")

RUNS = """
    VAR T = [Threshold]
    VAR HighDays = CALCULATETABLE ( VALUES ( 'Half Hours'[Date] ), %s )
    VAR Keyed =
        ADDCOLUMNS (
            HighDays,
            "@Run", INT ( 'Half Hours'[Date] ) - RANKX ( HighDays, 'Half Hours'[Date], , ASC ),
            "@N", [Spike Half-hours]
        )
    VAR Runs = GROUPBY ( Keyed, [@Run], "@Days", COUNTX ( CURRENTGROUP (), 1 ), "@Half", SUMX ( CURRENTGROUP (), [@N] ) )
""" % SPK
M("High Price Share in Long Runs", RUNS + "    RETURN DIVIDE ( SUMX ( FILTER ( Runs, [@Days] >= 7 ), [@Half] ) + 0, SUMX ( Runs, [@Half] ) )", PCT, "Spikes",
  "Share of high-price half-hours that fall in runs of seven days or more. A run is consecutive days that each have at least one.")
M("Longest High Price Run", RUNS + "    RETURN MAXX ( Runs, [@Days] ) + 0", INT, "Spikes", "Days in the longest run of consecutive days with a high price")

# ---- generation ----
M("Generation GWh", 'DIVIDE ( CALCULATE ( SUM ( Generation[MWh] ), KEEPFILTERS ( Plants[Fuel Group] <> "Battery" ) ), 1000 )', GWH, "Generation",
  "Metered generation, batteries left out")
M("Battery Discharge GWh", 'DIVIDE ( CALCULATE ( SUM ( Generation[MWh] ), KEEPFILTERS ( Plants[Fuel Group] = "Battery" ) ), 1000 )', "#,0.0", "Generation",
  "Energy batteries put into the grid. It was generated earlier, so it is not added to generation.")
M("Generation Share", "DIVIDE ( [Generation GWh], CALCULATE ( [Generation GWh], REMOVEFILTERS ( Plants ) ) )", PCT, "Generation", "Share of all generation in the period")
M("Renewable Share", 'DIVIDE ( CALCULATE ( [Generation GWh], REMOVEFILTERS ( Plants ), Plants[Fuel Group] = "Renewable" ), CALCULATE ( [Generation GWh], REMOVEFILTERS ( Plants ) ) )', PCT, "Generation",
  "Hydro, geothermal, wind, solar and wood as a share of generation")
M("Thermal Share", "IF ( NOT ISBLANK ( [Renewable Share] ), 1 - [Renewable Share] )", PCT, "Generation", "Gas, coal and diesel as a share of generation")
M("Average Output MW", """
    VAR Periods = CALCULATE ( COUNTROWS ( SUMMARIZE ( Generation, Generation[Date], Generation[Trading Period] ) ), REMOVEFILTERS ( Plants ) )
    RETURN DIVIDE ( [Generation GWh] * 1000, Periods * 0.5 )""", INT, "Generation", "Average power output over the half-hours in context")
M("Generation Share in Spikes", """
    VAR T = [Threshold]
    VAR S =
        SELECTCOLUMNS (
            FILTER ( 'Half Hours', 'Half Hours'[National Price] >= T ),
            "D", 'Half Hours'[Date],
            "P", 'Half Hours'[Trading Period]
        )
    VAR InSpike = TREATAS ( S, Generation[Date], Generation[Trading Period] )
    RETURN
        DIVIDE (
            CALCULATE ( [Generation GWh], InSpike ),
            CALCULATE ( [Generation GWh], InSpike, REMOVEFILTERS ( Plants ) )
        )""", PCT, "Spikes", "Share of generation by fuel, counting spike half-hours only")

# ---- words that change with the selection ----
M("Headline", """
    VAR Y = YEAR ( MAX ( Prices[Date] ) )
    VAR PriceEnd = [Latest Price Date]
    VAR GenEnd = [Latest Generation Date]
    VAR Chosen = ISFILTERED ( 'Date'[Month] ) || ISFILTERED ( 'Date'[Pricing Method] )
    VAR PartPrice = NOT Chosen && Y = YEAR ( PriceEnd ) && PriceEnd < DATE ( Y, 12, 31 )
    VAR PartGen = NOT Chosen && Y = YEAR ( GenEnd ) && GenEnd < DATE ( Y, 12, 31 )
    VAR P = [Latest Year Price]
    VAR C = [Latest Year Change %]
    VAR Ren = CALCULATE ( [Renewable Share], 'Date'[Year] = Y )
    VAR RenBefore =
        CALCULATE (
            CALCULATE (
                [Renewable Share],
                SAMEPERIODLASTYEAR ( CALCULATETABLE ( VALUES ( 'Date'[Date] ), KEEPFILTERS ( 'Date'[Date] <= GenEnd ) ) )
            ),
            'Date'[Year] = Y
        )
    VAR PriceText =
        IF ( Chosen, "The dates chosen in " ) & Y
            & IF ( PartPrice, " to " & FORMAT ( PriceEnd, "d mmmm" ) )
            & " averaged " & FORMAT ( P, "\\$#,0" ) & " per MWh"
            & IF ( ISBLANK ( C ), ". There is no earlier year to compare.",
                ", " & IF ( C < 0, "down ", "up " ) & FORMAT ( ABS ( C ), "0%" ) & " on the same dates in " & ( Y - 1 ) & "." )
    VAR GenText =
        IF ( NOT ISBLANK ( Ren ),
            " Renewables supplied " & FORMAT ( Ren, "0%" ) & " of generation"
                & IF ( PartGen, " to " & FORMAT ( GenEnd, "d mmmm" ) )
                & IF ( NOT ISBLANK ( RenBefore ), ", against " & FORMAT ( RenBefore, "0%" ) & " a year earlier" )
                & "." )
    RETURN IF ( NOT ISBLANK ( P ), PriceText & GenText )""", None, "Titles", "The main finding for the latest year in the selection")
M("Title Latest Price", """YEAR ( MAX ( Prices[Date] ) ) & " average price, all nodes ($ per MWh)\"""", None, "Titles")
M("Title Latest Change", """
    VAR Y = YEAR ( MAX ( Prices[Date] ) )
    RETURN Y & " against the same dates in " & ( Y - 1 )""", None, "Titles")
for nm, lead, last, tbl in (("Price by Year", "Average price by year ($ per MWh", "[Latest Price Date]", "Prices"),
                            ("Generation by Year", "Generation by fuel and year (GWh", "[Latest Generation Date]", "Generation")):
    M("Title " + nm, """
        VAR LastDay = %s
        VAR Shown = MAX ( %s[Date] )
        RETURN
            "%s"
                & IF ( Shown = LastDay && LastDay < DATE ( YEAR ( LastDay ), 12, 31 ), ", " & YEAR ( LastDay ) & " only to " & FORMAT ( LastDay, "d mmm" ) )
                & ")\"""" % (last, tbl, lead), None, "Titles", "Says when the latest year is a part year")
M("Title Generation by Quarter", """
    VAR LastDay = [Latest Generation Date]
    VAR QuarterEnd = EOMONTH ( DATE ( YEAR ( LastDay ), QUARTER ( LastDay ) * 3, 1 ), 0 )
    RETURN
        "Generation by fuel and quarter (GWh"
            & IF ( MAX ( Generation[Date] ) = LastDay && LastDay < QuarterEnd, ", Q" & QUARTER ( LastDay ) & " " & YEAR ( LastDay ) & " only to " & FORMAT ( LastDay, "d mmm" ) )
            & ")"
    """, None, "Titles", "Says when the latest quarter is a part quarter")
M("Title High Price Share", """"Share of time at " & FORMAT ( [Threshold], "\\$#,0" ) & " or more, all years chosen\"""", None, "Titles")
M("Title Year Table", """"Year by year (high price: " & FORMAT ( [Threshold], "\\$#,0" ) & " or more per MWh)\"""", None, "Titles")
M("Title Long Runs", """"In runs of 7+ days (longest " & [Longest High Price Run] & ")\"""", None, "Titles")


# =====================================================================
# SEMANTIC MODEL
# =====================================================================
COLS = {
    "Date": ["Date", "Year", "Quarter", "Month Number", "Month", "Year Month", "Year Month Key", "Month Start", "Season", "Season Order", "Pricing Method"],
    "Time": ["Half Hour", "Time", "Hour", "Part of Day", "Part Order"],
    "Nodes": ["Node", "Site", "Node Name", "Region", "Region Order", "Island", "Easting", "Northing"],
    "Plants": ["Plant Key", "Plant", "Fuel", "Fuel Order", "Fuel Group", "Grid Point"],
    "Prices": ["Date", "Trading Period", "Half Hour", "Node", "Price"],
    "Generation": ["Date", "Trading Period", "Half Hour", "Plant Key", "MWh"],
    "Half Hours": ["Date", "Trading Period", "Half Hour", "National Price", "Highest Node Price", "Otahuhu Price", "Haywards Price", "Benmore Price"],
    "Spike Threshold": ["Label", "Threshold"],
}
MEAS_NAMES = {m[0] for m in MEASURES}


def col(name, dtype, fmt=None, hidden=True, summ="none", desc=None, sort=None):
    s = ""
    if desc:
        s += "\t/// %s\n" % desc
    s += "\tcolumn %s\n\t\tdataType: %s\n" % (qn(name), dtype)
    if hidden:
        s += "\t\tisHidden\n"
    if fmt:
        s += "\t\tformatString: %s\n" % fmt
    s += "\t\tlineageTag: %s\n\t\tsummarizeBy: %s\n\t\tsourceColumn: %s\n" % (lt("col" + name + dtype + str(desc)), summ, name)
    if sort:
        s += "\t\tsortByColumn: %s\n" % qn(sort)
    return s + "\n"


def tmdl_expr(name, body, desc=None, param=None, resulttype=None):
    s = ""
    if desc:
        s += "/// %s\n" % desc
    lines = textwrap.dedent(body).strip("\n").split("\n")
    if param is not None:
        s += "expression %s = %s meta [IsParameterQuery=true, Type=\"Text\", IsParameterQueryRequired=true]\n" % (name, param)
    elif len(lines) == 1:
        s += "expression %s = %s\n" % (name, lines[0])
    else:
        s += "expression %s =\n" % name + "".join("\t\t%s\n" % l for l in lines)
    s += "\tlineageTag: %s\n" % lt("expr" + name)
    if resulttype:
        s += "\n\tannotation PBI_ResultType = %s\n" % resulttype
    return s + "\n"


def disconnected(name, cols, rows, sortcol=None, desc=None):
    """Calculated DATATABLE. cols: [(name, tmdlType, daxType)]"""
    s = ("/// %s\n" % desc if desc else "") + "table %s\n\tlineageTag: %s\n\n" % (qn(name), lt("tbl" + name))
    for cn, tt, _ in cols:
        s += "\tcolumn %s\n\t\tdataType: %s\n\t\tlineageTag: %s\n\t\tsummarizeBy: none\n\t\tsourceColumn: [%s]\n" % (qn(cn), tt, lt(name + cn), cn)
        if sortcol and cn != sortcol:
            s += "\t\tsortByColumn: %s\n" % qn(sortcol)
        s += "\n"
    decl = ", ".join('"%s", %s' % (cn, dt) for cn, _, dt in cols)
    data = ", ".join("{ " + ", ".join(json.dumps(v) if isinstance(v, str) else str(v) for v in r) + " }" for r in rows)
    s += "\tpartition %s = calculated\n\t\tmode: import\n\t\tsource = DATATABLE ( %s, { %s } )\n" % (qn(name), decl, data)
    return s


def measures_tmdl():
    s = "/// Report measures\ntable _Measures\n\tlineageTag: %s\n\n" % lt("tblMeasures")
    for name, expr, fmt, folder, desc in MEASURES:
        if desc:
            s += "\t/// %s\n" % desc
        lines = expr.split("\n")
        if len(lines) == 1:
            s += "\tmeasure %s = %s\n" % (qn(name), lines[0].strip())
        else:
            s += "\tmeasure %s =\n" % qn(name) + "".join("\t\t\t%s\n" % l for l in lines)
        if fmt:
            s += "\t\tformatString: %s\n" % fmt
        s += "\t\tdisplayFolder: %s\n\t\tlineageTag: %s\n\n" % (folder, lt("m" + name))
    s += "\tcolumn x\n\t\tisHidden\n\t\tlineageTag: %s\n\t\tisNameInferred\n\t\tsourceColumn: [x]\n\n" % lt("colx")
    s += "\tpartition _Measures = calculated\n\t\tmode: import\n\t\tsource = ROW ( \"x\", BLANK () )\n"
    return s


def m_table(name, cols, steps, desc):
    """Import table from an M query. cols: list of col() strings."""
    body = "\n".join("\t\t\t\t" + l if l else "" for l in textwrap.dedent(steps).strip("\n").split("\n"))
    return "/// %s\ntable %s\n\tlineageTag: %s\n\n%s\tpartition %s = m\n\t\tmode: import\n\t\tsource =\n%s\n\n\tannotation PBI_ResultType = Table\n" % (
        desc, qn(name), lt("tbl" + name), "".join(cols), qn(name), body)


def calc_table(name, cols, dax, desc, time=False):
    """Calculated table. cols: [(name, type, fmt, hidden, sort, desc)]"""
    s = "/// %s\ntable %s\n\tlineageTag: %s\n" % (desc, qn(name), lt("tbl" + name))
    s += "\tdataCategory: Time\n\n" if time else "\n"
    for cn, tt, fmt, hid, srt, d in cols:
        if d:
            s += "\t/// %s\n" % d
        s += "\tcolumn %s\n\t\tdataType: %s\n" % (qn(cn), tt)
        if time and cn == "Date":
            s += "\t\tisKey\n"
        if hid:
            s += "\t\tisHidden\n"
        if fmt:
            s += "\t\tformatString: %s\n" % fmt
        s += "\t\tlineageTag: %s\n\t\tsummarizeBy: none\n\t\tsourceColumn: [%s]\n" % (lt(name + cn), cn)
        if srt:
            s += "\t\tsortByColumn: %s\n" % qn(srt)
        s += "\n"
    body = "\n".join("\t\t\t\t" + l if l else "" for l in textwrap.dedent(dax).strip("\n").split("\n"))
    return s + "\tpartition %s = calculated\n\t\tmode: import\n\t\tsource =\n%s\n" % (qn(name), body)


def expressions():
    s = tmdl_expr("DataRoot", "", "The Electricity folder, ending with a backslash. Every data file is read from beneath it.",
                  param='"%s\\"' % WIN_ROOT, resulttype="Text")
    s += tmdl_expr("AllFiles", """
        let
            Source = Folder.Files(DataRoot),
            Csv = Table.SelectRows(Source, each Text.Lower([Extension]) = ".csv"),
            Result = Table.AddColumn(Csv, "Sub", each Text.Lower(Text.Middle([Folder Path], Text.Length(DataRoot))), type text)
        in
            Result""", "Every CSV beneath DataRoot, with its subfolder. All tables read through this one source.")
    s += tmdl_expr("fnHalfHour", """
        (d as date, tp as number) as number =>
        let
            m = Date.Month(d)
        in
            if m = 9 and tp > 4 and Date.Day(d) > 23 and Date.DayOfWeek(d, Day.Sunday) = 0 then tp + 2
            else if m = 4 and tp > 6 and Date.Day(d) < 8 and Date.DayOfWeek(d, Day.Sunday) = 0 then tp - 2
            else tp""", "Clock half-hour (1 to 48) for a trading period. Differs only on the two daylight saving days each year, which have 46 or 50 periods.")
    s += tmdl_expr("fnReference", """
        (name as text) as table =>
        let
            File = Table.SelectRows(AllFiles, each [Sub] = "reference\\" and [Name] = name){0}[Content],
            Csv = Csv.Document(File, [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
            Promoted = Table.PromoteHeaders(Csv, [PromoteAllScalars = true])
        in
            Promoted""", "Reads one lookup file from the Reference folder")
    return s


def tables():
    c = lambda n, t, f=None, **k: col(n, t, f, **k)
    out = {}
    out["Prices"] = m_table("Prices", [
        c("Date", "dateTime", "d mmm yyyy"), c("Trading Period", "int64", "0"), c("Half Hour", "int64", "0"), c("Node", "string"),
        c("Price", "decimal", MONEY)], """
        let
            Files = Table.SelectRows(AllFiles, each [Sub] = "data\\prices\\" and Text.Contains([Name], "_FinalEnergyPrices")),
            // Days that have their own file. They replace the same day in a monthly file marked incomplete.
            OwnDays = List.Buffer(List.Transform(
                List.Select(Files[Name], each Text.PositionOf(_, "_") = 8),
                each #date(Number.FromText(Text.Start(_, 4)), Number.FromText(Text.Middle(_, 4, 2)), Number.FromText(Text.Middle(_, 6, 2))))),
            Read = (content as binary, name as text) as table =>
                let
                    Csv = Csv.Document(content, [Delimiter = ",", Columns = {"Date", "Trading Period", "Node", "Price"}, Encoding = 65001, QuoteStyle = QuoteStyle.None]),
                    Body = Table.Skip(Csv, 1),
                    Typed = Table.TransformColumnTypes(Body, {{"Date", type date}, {"Trading Period", Int64.Type}, {"Node", type text}, {"Price", Currency.Type}}, "en-NZ"),
                    Kept = if Text.Contains(name, "_incomplete") then Table.SelectRows(Typed, each not List.Contains(OwnDays, [Date])) else Typed
                in
                    Kept,
            Combined = Table.Combine(Table.AddColumn(Files, "Data", each Read([Content], [Name]))[Data]),
            Clock = Table.AddColumn(Combined, "Half Hour", each fnHalfHour([Date], [Trading Period]), Int64.Type)
        in
            Clock""", "Final energy price for each node and half-hour, NZD per MWh")
    out["Generation"] = m_table("Generation", [
        c("Date", "dateTime", "d mmm yyyy"), c("Trading Period", "int64", "0"), c("Half Hour", "int64", "0"), c("Plant Key", "string"),
        c("MWh", "double", "#,0.0", summ="sum")], """
        let
            Files = Table.SelectRows(AllFiles, each [Sub] = "data\\generation\\" and Text.EndsWith([Name], "_Generation_MD.csv")),
            Read = (content as binary) as table =>
                let
                    Csv = Csv.Document(content, [Delimiter = ",", Columns = 57, Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
                    Promoted = Table.PromoteHeaders(Csv, [PromoteAllScalars = true]),
                    Keyed = Table.CombineColumns(Promoted, {"POC_Code", "Nwk_Code", "Gen_Code"}, Combiner.CombineTextByDelimiter("|", QuoteStyle.None), "Plant Key"),
                    Slim = Table.RemoveColumns(Keyed, {"Site_Code", "Fuel_Code", "Tech_Code"}),
                    Long = Table.UnpivotOtherColumns(Slim, {"Plant Key", "Trading_Date"}, "TP", "kWh"),
                    // Periods 49 and 50 are empty except on the day clocks go back.
                    Filled = Table.SelectRows(Long, each [kWh] <> null and [kWh] <> "")
                in
                    Filled,
            Combined = Table.Combine(Table.AddColumn(Files, "Data", each Read([Content]))[Data]),
            Shaped = Table.TransformColumns(Combined, {{"TP", each Number.FromText(Text.Middle(_, 2)), Int64.Type}, {"kWh", each Number.FromText(_, "en-NZ") / 1000, type number}}),
            Typed = Table.TransformColumnTypes(Shaped, {{"Trading_Date", type date}}, "en-NZ"),
            Named = Table.RenameColumns(Typed, {{"Trading_Date", "Date"}, {"TP", "Trading Period"}, {"kWh", "MWh"}}),
            Clock = Table.AddColumn(Named, "Half Hour", each fnHalfHour([Date], [Trading Period]), Int64.Type)
        in
            Clock""", "Generation for each plant and half-hour, MWh. The source has one column per half-hour, unpivoted here.")
    out["Nodes"] = m_table("Nodes", [
        c("Node", "string", hidden=False, desc="Grid point code used by the Electricity Authority"), c("Site", "string", hidden=False), c("Node Name", "string", hidden=False),
        c("Region", "string", hidden=False, sort="Region Order"), c("Region Order", "int64", "0"), c("Island", "string", hidden=False),
        c("Easting", "int64", "0"), c("Northing", "int64", "0")], """
        let
            Source = fnReference("Nodes.csv"),
            Blanks = Table.ReplaceValue(Source, "", null, Replacer.ReplaceValue, {"Easting", "Northing"}),
            Typed = Table.TransformColumnTypes(Blanks, {{"Region Order", Int64.Type}, {"Easting", Int64.Type}, {"Northing", Int64.Type}}, "en-NZ")
        in
            Typed""", "Price nodes with region, island and map position")
    out["Plants"] = m_table("Plants", [
        c("Plant Key", "string"), c("Plant", "string", hidden=False), c("Fuel", "string", hidden=False, sort="Fuel Order"), c("Fuel Order", "int64", "0"),
        c("Fuel Group", "string", hidden=False), c("Grid Point", "string", hidden=False)], """
        let
            Source = fnReference("Plants.csv"),
            Slim = Table.RemoveColumns(Source, {"Network Code"}),
            Typed = Table.TransformColumnTypes(Slim, {{"Fuel Order", Int64.Type}}, "en-NZ")
        in
            Typed""", "Generating plants with fuel. The source's two sets of fuel codes are merged.")
    out["Date"] = calc_table("Date", [
        ("Date", "dateTime", "d mmm yyyy", False, None, None), ("Year", "int64", "0", False, None, None), ("Quarter", "string", None, False, None, None),
        ("Month Number", "int64", "0", True, None, None), ("Month", "string", None, False, "Month Number", None),
        ("Year Month", "string", None, False, "Year Month Key", None), ("Year Month Key", "int64", "0", True, None, None),
        ("Month Start", "dateTime", "mmm yyyy", False, None, "First day of the month, for monthly chart axes"),
        ("Season", "string", None, False, "Season Order", None), ("Season Order", "int64", "0", True, None, None),
        ("Pricing Method", "string", None, False, None, "Prices were set after the event until 31 October 2022, then in real time")], """
        VAR LastDay = EOMONTH ( MAX ( Prices[Date] ), 0 )
        RETURN
        ADDCOLUMNS (
            CALENDAR ( DATE ( 2020, 1, 1 ), IF ( ISBLANK ( LastDay ), DATE ( 2026, 12, 31 ), LastDay ) ),
            "Year", YEAR ( [Date] ),
            "Quarter", "Q" & QUARTER ( [Date] ),
            "Month Number", MONTH ( [Date] ),
            "Month", FORMAT ( [Date], "mmm" ),
            "Year Month", FORMAT ( [Date], "mmm yyyy" ),
            "Year Month Key", YEAR ( [Date] ) * 100 + MONTH ( [Date] ),
            "Month Start", DATE ( YEAR ( [Date] ), MONTH ( [Date] ), 1 ),
            "Season", SWITCH ( MONTH ( [Date] ), 12, "Summer", 1, "Summer", 2, "Summer", 3, "Autumn", 4, "Autumn", 5, "Autumn", 6, "Winter", 7, "Winter", 8, "Winter", "Spring" ),
            "Season Order", SWITCH ( MONTH ( [Date] ), 12, 1, 1, 1, 2, 1, 3, 2, 4, 2, 5, 2, 6, 3, 7, 3, 8, 3, 4 ),
            "Pricing Method", IF ( [Date] < DATE ( 2022, 11, 1 ), "Final pricing (to Oct 2022)", "Real-time pricing (from Nov 2022)" )
        )""", "Calendar, January 2020 to the end of the latest month with prices", time=True)
    out["Time"] = calc_table("Time", [
        ("Half Hour", "int64", "0", True, None, None), ("Time", "string", None, False, "Half Hour", "Start of the half-hour, clock time"),
        ("Hour", "int64", "0", False, None, None), ("Part of Day", "string", None, False, "Part Order", None), ("Part Order", "int64", "0", True, None, None)], """
        ADDCOLUMNS (
            SELECTCOLUMNS ( GENERATESERIES ( 1, 48, 1 ), "Half Hour", [Value] ),
            "Time", FORMAT ( ( [Half Hour] - 1 ) / 48, "hh:nn" ),
            "Hour", INT ( ( [Half Hour] - 1 ) / 2 ),
            "Part of Day", SWITCH ( TRUE (), [Half Hour] <= 12, "Overnight", [Half Hour] <= 20, "Morning peak", [Half Hour] <= 34, "Daytime", [Half Hour] <= 42, "Evening peak", "Late evening" ),
            "Part Order", SWITCH ( TRUE (), [Half Hour] <= 12, 1, [Half Hour] <= 20, 2, [Half Hour] <= 34, 3, [Half Hour] <= 42, 4, 5 )
        )""", "Clock half-hours, 00:00 to 23:30")
    hh = [("Date", "dateTime", "d mmm yyyy", True, None, None), ("Trading Period", "int64", "0", True, None, None), ("Half Hour", "int64", "0", True, None, None)]
    hh += [(n, "double", MONEY, True, None, None) for n in COLS["Half Hours"][3:]]
    out["Half Hours"] = calc_table("Half Hours", hh, """
        SELECTCOLUMNS (
            ADDCOLUMNS (
                SUMMARIZE ( Prices, Prices[Date], Prices[Trading Period], Prices[Half Hour] ),
                "@Avg", CALCULATE ( AVERAGE ( Prices[Price] ) ),
                "@Max", CALCULATE ( MAX ( Prices[Price] ) ),
                "@Ota", CALCULATE ( AVERAGE ( Prices[Price] ), Prices[Node] = "OTA2201" ),
                "@Hay", CALCULATE ( AVERAGE ( Prices[Price] ), Prices[Node] = "HAY2201" ),
                "@Ben", CALCULATE ( AVERAGE ( Prices[Price] ), Prices[Node] = "BEN2201" )
            ),
            "Date", Prices[Date],
            "Trading Period", Prices[Trading Period],
            "Half Hour", Prices[Half Hour],
            "National Price", CONVERT ( [@Avg], DOUBLE ),
            "Highest Node Price", CONVERT ( [@Max], DOUBLE ),
            "Otahuhu Price", CONVERT ( [@Ota], DOUBLE ),
            "Haywards Price", CONVERT ( [@Hay], DOUBLE ),
            "Benmore Price", CONVERT ( [@Ben], DOUBLE )
        )""", "One row per half-hour: the all-node average, the highest node and three reference nodes. Keeps spike measures fast.")
    out["Spike Threshold"] = disconnected("Spike Threshold", [("Label", "string", "STRING"), ("Threshold", "int64", "INTEGER")],
                                          [("$200", 200), ("$300", 300), ("$500", 500), ("$1,000", 1000), ("$2,000", 2000)], "Threshold",
                                          "Slicer values for the price at which a half-hour counts as a spike")
    out["_Measures"] = measures_tmdl()
    return out


def build_model(sm):
    D = os.path.join(sm, "definition")
    T = tables()
    write(os.path.join(D, "database.tmdl"), "database\n\tcompatibilityLevel: 1606\n")
    write(os.path.join(D, "cultures", "en-NZ.tmdl"), "cultureInfo en-NZ\n")
    write(os.path.join(D, "model.tmdl"), """model Model
	culture: en-NZ
	defaultPowerBIDataSourceVersion: powerBI_V3
	sourceQueryCulture: en-NZ
	valueFilterBehavior: independent
	dataAccessOptions
		legacyRedirects
		returnErrorValuesAsNull

annotation __PBI_TimeIntelligenceEnabled = 0

annotation PBI_ProTooling = ["DevMode","MCP-PBIModeling"]

annotation PBI_QueryOrder = ["Prices","Generation","Nodes","Plants","DataRoot","AllFiles","fnHalfHour","fnReference"]

%s

ref cultureInfo en-NZ
""" % "\n".join("ref table " + qn(n) for n in T))
    rel = []
    for f in ("Prices", "Generation", "Half Hours"):
        rel.append((f, "Date", "Date", "Date"))
        rel.append((f, "Half Hour", "Time", "Half Hour"))
    rel += [("Prices", "Node", "Nodes", "Node"), ("Generation", "Plant Key", "Plants", "Plant Key")]
    write(os.path.join(D, "relationships.tmdl"), "\n".join(
        "relationship %s\n\tfromColumn: %s.%s\n\ttoColumn: %s.%s\n" % (lt("rel" + f + t), qn(f), qn(c), qn(t), qn(tc)) for f, c, t, tc in rel))
    write(os.path.join(D, "expressions.tmdl"), expressions())
    for n, body in T.items():
        write(os.path.join(D, "tables", n + ".tmdl"), body)


# =====================================================================
# REPORT
# =====================================================================
NAVY, GOLD, WINE, SAGE, TEAL, LGOLD, INK = "#25455F", "#A8863F", "#8C3B4A", "#7D8F69", "#4A7C7E", "#D9C08A", "#0F1923"
FUELS = {"Hydro": NAVY, "Geothermal": WINE, "Wind": TEAL, "Solar": LGOLD, "Wood": SAGE, "Gas": GOLD, "Coal": INK, "Diesel": "#6B6358", "Battery": "#8FA3B5"}
PW, PH = 1920, 1080


# Names readers see on charts and tables, where the field's own name isn't plain enough
SHOWN_AS = {
    "Spike Threshold.Label": "Threshold",
    "m:Spike Half-hours": "High-price half-hours",
    "m:Generation Share in Spikes": "High-price half-hours",
    "m:Spike National Price": "National price",
    "m:Spike Otahuhu Price": "Otahuhu price",
    "m:Spike Benmore Price": "Benmore price",
    "m:Spike Highest Node Price": "Highest node price",
}


def lit(v):
    return {"expr": {"Literal": {"Value": v}}}


def check(entity, prop):
    if entity == "_Measures":
        assert prop in MEAS_NAMES, "unknown measure " + prop
    else:
        assert prop in COLS[entity], "unknown column %s.%s" % (entity, prop)


def f_col(entity, prop):
    check(entity, prop)
    return {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def f_meas(prop):
    check("_Measures", prop)
    return {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}}, "Property": prop}}


def proj(spec, active=None):
    """spec: 'Entity.Prop' for a column, or 'm:Name' for a measure"""
    if spec.startswith("m:"):
        n = spec[2:]
        p = {"field": f_meas(n), "queryRef": "_Measures." + n, "nativeQueryRef": n}
    else:
        e, n = spec.split(".", 1)
        p = {"field": f_col(e, n), "queryRef": "%s.%s" % (e, n), "nativeQueryRef": n}
    if active is not None:
        p["active"] = active
    if spec in SHOWN_AS:
        p["displayName"] = SHOWN_AS[spec]
    return p


def field_of(spec):
    return proj(spec)["field"]


class Page:
    def __init__(self, pid, name):
        self.id, self.name, self.visuals, self.n = pid, name, [], 0

    def add(self, vis_name, x, y, w, h, visual, extra=None):
        self.n += 1
        z = self.n * 1000
        d = {"$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.15.0/schema.json",
             "name": vis_name,
             "position": {"x": x, "y": y, "z": z, "height": h, "width": w, "tabOrder": z},
             "visual": visual}
        if extra:
            d["visual"].update(extra)
        self.visuals.append(d)


def title_obj(text):
    if text.startswith("m:"):  # a measure supplies the title
        return {"subTitle": [{"properties": {"show": lit("false")}}], "title": [{"properties": {"show": lit("true"), "text": {"expr": f_meas(text[2:])}}}]}
    return {"subTitle": [{"properties": {"show": lit("false")}}], "title": [{"properties": {"show": lit("true"), "text": lit("'%s'" % text.replace("'", "''"))}}]}


def base_visual(vtype, qs, title, objects=None, sort=None):
    q = {"queryState": qs}
    if sort:
        meas, direction = sort
        fld = field_of(meas)
        q["sortDefinition"] = {"sort": [{"field": fld, "direction": direction}], "isDefaultSort": True}
    v = {"visualType": vtype, "query": q}
    if objects:
        v["objects"] = objects
    v["visualContainerObjects"] = title_obj(title)
    v["drillFilterOtherVisuals"] = True
    return v


def colours(pairs):
    """pairs: {'m:Name': '#hex'} -> dataPoint fills per measure"""
    out = []
    if len(pairs) == 1:  # one measure: the default colour applies, no selector
        return {"dataPoint": [{"properties": {"fill": {"solid": {"color": lit("'%s'" % c)}}}} for c in pairs.values()]}
    for spec, c in pairs.items():
        out.append({"properties": {"fill": {"solid": {"color": lit("'%s'" % c)}}}, "selector": {"metadata": "_Measures." + spec[2:]}})
    return {"dataPoint": out}


def card(title, measure, size=28):
    qs = {"Values": {"projections": [proj("m:" + measure)]}}
    obj = {"categoryLabels": [{"properties": {"show": lit("false")}}],
           "labels": [{"properties": {"labelDisplayUnits": lit("1D"), "fontSize": lit("%dD" % size)}}]}
    return base_visual("card", qs, title, obj)


def slicer(title, spec, single=False, search=False, default=None):
    qs = {"Values": {"projections": [proj(spec, True)]}}
    sel = {"selectAllCheckboxEnabled": lit("false" if single else "true")}
    if single:
        sel["singleSelect"] = lit("true")
    obj = {"data": [{"properties": {"mode": lit("'Dropdown'")}}], "selection": [{"properties": sel}]}
    if default:
        e, n = spec.split(".", 1)
        obj["general"] = [{"properties": {"filter": {"filter": {
            "Version": 2, "From": [{"Name": "s", "Entity": e, "Type": 0}],
            "Where": [{"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "s"}}, "Property": n}}],
                                            "Values": [[{"Literal": {"Value": "'%s'" % default}}]]}}}]}}}}]
    return base_visual("slicer", qs, title, obj)


def chart(vtype, title, cat, vals, series=None, sort=None, colors=None, extra_obj=None):
    qs = {"Category": {"projections": [proj(cat, True)]}, "Y": {"projections": [proj(v) for v in vals]}}
    if series:
        qs["Series"] = {"projections": [proj(series, True)]}
    obj = colours(colors) if colors else {}
    if extra_obj:
        obj.update(extra_obj)
    return base_visual(vtype, qs, title, obj or None, sort)


def nocat_chart(vtype, title, vals, colors=None):
    qs = {"Y": {"projections": [proj(v) for v in vals]}}
    return base_visual(vtype, qs, title, colours(colors) if colors else None)


def table(title, cols, sort=None, totals=True, widths=None):
    qs = {"Values": {"projections": [proj(c) for c in cols]}}
    obj = {} if totals else {"total": [{"properties": {"totals": lit("false")}}]}
    if widths:
        obj["columnWidth"] = [{"properties": {"value": lit("%dD" % w)}, "selector": {"metadata": proj(c)["queryRef"]}} for c, w in zip(cols, widths)]
    return base_visual("tableEx", qs, title, obj or None, sort)


def matrix(title, rows, columns, vals, sort=None, row_active_first_only=False):
    qs = {"Rows": {"projections": [proj(r, (i == 0) if row_active_first_only else True) for i, r in enumerate(rows)]},
          "Values": {"projections": [proj(v) for v in vals]}}
    if columns:
        qs["Columns"] = {"projections": [proj(c, True) for c in columns]}
    widths = [{"properties": {"value": lit("330D")}, "selector": {"metadata": rows[0]}}]
    for v in vals:
        widths.append({"properties": {"value": lit("125D")}, "selector": {"metadata": "_Measures." + v[2:]}})
    return base_visual("pivotTable", qs, title, None if columns else {"columnWidth": widths}, sort)


def textbox(paras):
    """paras: list of (bold_lead, text, size). A lead of None gives a plain paragraph."""
    ps = []
    for lead, text, size in paras:
        runs = []
        if lead:
            runs.append({"value": lead, "textStyle": {"fontSize": "%dpt" % size, "fontWeight": "bold"}})
        if text:
            runs.append({"value": text, "textStyle": {"fontSize": "%dpt" % size}})
        ps.append({"textRuns": runs})
    return {"visualType": "textbox", "objects": {"general": [{"properties": {"paragraphs": ps}}]}}


def sync_extra(group):
    if not group:
        return None
    return {"syncGroup": {"groupName": group, "fieldChanges": True, "filterChanges": True}}


GAP, LEFT, WIDTH = 20, 30, 1860
COLW = (WIDTH - 11 * GAP) / 12.0


def span_w(span):
    return int(round(span * COLW + (span - 1) * GAP))


def span_x(col0):
    return int(round(LEFT + col0 * (COLW + GAP)))


def new_page(pid, name, title, slicers):
    pg = Page(pid, name)
    pg.add("v00Title", 30, 15, 1100, 60, textbox([(None, title, 20)]))
    pg.visuals[-1]["visual"]["objects"]["general"][0]["properties"]["paragraphs"][0]["textRuns"][0]["textStyle"]["fontWeight"] = "bold"
    pg.add("v00DataNote", 1150, 15, 740, 60, base_visual("card", {"Values": {"projections": [proj("m:Data Note")]}}, "",
           {"categoryLabels": [{"properties": {"show": lit("false")}}], "labels": [{"properties": {"fontSize": lit("11D")}}]}))
    n = len(slicers)
    sw = int((WIDTH - (6 - 1) * GAP) / 6)
    for i, k in enumerate(slicers):
        t, spec, single, grp = SLICERS[k]
        pg.add("v01Slicer%s" % k, LEFT + i * (sw + GAP), 90, sw, 90, slicer(t, spec, single, default="$300" if k == "Threshold" else None), sync_extra(grp))
    return pg


def layout(pg, rows):
    """rows: [(height, [(span, name, visual), ...])]. Spans in a row sum to 12 or less."""
    y = 200
    for h, cells in rows:
        c = 0
        for span, name, vis in cells:
            pg.add(name, span_x(c), y, span_w(span), h, vis)
            c += span
        y += h + GAP
    assert y - GAP <= 1060 + 1, "page %s too tall: %d" % (pg.name, y - GAP)


SLICERS = {
    "Threshold": ("High-price level ($ per MWh)", "Spike Threshold.Label", True, None),
    "Year": ("Year", "Date.Year", False, "Year"),
    "Month": ("Month", "Date.Month", False, "Month"),
    "Method": ("Pricing method", "Date.Pricing Method", False, "Method"),
    "Island": ("Island", "Nodes.Island", False, None),
    "Region": ("Region", "Nodes.Region", False, None),
    "Season": ("Season", "Date.Season", False, "Season"),
    "Fuel": ("Fuel", "Plants.Fuel", False, None),
    "Part": ("Part of day", "Time.Part of Day", False, None),
}
CATEGORICAL = {"categoryAxis": [{"properties": {"axisType": lit("'Categorical'")}}]}
MONTHS = ("Date.Month Start", "Ascending")
REFS = {"m:Otahuhu Price": WINE, "m:Haywards Price": GOLD, "m:Benmore Price": NAVY}


def fuel_colours():
    out = []
    for f, c in FUELS.items():
        out.append({"properties": {"fill": {"solid": {"color": lit("'%s'" % c)}}},
                    "selector": {"data": [{"scopeId": {"Comparison": {"ComparisonKind": 0, "Left": f_col("Plants", "Fuel"), "Right": {"Literal": {"Value": "'%s'" % f}}}}}]}})
    return {"dataPoint": out}


def by_measure(name):
    """Colour each point with the hex code a measure returns"""
    return {"dataPoint": [{"properties": {"fill": {"solid": {"color": {"expr": f_meas(name)}}}}, "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}]}


def node_map(title):
    qs = {"Category": {"projections": [proj("Nodes.Node Name", True)]}, "X": {"projections": [proj("m:Node Easting")]}, "Y": {"projections": [proj("m:Node Northing")]},
          "Tooltips": {"projections": [proj("m:Average Price"), proj("m:Difference from National %")]}}
    axis = lambda a, b: [{"properties": {"show": lit("false"), "showAxisTitle": lit("false"), "gridlineShow": lit("false"), "start": lit(a), "end": lit(b)}}]
    obj = {"categoryAxis": axis("1050000D", "2100000D"), "valueAxis": axis("4750000D", "6200000D"),
           "dataPoint": [{"properties": {"fill": {"solid": {"color": {"expr": f_meas("Node Colour")}}}}, "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}]}
    return base_visual("scatterChart", qs, title, obj)


def scatter(title, detail, x, y):
    qs = {"Category": {"projections": [proj(detail, True)]}, "X": {"projections": [proj("m:" + x)]}, "Y": {"projections": [proj("m:" + y)]}}
    return base_visual("scatterChart", qs, title, {"dataPoint": [{"properties": {"fill": {"solid": {"color": lit("'%s'" % TEAL)}}}}]})


TTL = "NZ wholesale electricity"

# Alt text: what each visual shows. No figures, because they change with the slicers. "m:" takes the text from a measure.
# Text boxes are left out: a screen reader reads their text.
ALT = {
    "v00DataNote": "m:Data Note",
    "v01SlicerThreshold": "Slicer. Sets the price per MWh at which a half-hour counts as a high price.",
    "v01SlicerYear": "Slicer. Chooses years. Carries across pages.",
    "v01SlicerMonth": "Slicer. Chooses months of the year. Carries across pages.",
    "v01SlicerMethod": "Slicer. Chooses prices set before or after real-time pricing began in November 2022. Carries across pages.",
    "v01SlicerSeason": "Slicer. Chooses seasons. Carries across the High prices and Generation mix pages.",
    "v01SlicerIsland": "Slicer. Chooses the North Island or the South Island.",
    "v01SlicerRegion": "Slicer. Chooses one or more of five regions.",
    "v01SlicerPart": "Slicer. Chooses parts of the day.",
    "v01SlicerFuel": "Slicer. Chooses fuels.",
    "pg01Overview": {
        "v02Headline": "m:Headline",
        "v10Avg": "Card. Average price over all nodes in the latest year chosen, in dollars per MWh.",
        "v11Chg": "Card. Percentage change in the average price of the latest year chosen, against the same dates a year earlier.",
        "v12Spk": "Card. Share of half-hours when the national price was high, over all years chosen.",
        "v13Ren": "Card. Renewable share of generation over all years chosen.",
        "v20Ref": "Line chart. Average monthly price at Otahuhu in Auckland, Haywards in Wellington and Benmore in Waitaki. The three usually move together.",
        "v21Year": "Column chart. Average price for each year, in dollars per MWh. The latest year may be a part year.",
        "v22Gen": "Stacked column chart. Generation for each year split by fuel, in GWh. The latest year may be a part year.",
        "v23Tab": "Table. One row for each year: average price and its change, median, 95th percentile and highest prices, number of high-price half-hours and renewable share.",
    },
    "pg02Spikes": {
        "v10N": "Card. Number of half-hours with a high price.",
        "v11T": "Card. Share of time when the price was high.",
        "v12C": "Card. Share of the total bill that falls in high-price half-hours, for a user drawing the same power all the time.",
        "v13D": "Card. Number of days with at least one high-price half-hour.",
        "v14R": "Card. Share of high-price half-hours that fall in runs of seven or more days in a row. The title gives the longest run in days.",
        "v20Mon": "Column chart. Number of high-price half-hours in each month.",
        "v21Time": "Column chart. Number of high-price half-hours by hour of the day.",
        "v22Mix": "Bar chart. Each fuel's share of generation in all half-hours, beside its share in high-price half-hours.",
        "v23Top": "Table. High-price half-hours from the highest price down, with date, time, national price, Otahuhu and Benmore prices, and the highest node price.",
    },
    "pg03Regional": {
        "v10Avg": "Card. Average price for the nodes chosen, in dollars per MWh.",
        "v11Gap": "Card. Average Otahuhu price less average Benmore price, in dollars. The Island and Region slicers don't change it.",
        "v12Hi": "Card. Name of the node furthest above the national average, among nodes priced on at least 90% of days.",
        "v13Lo": "Card. Name of the node furthest below the national average, among nodes priced on at least 90% of days.",
        "v20Map": "Map of New Zealand drawn from node positions. Burgundy dots are more than 5% above the national average price, navy dots more than 5% below and light gold dots in between.",
        "v21Reg": "Bar chart. Percentage difference between each region's average price and the national average. Colours match the map.",
        "v22Gap": "Column chart. Otahuhu price less Benmore price for each month. Above zero, Auckland paid more. The Island and Region slicers don't change it.",
        "v23Tab": "Table. Nodes from furthest above the national average to furthest below, with region, average price, percentage difference and highest price.",
    },
    "pg04Generation": {
        "v10G": "Card. Total generation in GWh, batteries left out.",
        "v11R": "Card. Renewable share of generation. The Fuel slicer doesn't change it.",
        "v13B": "Card. Energy released by batteries in GWh. It isn't counted in generation.",
        "v20Mon": "Stacked column chart. Generation for each quarter split by fuel, in GWh. The latest quarter may be a part quarter.",
        "v21Day": "Stacked area chart. Average output by hour of the day split by fuel, in megawatts.",
        "v22Sc": "Scatter chart. One dot for each month, with renewable share across and national price up. The Fuel slicer doesn't change it.",
        "v24Mx": "Table. Each fuel's share of generation for each year.",
    },
}


def finish(pg):
    """Add alt text, and set the tab order to run left to right and top to bottom"""
    for i, v in enumerate(sorted(pg.visuals, key=lambda v: (v["position"]["y"], v["position"]["x"]))):
        v["position"]["tabOrder"] = (i + 1) * 1000
        if v["visual"]["visualType"] == "textbox":
            continue
        t = ALT.get(pg.id, {}).get(v["name"]) or ALT[v["name"]]
        assert len(t) <= 250, v["name"]
        v["visual"]["visualContainerObjects"]["general"] = [{"properties": {"altText": {"expr": f_meas(t[2:])} if t.startswith("m:") else lit("'%s'" % t.replace("'", "''"))}}]


def pages_all():
    pages = []
    # ---------- Overview ----------
    pg = new_page("pg01Overview", "Overview", TTL + ": overview", ["Year", "Month", "Method"])
    layout(pg, [
        (130, [(3, "v10Avg", card("m:Title Latest Price", "Latest Year Price")), (3, "v11Chg", card("m:Title Latest Change", "Latest Year Change %")),
               (3, "v12Spk", card("m:Title High Price Share", "Spike Share of Time")), (3, "v13Ren", card("Renewable share of generation, all years chosen", "Renewable Share"))]),
        (340, [(8, "v20Ref", chart("lineChart", "Average monthly price at the three reference nodes ($ per MWh)", "Date.Month Start", list(REFS), colors=REFS, sort=MONTHS)),
               (4, "v21Year", chart("clusteredColumnChart", "m:Title Price by Year", "Date.Year", ["m:Average Price"], colors={"m:Average Price": GOLD}, extra_obj=CATEGORICAL, sort=("Date.Year", "Ascending")))]),
        (350, [(5, "v22Gen", chart("columnChart", "m:Title Generation by Year", "Date.Year", ["m:Generation GWh"], series="Plants.Fuel", extra_obj=dict(CATEGORICAL, **fuel_colours()), sort=("Date.Year", "Ascending"))),
               (7, "v23Tab", table("m:Title Year Table", ["Date.Year", "m:Average Price", "m:Average Price Change %", "m:Median Half-hour Price", "m:95th Percentile Price", "m:Highest Node Price", "m:Spike Half-hours", "m:Renewable Share"],
                                   sort=("Date.Year", "Ascending"), totals=True))]),
    ])
    # The finding sits in the empty half of the slicer row. Wrapped, so that it can run to two lines.
    pg.add("v02Headline", span_x(6), 90, span_w(6), 90, base_visual("card", {"Values": {"projections": [proj("m:Headline")]}}, "",
           {"categoryLabels": [{"properties": {"show": lit("false")}}],
            "labels": [{"properties": {"fontSize": lit("14D")}}], "wordWrap": [{"properties": {"show": lit("true")}}]}))
    pages.append(pg)
    # ---------- Spikes ----------
    pg = new_page("pg02Spikes", "High prices", TTL + ": high prices", ["Threshold", "Year", "Month", "Season", "Method"])
    layout(pg, [
        (130, []),
        (340, [(8, "v20Mon", chart("clusteredColumnChart", "High-price half-hours by month", "Date.Month Start", ["m:Spike Half-hours"], colors={"m:Spike Half-hours": WINE}, sort=MONTHS)),
               (4, "v21Time", chart("clusteredColumnChart", "High-price half-hours by hour of day", "Time.Hour", ["m:Spike Half-hours"], colors={"m:Spike Half-hours": WINE}, sort=("Time.Hour", "Ascending")))]),
        (350, [(5, "v22Mix", chart("clusteredBarChart", "Share of generation: all half-hours against high-price ones", "Plants.Fuel", ["m:Generation Share", "m:Generation Share in Spikes"],
                                   colors={"m:Generation Share": NAVY, "m:Generation Share in Spikes": WINE}, sort=("Plants.Fuel", "Ascending"))),
               (7, "v23Top", table("High-price half-hours, highest first ($ per MWh)", ["Date.Date", "Time.Time", "m:Spike National Price", "m:Spike Otahuhu Price", "m:Spike Benmore Price", "m:Spike Highest Node Price"],
                                   sort=("m:Spike National Price", "Descending"), totals=False))]),
    ])
    for v in pg.visuals:
        if v["name"] == "v22Mix":  # only here: elsewhere this measure isn't compared with high-price half-hours
            v["visual"]["query"]["queryState"]["Y"]["projections"][0]["displayName"] = "All half-hours"
    five = int((WIDTH - 4 * GAP) / 5)
    for i, (n, t, m) in enumerate([("v10N", "High-price half-hours", "Spike Half-hours"), ("v11T", "Share of time", "Spike Share of Time"),
                                   ("v12C", "Share of cost for a constant user", "Spike Share of Cost"), ("v13D", "Days with a high price", "Spike Days"),
                                   ("v14R", "m:Title Long Runs", "High Price Share in Long Runs")]):
        pg.add(n, LEFT + i * (five + GAP), 200, five, 130, card(t, m))
    pages.append(pg)
    # ---------- Regional ----------
    pg = new_page("pg03Regional", "Regional prices", TTL + ": regional prices", ["Year", "Month", "Method", "Island", "Region", "Part"])
    layout(pg, [(130, [(3, "v10Avg", card("Average price ($ per MWh)", "Average Price")), (3, "v11Gap", card("Otahuhu less Benmore ($, not affected by region)", "Otahuhu-Benmore Gap")),
                       (3, "v12Hi", card("Furthest above the national average", "Highest Priced Node", 18)), (3, "v13Lo", card("Furthest below the national average", "Lowest Priced Node", 18))])])
    pg.add("v20Map", span_x(0), 350, span_w(4), 710, node_map("Nodes by price: burgundy over 5% above national, navy over 5% below"))
    pg.add("v21Reg", span_x(4), 350, span_w(4), 340, chart("clusteredBarChart", "Regions, against the national average", "Nodes.Region", ["m:Difference from National %"], sort=("Nodes.Region", "Ascending"),
                                                               extra_obj=dict(by_measure("Node Colour"), labels=[{"properties": {"show": lit("true")}}])))
    pg.add("v22Gap", span_x(8), 350, span_w(4), 340, chart("clusteredColumnChart", "Otahuhu less Benmore by month ($ per MWh, not affected by region)", "Date.Month Start", ["m:Otahuhu-Benmore Gap"], colors={"m:Otahuhu-Benmore Gap": TEAL}, sort=MONTHS))
    pg.add("v23Tab", span_x(4), 710, span_w(8), 350, table("Nodes priced on at least 90% of days, against the national average for the same dates", ["Nodes.Node Name", "Nodes.Region", "m:Average Price", "m:Difference from National %", "m:Highest Node Price"],
                                                               sort=("m:Difference from National %", "Descending"), totals=False))
    # Same rule as the two cards, so the table and the cards agree.
    pg.visuals[-1]["filterConfig"] = {"filters": [{"name": "f90PercentOfDays", "field": f_meas("Priced Most Days"), "type": "Advanced", "filter": {
        "Version": 2, "From": [{"Name": "_", "Entity": "_Measures", "Type": 0}],
        "Where": [{"Condition": {"Comparison": {"ComparisonKind": 0,
                                                "Left": {"Measure": {"Expression": {"SourceRef": {"Source": "_"}}, "Property": "Priced Most Days"}},
                                                "Right": {"Literal": {"Value": "1L"}}}}}]}, "howCreated": "User"}]}
    pages.append(pg)
    # ---------- Generation ----------
    quarters = chart("columnChart", "m:Title Generation by Quarter", "Date.Year", ["m:Generation GWh"], series="Plants.Fuel",
                     extra_obj=dict(fuel_colours(), categoryAxis=[{"properties": {"concatenateLabels": lit("false")}}]), sort=("Date.Year", "Ascending"))
    quarters["query"]["queryState"]["Category"]["projections"].append(proj("Date.Quarter", True))
    quarters["query"]["sortDefinition"]["sort"].append({"field": field_of("Date.Quarter"), "direction": "Ascending"})
    pg = new_page("pg04Generation", "Generation mix", TTL + ": generation mix", ["Year", "Month", "Method", "Season", "Fuel"])
    layout(pg, [
        (130, [(4, "v10G", card("Generation (GWh)", "Generation GWh")), (4, "v11R", card("Renewable share, all fuels", "Renewable Share")),
               (4, "v13B", card("Battery discharge (GWh, not in generation)", "Battery Discharge GWh"))]),
        (340, [(8, "v20Mon", quarters),
               (4, "v21Day", chart("stackedAreaChart", "Average output by hour of day (MW)", "Time.Hour", ["m:Average Output MW"], series="Plants.Fuel", extra_obj=fuel_colours(), sort=("Time.Hour", "Ascending")))]),
        (350, [(7, "v22Sc", scatter("Each month, all fuels: renewable share (across) and national price (up)", "Date.Year Month", "Renewable Share", "National Price")),
               (5, "v24Mx", matrix("Share of generation by year", ["Plants.Fuel"], ["Date.Year"], ["m:Generation Share"]))]),
    ])
    pages.append(pg)
    # ---------- Notes ----------
    pg = Page("pg05Definitions", "Definitions and notes")
    pg.add("v00Title", 30, 15, 1100, 60, textbox([(None, TTL + ": definitions and notes", 20)]))
    pg.visuals[-1]["visual"]["objects"]["general"][0]["properties"]["paragraphs"][0]["textRuns"][0]["textStyle"]["fontWeight"] = "bold"
    pg.add("v00DataNote", 1150, 15, 740, 60, base_visual("card", {"Values": {"projections": [proj("m:Data Note")]}}, "",
           {"categoryLabels": [{"properties": {"show": lit("false")}}], "labels": [{"properties": {"fontSize": lit("11D")}}]}))
    pg.add("v01Defs", 30, 90, 900, 970, textbox([
        ("Definitions", None, 18),
        ("Wholesale price - ", "What generators are paid and large buyers pay for each megawatt-hour (MWh), set every half-hour. Household bills also include lines charges, retail costs and GST, and most households are on fixed prices.", 14),
        ("Node - ", "A point on the national grid with its own price. The files cover 257 nodes since 2020, with 239 to 246 priced on any one day.", 14),
        ("Trading period - ", "A half-hour. A normal day has 48. The day clocks go forward has 46 and the day they go back has 50. Charts by time of day use clock time.", 14),
        ("National price - ", "The simple average of all nodes in the half-hour. It isn't weighted by how much power each node uses, so it will differ from published demand-weighted averages.", 14),
        ("Reference nodes - ", "Otahuhu (Auckland), Haywards (Wellington) and Benmore (Waitaki), the 220 kV points OTA2201, HAY2201 and BEN2201. They are common benchmarks for the two islands.", 14),
        ("High price - ", "A half-hour when the national price is at or above the level in the slicer. $300 is my starting point, not an official definition. The Overview page always uses $300.", 14),
        ("Run - ", "Consecutive days that each have at least one high-price half-hour.", 14),
        ("Share of cost for a constant user - ", "For someone drawing the same power all day, every day, at the national price: the part of the bill that falls in high-price half-hours.", 14),
        ("Otahuhu less Benmore - ", "Positive when Auckland pays more than the Waitaki hydro stations are paid. Losses and limits on moving power north widen it.", 14),
        ("Furthest above and below - ", "The cards and table on the Regional prices page only include nodes priced on at least 90% of the days selected. The map also shows most newer nodes.", 14),
        ("Difference from national - ", "Each node is compared with the all-node average over the dates that node has prices. New nodes are not measured against years before they opened.", 14),
        ("Renewable - ", "Hydro, geothermal, wind, solar and wood. Gas, coal and diesel are thermal.", 14),
        ("Average output - ", "Megawatt-hours divided by hours, in megawatts (MW).", 14),
        ("Change on a year earlier - ", "Compares the same dates in both years, so 2026 to date is set against the same part of 2025.", 14),
    ]))
    pg.add("v02Notes", 960, 90, 930, 970, textbox([
        ("Notes and caveats", None, 18),
        ("Change in pricing method - ", "Until 31 October 2022, final prices were worked out after the event. From 1 November 2022 they come from real-time dispatch prices. Treat comparisons across that date with care, high prices most of all. The Pricing method slicer keeps the two apart.", 14),
        ("Generation is not the whole country - ", "The source maps metered injections to known plants. Some smaller generation inside local networks isn't in it, and rooftop solar isn't either. The Electricity Authority calls the figures estimates and plans to replace the series.", 14),
        ("Coal - ", "The source codes Huntly units 1 to 4 as coal. Those units can also burn gas, so some of what is shown as coal may be gas.", 14),
        ("Fuel codes - ", "Most plants added since August 2024 use new codes (HYD, GEO, WIN, SOL). They are merged with the older names here.", 14),
        ("Batteries - ", "Shown on their own. A battery returns energy generated earlier, so counting it as generation would count it twice.", 14),
        ("Generation ends earlier than prices - ", "Generation is published monthly, prices daily. The latest month can have prices and no generation.", 14),
        ("Missing days - ", "The note at the top of each page counts any days without prices.", 14),
        ("Regions - ", "The five zones in the Authority's network supply points table. It leaves out 18 nodes. I placed 16 from another node at the same site, and Benmore and Marsden by hand.", 14),
        ("Map - ", "Drawn from grid coordinates, with no background map. Eight newer sites have no coordinates in the source and don't appear.", 14),
        ("What this can't show - ", "Hydro lake levels, demand and plant outages all move prices and none of them is in this data. The report shows what happened alongside high prices. It doesn't prove the cause.", 14),
        ("Source - ", "This work is based on data from www.emi.ea.govt.nz provided by the Electricity Authority (New Zealand), licensed for reuse under the Creative Commons Attribution 4.0 International licence (creativecommons.org/licenses/by/4.0). I left the prices unchanged, converted generation from kWh to MWh, merged the fuel codes and placed 18 nodes in regions. The Electricity Authority has not endorsed this work.", 14),
    ]))
    pages.append(pg)  # last, so the report opens on the Overview page
    for pg in pages:
        finish(pg)
    return pages


def build_report(rp):
    pages = pages_all()
    D = os.path.join(rp, "definition")
    src = os.path.join(ROOT, "..", "Trade", "Trade-4Markets", "trade-4markets.Report")
    jwrite(os.path.join(rp, "definition.pbir"), {"version": "4.0", "datasetReference": {"byPath": {"path": "../" + SLUG + ".SemanticModel"}}})
    os.makedirs(D, exist_ok=True)
    for f in ("report.json", "version.json"):
        shutil.copyfile(os.path.join(src, "definition", f), os.path.join(D, f))
    for base, _, files in os.walk(os.path.join(src, "StaticResources")):
        for f in files:
            dst = os.path.join(rp, os.path.relpath(base, src), f)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(os.path.join(base, f), dst)
    # The shared theme styles the newer card type only. This gives the card type used here the same treatment.
    tp = os.path.join(rp, "StaticResources", "RegisteredResources", "Tim_OFlaherty.json")
    with open(tp, encoding="utf-8-sig") as f:
        theme = json.load(f)
    theme["visualStyles"].setdefault("card", {"*": {
        "labels": [{"fontSize": 28, "fontFamily": "Georgia", "color": {"solid": {"color": NAVY}}}], "categoryLabels": [{"show": False}]}})
    jwrite(tp, theme)
    jwrite(os.path.join(D, "pages", "pages.json"), {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.1.0/schema.json",
        "pageOrder": [p.id for p in pages], "activePageName": pages[0].id})
    for p in pages:
        jwrite(os.path.join(D, "pages", p.id, "page.json"), {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.1.0/schema.json",
            "name": p.id, "displayName": p.name, "displayOption": "FitToPage", "height": PH, "width": PW})
        for v in p.visuals:
            jwrite(os.path.join(D, "pages", p.id, "visuals", v["name"], "visual.json"), v)
    return pages


if __name__ == "__main__":
    sm, rp = os.path.join(ROOT, SLUG + ".SemanticModel"), os.path.join(ROOT, SLUG + ".Report")
    jwrite(os.path.join(ROOT, SLUG + ".pbip"), {"version": "1.0", "artifacts": [{"report": {"path": SLUG + ".Report"}}], "settings": {"enableAutoRecovery": True}})
    jwrite(os.path.join(sm, "definition.pbism"), {"version": "4.2", "settings": {}})
    for p, kind in ((sm, "SemanticModel"), (rp, "Report")):
        jwrite(os.path.join(p, ".platform"), {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
            "metadata": {"type": kind, "displayName": SLUG}, "config": {"version": "2.0", "logicalId": lt(SLUG + kind)}})
    build_model(sm)
    for name, expr, fmt, folder, desc in MEASURES:
        write(os.path.join(ROOT, "DAX", folder, name.replace("/", "-") + ".dax"), expr + "\n")
    pages = build_report(rp)
    print("%d pages, %d visuals, %d measures" % (len(pages), sum(len(p.visuals) for p in pages), len(MEASURES)))
