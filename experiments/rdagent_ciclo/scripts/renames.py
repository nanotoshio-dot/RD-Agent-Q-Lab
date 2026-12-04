# Copied unchanged from experiments/godmode/scripts/renames.py (branch claude/godmode).
# Rename tables for the point-in-time S&P 500 membership (FUNDACAO.md, Data 2).
# old membership ticker -> ticker whose Yahoo series holds the company's history.
# FROM_REPO follows rdagent/app/us_market_data.py: RENAMED_FROM (inverted), OLD_TICKER_DATA_CODE and MANUAL_ALIASES.
FROM_REPO = {
    "BHGE": "BKR",
    "KORS": "CPRI",
    "DWDP": "DD",
    "TMK": "GL",
    "ARNC": "HWM",
    "JEC": "J",
    "HRS": "LHX",
    "PX": "LIN",
    "CTL": "LUMN",
    "SYMC": "NLOK",
    "HCP": "PEAK",
    "UTX": "RTX",
    "BBT": "TFC",
    "CSC": "DXC",
    "DPS": "KDP",
    "DV": "ATGE",
    "JDSU": "VIAV",
    "PCS": "TMUS",
    "SAI": "LDOS",
    "WYN": "WYND",
    "FI": "FISV",
}
# The later renames listed in FUNDACAO.md.
FROM_SPEC = {
    "FB": "META",
    "ANTM": "ELV",
    "DISCA": "WBD",
    "FBHS": "FBIN",
    "COG": "CTRA",
    "WLTW": "WTW",
    "ABC": "COR",
    "RE": "EG",
    "PKI": "RVTY",
    "FLT": "CPAY",
    "HFC": "DINO",
    "ADS": "BFH",
    "GPS": "GAP",
    "BLL": "BALL",
    "CDAY": "DAY",
    "LB": "BBWI",
    "NLOK": "GEN",
}
# CORRECAO.md, item 3: the two renames of 2026 that the first run left apart.
EXTRA_RENAMES = {"BK": "BNY", "MMC": "MRSH"}
RENAMES = {**FROM_REPO, **FROM_SPEC, **EXTRA_RENAMES}
# OLD_SPAN_FIRST_DAYS / RENAMED_FROM['TT']='IR': the code IR holds the new Ingersoll Rand (ex Gardner Denver), a member
# from 2020-03-03. Member days of IR before that day are the old Ingersoll Rand, whose prices are under TT.
# OLD_SPAN_FIRST_DAYS['PCS'] (2009-06-30, MetroPCS) needs nothing here: the source lists MetroPCS under TMUS, and its
# own PCS span (Sprint PCS, 1998-2004) ends before 2005. OLD_SPAN_FIRST_DAYS['UA'] is already the source's UA start.
SPLIT_BEFORE = {"IR": ("2020-03-03", "TT")}
# DATA_CODE_UNTIL / FOREIGN_BARS concern the old Qlib bins (GOOG, UA). On Yahoo, GOOGL and GOOG each have a clean
# series and the source file already names the class A shares GOOGL, so nothing is moved or blanked; build.py checks
# that UA has no bar before 2016-04-08 and that GOOG's membership starts on 2014-04-03.
# CORRECAO.md, item 1: Yahoo series under a member's old ticker that belong to ANOTHER security (the ticker was reused).
# Found by the independent replication (branch claude/godmode-replica, scripts/r_names.py, FOREIGN). build.py drops
# these series before anything else, so the member has no prices unless a rename applies (BBT -> TFC).
FOREIGN = {
    "PARA": "Parabolic Technologies (Paramount Global was PARA from 2022-02 to 2025-08)",
    "BBT": "Beacon Financial (BB&T is under TFC)",
    "EP": "Empire Petroleum (El Paso)",
    "CPWR": "Ocean Thermal Energy (Compuware)",
    "GENZ": "VanEck Digital Native Economy ETF (Genzyme)",
    "KG": "Kestrel Group (King Pharmaceuticals)",
    "SII": "Sprott (Smith International)",
    "SUN": "Sunoco LP (Sunoco Inc.)",
    "CCU": "Compania Cervecerias Unidas (Clear Channel)",
}


def chain(t):
    """t and the tickers it was renamed to, in order."""
    out = [t]
    while out[-1] in RENAMES and RENAMES[out[-1]] not in out:
        out.append(RENAMES[out[-1]])
    return out
