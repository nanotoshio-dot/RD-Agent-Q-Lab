# Independent replication: rename table, old ticker -> Yahoo ticker that holds the company's history.
# Sources: RENAMED_FROM / OLD_TICKER_DATA_CODE / MANUAL_ALIASES in rdagent/app/us_market_data.py (inverted where
# needed) and the later renames listed in experiments/godmode/FUNDACAO.md.
import os
REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
SUCCESSOR = {
    # RENAMED_FROM, inverted (old -> new)
    'BHGE': 'BKR', 'KORS': 'CPRI', 'DWDP': 'DD', 'TMK': 'GL', 'ARNC': 'HWM', 'JEC': 'J', 'HRS': 'LHX',
    'PX': 'LIN', 'CTL': 'LUMN', 'SYMC': 'GEN', 'HCP': 'DOC', 'PEAK': 'DOC', 'UTX': 'RTX', 'BBT': 'TFC',
    # OLD_TICKER_DATA_CODE
    'CSC': 'DXC', 'DPS': 'KDP', 'DV': 'ATGE', 'JDSU': 'VIAV', 'SAI': 'LDOS', 'WYN': 'WYND',
    # MANUAL_ALIASES
    'FI': 'FISV',
    # FUNDACAO.md later renames
    'FB': 'META', 'ANTM': 'ELV', 'DISCA': 'WBD', 'FBHS': 'FBIN', 'COG': 'CTRA', 'WLTW': 'WTW', 'ABC': 'COR',
    'RE': 'EG', 'PKI': 'RVTY', 'FLT': 'CPAY', 'HFC': 'DINO', 'ADS': 'BFH', 'GPS': 'GAP', 'BLL': 'BALL',
    'CDAY': 'DAY', 'LB': 'BBWI', 'NLOK': 'GEN',
}
# Spans that need a date rule (comments in us_market_data.py, applied to the fja05680 file):
#  IR  member days before 2020-03-03 are the old Ingersoll Rand, whose prices Yahoo keeps under TT (Trane
#      Technologies); from that day IR is the new company (ex Gardner Denver) with its own series.
#  TT  member days before 2020-03-03 (2002-2008) are the old Trane / American Standard: no prices.
DATED = {  # ticker: (cut day, code for member days before the cut, code from the cut on); None = no prices
    'IR': ('2020-03-03', 'TT', 'IR'),
    'TT': ('2020-03-03', None, 'TT'),
}
# Yahoo series under a member's old ticker that belong to ANOTHER security (the ticker was reused). Found by my own
# audit of the first run (resultados/v1_com_series_alheias): name in Yahoo's meta, first trade date, wild returns.
# They are dropped, so the member has no prices unless a rename applies (BBT -> TFC).
FOREIGN = {
    'PARA': 'Parabolic Technologies (Paramount Global was PARA 2022-2025; its own history is not on Yahoo)',
    'BBT': 'Beacon Financial (BB&T is under TFC)',
    'EP': 'Empire Petroleum (El Paso left in 2012)',
    'CPWR': 'Ocean Thermal Energy (Compuware)',
    'GENZ': 'VanEck Digital Native Economy ETF (Genzyme)',
    'KG': 'Kestrel Group (King Pharmaceuticals)',
    'SII': 'Sprott (Smith International)',
    'SUN': 'Sunoco LP (Sunoco Inc.)',
    'CCU': 'Compania Cervecerias Unidas (Clear Channel)',
}
