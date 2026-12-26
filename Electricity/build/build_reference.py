"""Build the two small lookup files the Electricity report reads.

Usage:  python3 build_reference.py <Electricity folder>

  Reference/Nodes.csv   one row per price node: name, region, island, map position
  Reference/Plants.csv  one row per plant and grid point: name, fuel, fuel group

Run it again after downloading new data, so that new nodes and plants are named.
It stops with an error if a node or fuel code cannot be placed.
"""
import csv, glob, os, sys, collections

ROOT = sys.argv[1]
D = os.path.join(ROOT, "Data")
ZONES = {"UNI": ("Upper North Island", 1), "CNI": ("Central North Island", 2), "LNI": ("Lower North Island", 3),
         "USI": ("Upper South Island", 4), "LSI": ("Lower South Island", 5)}
# Sites with no usable row in the network supply points table, placed by hand.
SITE = {"BEN": ("Benmore", "LSI"), "MDN": ("Marsden", "UNI")}
NAME = {"TUI1101": "Tuai", "DVK0111": "Dannevirke", "MNI0111": "Motunui", "TWC2201": "Tararua Wind Central", "HWB1101": "Halfway Bush",
        "WWD1102": "West Wind", "WWD1103": "West Wind", "SWN0251": "Southdown", "KAW2201": "Kawerau TOPP2", "MKE1101": "McKee",
        "PAO1101": "Piako", "NMA0331": "North Makarewa", "WHU1101": "Tauhei", "CST0331": "Carrington Street",
        "MTM0331": "Mt Maunganui", "ROS1101": "Mt Roskill", "ROS0221": "Mt Roskill", "HWA0332": "Kupe"}
FUEL = {"Hydro": "Hydro", "HYD": "Hydro", "Geo": "Geothermal", "GEO": "Geothermal", "Wind": "Wind", "WIN": "Wind", "Solar": "Solar", "SOL": "Solar",
        "Wood": "Wood", "Gas": "Gas", "Coal": "Coal", "Diesel": "Diesel", "ELE": "Battery"}
GROUP = {"Hydro": "Renewable", "Geothermal": "Renewable", "Wind": "Renewable", "Solar": "Renewable", "Wood": "Renewable",
         "Gas": "Thermal", "Coal": "Thermal", "Diesel": "Thermal", "Battery": "Battery"}
ORDER = ["Hydro", "Geothermal", "Wind", "Solar", "Wood", "Gas", "Coal", "Diesel", "Battery"]
PLANT = {"huntly_1_4": "Huntly units 1-4", "huntly_e3p": "Huntly e3p", "huntly_p40": "Huntly p40", "junctionroad": "Junction Road",
         "kawerau_new": "Kawerau (KGL)", "kawerau_(topp2)": "Kawerau TOPP2", "nap": "Nga Awa Purua", "tehuka": "Te Huka", "te_huka_3": "Te Huka 3",
         "norskeskog": "Norske Skog Kawerau", "twf_3": "Tararua Wind Farm stage 3", "twf_12": "Tararua Wind Farm stages 1-2",
         "KaiweraDowns": "Kaiwera Downs stage 1", "kaiwera_downs_(stage_2)": "Kaiwera Downs stage 2", "McKee": "McKee", "patea_unit_1": "Patea", "patea_unit_2": "Patea", "patea_unit_3": "Patea",
         "wheao_flaxy": "Wheao and Flaxy", "argyle_wairau": "Argyle and Wairau", "white_hill": "White Hill",
         "papareireiā_solar_at_maungaturoto": "Papareireiā Solar Farm"}


def rows(pattern):
    for f in sorted(glob.glob(os.path.join(D, pattern))):
        with open(f, encoding="utf-8-sig", newline="") as h:
            yield from csv.DictReader(h)


def out(name, header, data):
    with open(os.path.join(ROOT, "Reference", name), "w", encoding="utf-8", newline="") as h:
        w = csv.writer(h, lineterminator="\r\n")
        w.writerow(header)
        w.writerows(data)
    print("%s: %d rows" % (name, len(data)))


def tidy(s):
    t = " ".join(w if any(c.islower() for c in w) else w.capitalize() for w in s.replace(" 110KV", "").split())
    for a, b in (("Ohau a", "Ohau A"), ("Ohau b", "Ohau B"), ("Ohau c", "Ohau C"), ("Tekapo a", "Tekapo A"), ("Mt. ", "Mt ")):
        t = t.replace(a, b)
    return t


nodes = set()
for f in glob.glob(os.path.join(D, "Prices", "*.csv")):
    with open(f, encoding="utf-8-sig") as h:
        next(h)
        nodes.update(line.split(",", 3)[2] for line in h)

by_poc, by_site = collections.defaultdict(list), collections.defaultdict(list)
for r in rows("Reference/*_NetworkSupplyPointsTable.csv"):
    if r["Reconciliation type"] in ("GN", "GG", "GD"):
        r["rank"] = (r["Current flag"] == "1", r["Reconciliation type"] == "GN", r["Start date"])
        by_poc[r["POC code"]].append(r)
        by_site[r["POC code"][:3]].append(r)

res, nopos = [], []
for p in sorted(nodes):
    own = sorted(by_poc.get(p, []), key=lambda r: r["rank"], reverse=True)
    site = sorted(by_site.get(p[:3], []), key=lambda r: r["rank"], reverse=True)
    src = own or site
    if p[:3] in SITE:
        nm, z = SITE[p[:3]]
    else:
        assert src, "no location for node " + p
        nm, z = tidy(src[0]["Description"]), src[0]["Zone"]
    nm = NAME.get(p, nm)
    pos = next(((r["NZTM easting"], r["NZTM northing"]) for r in own + site if r["NZTM easting"]), ("", ""))
    if not pos[0]:
        nopos.append(p)
    zn, zo = ZONES[z]
    res.append([p, nm, "%s (%s)" % (nm, p), zn, zo, "South Island" if z in ("USI", "LSI") else "North Island", pos[0], pos[1]])
out("Nodes.csv", ["Node", "Site", "Node Name", "Region", "Region Order", "Island", "Easting", "Northing"], res)
print("no map position:", ", ".join(nopos))

seen = {}
for r in rows("Generation/*.csv"):
    seen[(r["POC_Code"], r["Nwk_Code"], r["Gen_Code"])] = (r["Fuel_Code"], r["Tech_Code"])
res = []
for (poc, nwk, gen), (fc, tc) in sorted(seen.items()):
    f = FUEL[fc]
    nm = PLANT.get(gen) or " ".join(w[0].upper() + w[1:] for w in gen.split("_"))
    res.append(["|".join((poc, nwk, gen)), nm, f, ORDER.index(f) + 1, GROUP[f], poc, nwk])
out("Plants.csv", ["Plant Key", "Plant", "Fuel", "Fuel Order", "Fuel Group", "Grid Point", "Network Code"], res)
