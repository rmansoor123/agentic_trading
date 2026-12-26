"""The ETF one would trade for each industry. One fund a theme. An industry with no fund of its own gets the
nearest one, so the page shows how well each fund follows it (`fit`: correlation over a year; under WEAK_FIT it is no stand-in)."""
from __future__ import annotations

WEAK_FIT = 0.60
# ticker: (name, sector, industries it stands for)
ETFS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "SMH": ("Semiconductors", "Technology", ("Semiconductors", "Semiconductor Equipment & Materials")),
    "IGV": ("Software", "Technology", ("Software - Application", "Software - Infrastructure")),
    "CIBR": ("Cybersecurity", "Technology", ()),
    "XLK": ("Technology", "Technology", ("Computer Hardware", "Consumer Electronics", "Communication Equipment", "Electronic Components", "Scientific & Technical Instruments", "Information Technology Services", "Electronics & Computer Distribution")),
    "TAN": ("Solar", "Technology", ("Solar",)),
    "XLC": ("Communication services", "Communication Services", ("Entertainment", "Broadcasting", "Electronic Gaming & Multimedia", "Advertising Agencies", "Publishing")),
    "FDN": ("Internet", "Communication Services", ("Internet Content & Information", "Internet Retail")),
    "IYZ": ("Telecom", "Communication Services", ("Telecom Services",)),
    "XLY": ("Consumer discretionary", "Consumer Cyclical", ("Restaurants", "Auto Manufacturers", "Auto Parts", "Leisure", "Resorts & Casinos", "Gambling", "Lodging", "Travel Services", "Luxury Goods", "Recreational Vehicles", "Personal Services")),
    "XRT": ("Retail", "Consumer Cyclical", ("Specialty Retail", "Apparel Retail", "Auto & Truck Dealerships", "Home Improvement Retail", "Footwear & Accessories", "Apparel Manufacturing")),
    "ITB": ("Homebuilders", "Consumer Cyclical", ("Residential Construction", "Furnishings, Fixtures & Appliances")),
    "XLP": ("Consumer staples", "Consumer Defensive", ("Beverages - Brewers", "Beverages - Non-Alcoholic", "Beverages - Wineries & Distilleries", "Confectioners", "Discount Stores", "Food Distribution", "Grocery Stores", "Household & Personal Products", "Packaged Foods", "Tobacco")),
    "MOO": ("Agribusiness", "Consumer Defensive", ("Farm Products", "Agricultural Inputs")),
    "XLE": ("Energy", "Energy", ("Oil & Gas Integrated",)),
    "XOP": ("Oil and gas producers", "Energy", ("Oil & Gas E&P",)),
    "OIH": ("Oil services", "Energy", ("Oil & Gas Equipment & Services", "Oil & Gas Drilling")),
    "CRAK": ("Refiners", "Energy", ("Oil & Gas Refining & Marketing",)),
    "MLPX": ("Pipelines", "Energy", ("Oil & Gas Midstream",)),
    "URA": ("Uranium", "Energy", ("Uranium",)),
    "XLF": ("Financials", "Financial Services", ("Credit Services", "Financial Conglomerates", "Financial Data & Stock Exchanges")),
    "KRE": ("Regional banks", "Financial Services", ("Banks - Regional",)),
    "KBE": ("Banks", "Financial Services", ("Banks - Diversified",)),
    "KIE": ("Insurance", "Financial Services", ("Insurance - Diversified", "Insurance - Life", "Insurance - Property & Casualty", "Insurance - Reinsurance", "Insurance - Specialty", "Insurance Brokers")),
    "IAI": ("Brokers and exchanges", "Financial Services", ("Capital Markets", "Investment Banking & Investment Services", "Asset Management")),
    "REM": ("Mortgage REITs", "Financial Services", ("REIT - Mortgage", "Mortgage Finance")),
    "XLV": ("Healthcare", "Healthcare", ("Diagnostics & Research", "Medical Distribution", "Health Information Services", "Pharmaceutical Retailers")),
    "XBI": ("Biotech", "Healthcare", ("Biotechnology",)),
    "PPH": ("Drug makers", "Healthcare", ("Drug Manufacturers - General", "Drug Manufacturers - Specialty & Generic")),
    "IHI": ("Medical devices", "Healthcare", ("Medical Devices", "Medical Instruments & Supplies")),
    "IHF": ("Health insurers and hospitals", "Healthcare", ("Healthcare Plans", "Medical Care Facilities")),
    "XLI": ("Industrials", "Industrials", ("Specialty Industrial Machinery", "Farm & Heavy Construction Machinery", "Conglomerates", "Industrial Distribution", "Tools & Accessories", "Metal Fabrication", "Business Equipment & Supplies", "Specialty Business Services", "Consulting Services", "Staffing & Employment Services", "Security & Protection Services", "Rental & Leasing Services", "Waste Management", "Pollution & Treatment Controls")),
    "ITA": ("Aerospace and defense", "Industrials", ("Aerospace & Defense",)),
    "IYT": ("Transport", "Industrials", ("Trucking", "Railroads", "Integrated Freight & Logistics")),
    "JETS": ("Airlines", "Industrials", ("Airlines", "Airports & Air Services")),
    "BOAT": ("Shipping", "Industrials", ("Marine Shipping",)),
    "PAVE": ("Infrastructure builders", "Industrials", ("Engineering & Construction", "Building Products & Equipment")),
    "GRID": ("Electrical equipment and grid", "Industrials", ("Electrical Equipment & Parts", "Utilities - Independent Power Producers")),
    "XLB": ("Materials", "Basic Materials", ("Chemicals", "Specialty Chemicals", "Building Materials", "Packaging & Containers")),
    "XME": ("Metals and mining", "Basic Materials", ("Steel", "Other Industrial Metals & Mining", "Coking Coal")),
    "GDX": ("Gold miners", "Basic Materials", ("Gold", "Other Precious Metals & Mining")),
    "SIL": ("Silver miners", "Basic Materials", ("Silver",)),
    "COPX": ("Copper miners", "Basic Materials", ("Copper",)),
    "XLU": ("Utilities", "Utilities", ("Utilities - Diversified", "Utilities - Regulated Electric", "Utilities - Regulated Gas", "Utilities - Regulated Water")),
    "ICLN": ("Clean energy", "Utilities", ("Utilities - Renewable",)),
    "XLRE": ("Real estate", "Real Estate", ("REIT - Diversified", "REIT - Healthcare Facilities", "REIT - Hotel & Motel", "REIT - Industrial", "REIT - Office", "REIT - Residential", "REIT - Retail", "REIT - Specialty", "Real Estate - Development", "Real Estate Services")),
}
# whole-market funds: shown next to the industry funds, but not in the pair trades, whose test covered industry funds only
INDEX_FUNDS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "MDY": ("S&P MidCap 400", "Index funds", ()),
    "IWM": ("Russell 2000, small caps", "Index funds", ()),
    "QQQ": ("Nasdaq 100", "Index funds", ()),
    "QQQM": ("Nasdaq 100, lower fee", "Index funds", ()),
    "QQQI": ("Nasdaq 100, option income", "Index funds", ()),
    "SPMO": ("S&P 500 momentum", "Index funds", ()),
}
ALL = {**INDEX_FUNDS, **ETFS}
BY_INDUSTRY = {i: t for t, (_, _, inds) in ETFS.items() for i in inds}
