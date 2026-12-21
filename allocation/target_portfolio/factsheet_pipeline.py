"""
Athénée Lazarus Alpha AMC — Institutional Factsheet & Reporting Pipeline
========================================================================
External production module for generating publication-grade LaTeX PDF factsheets
for the Athénée Lazarus Alpha Actively Managed Certificate (ISIN: CH1591479816),
issued by AIS PCC Limited (Guernsey) and managed by Athénée Investment SA (Geneva).

Outputs generated per run (with unified sortable timestamp YYYYMMDD_HHMMSS):
  1. Full Institutional Factsheet (Multi-page):
       - Page 1: Executive Overview, Simulated Net Monthly Returns Matrix,
                 Performance & Market Diagnostics (vs. S&P 500), Growth & Crisis Chart
       - Page 2: Target Portfolio Allocation & Strategy Profiles, Product Key Terms,
                 Fee Schedule & Service Providers (aligned with Indicative Termsheet)
       - Page 3: Underlying Strategy Quantitative Statistics & Correlation Matrix
       - Page 4: Stress-Testing (Worst 10% SPX Months) & Annual Strategy Attribution
       - Page 5: Portfolio Weighting Methodologies, Sign Transitions & Beta Scatter
       - Page 6: Important Disclosures, Risk Factors, Selling Restrictions & Legal Notice
  2. Executive Factsheet One-Pager (2 pages — Boothbay/Daoyi style):
       - Page 1: Target KPIs, Monthly Returns Matrix, Performance & Market Analysis,
                 Product Key Terms & Parties Overview
       - Page 2: Important Disclosures, Risk Factors, Selling Restrictions & Legal Notice

Archiving & Distribution (Symmetrical Local & Google Drive Structure):
  - Local working directories: `report/lazarus/` and `report/lazarus_admin/`
  - Local history archive (`report/factsheet_history/`) & Google Drive (`Presentation_Final_Product/`):
      ├── latest/
      │   ├── Athenee_Lazarus_Alpha_Factsheet.pdf
      │   └── Athenee_Lazarus_Alpha_Factsheet_OnePager.pdf
      ├── history/
      │   ├── factsheet/Athenee_Lazarus_Alpha_Factsheet_<TIMESTAMP>.pdf
      │   └── one_pager/Athenee_Lazarus_Alpha_Factsheet_OnePager_<TIMESTAMP>.pdf
      ├── logs/
      │   ├── run_log.csv
      │   └── run_<TIMESTAMP>.json
      └── legacy_archive/   (Google Drive: non-destructive archive of old loose files)

Compliance Note (IMA Clause 6.1(f) & Distribution Agreement Clause 6):
  Prior written/email approval from the Issuer (AIS PCC Limited) is required before
  external publication or distribution of any marketing material relating to the Product.
"""

from __future__ import annotations

import csv
import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.colors as mcolors
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import statsmodels.api as sm


# ---------------------------------------------------------------------------
# Paths & Institutional Constants
# ---------------------------------------------------------------------------
THIS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = THIS_DIR.parent.parent
DEFAULT_DATA_PATH = PROJECT_ROOT / "data" / "concat_hf_data.csv"
DEFAULT_REPORT_DIR = PROJECT_ROOT / "report" / "lazarus"
DEFAULT_ADMIN_REPORT_DIR = PROJECT_ROOT / "report" / "lazarus_admin"
DEFAULT_HISTORY_DIR = PROJECT_ROOT / "report" / "factsheet_history"
DEFAULT_LOGO_PATH = PROJECT_ROOT / "third_party_marketing" / "athenee_logo.png"
FALLBACK_LOGO_PATH = (
    PROJECT_ROOT / "report" / "educational" / "educational_easier" / "athenee_logo.png"
)
DEFAULT_GDRIVE_DIR = Path(
    "/Users/arthurdhonneur/Library/CloudStorage/"
    "GoogleDrive-arthurdhonneur7@gmail.com/My Drive/Athenee/"
    "Hedge Fund Related/Lazarus AMC/Presentation_Final_Product"
)

# Athénée Institutional Palette — Strictly Darker Blue & Black (Zero Gold)
COLOR_BLACK = "#12161C"        # Crisp Editorial Ink Black
COLOR_PRIMARY = "#12161C"      # Alias kept for backward compatibility
COLOR_BLUE = "#0E2547"         # Deep Midnight Institutional Blue
COLOR_ACCENT = "#0E2547"       # Alias kept for backward compatibility
COLOR_MID_BLUE = "#2B5284"     # Secondary Steel Blue (same hue family)
COLOR_LIGHT_BLUE = "#6D94C4"   # Soft Ice Blue (charts only)
COLOR_SLATE = "#4B5563"        # Clean Dark Charcoal Slate
COLOR_LIGHT_SLATE = "#9CA3AF"  # Subtle Muted Axis Grey
COLOR_GRID = "#E5E7EB"         # Ultra-Light Chart Gridline
COLOR_POS = "#16A34A"          # Lively Institutional Green (Monthly Matrix)
COLOR_NEG = "#DC2626"          # Crisp Institutional Red (Monthly Matrix)

# Cohesive Deep Blue & Black/Graphite multi-series editorial cycle (zero rainbow / zero gold;
# Ink Black #12161C is reserved exclusively for the S&P 500 benchmark)
STRATEGY_PALETTE = [
    "#0E2547",  # Deep Midnight Blue
    "#1F477A",  # Royal Navy Blue
    "#3B6EA8",  # Medium Horizon Blue
    "#719CCB",  # Pale Slate Blue
    "#AEC8E4",  # Ice Blue
    "#4B5563",  # Slate Charcoal (distinct from S&P 500 Ink Black)
    "#737D8C",  # Medium Cool Grey
    "#A3ACB8",  # Light Pewter
    "#081830",  # Darkest Navy
    "#2D5C96",  # Cobalt Blue
    "#5E6978",  # Steel Graphite
    "#C4CCD6",  # Silver Slate
]

# Built-in Institutional Visual Themes (all strictly Darker Blue + Black + White)
FACTSHEET_THEMES: Dict[str, Dict[str, Any]] = {
    "swiss_blue": {
        "description": "Swiss International sans-serif (Helvetica Neue), Deep Midnight Blue headers & Ink Black rules.",
        "header_bar_rgb": "14, 37, 71",      # Deep Midnight Institutional Blue (#0E2547)
        "accent_rgb": "14, 37, 71",          # Deep Midnight Institutional Blue
        "ink_rgb": "18, 22, 28",             # Crisp Ink Black (#12161C)
        "rule_rgb": "214, 220, 228",         # Fine Hairline Divider (#D6DCE4)
        "tint_rgb": "244, 247, 251",         # Barely-there Blue Tint (#F4F7FB)
        "muted_rgb": "75, 85, 99",           # Clean Charcoal for Footers (#4B5563)
        "title_font": "Helvetica Neue",
        "body_font": "Helvetica Neue",
        "serif_titles": False,
    },
    "geneva_serif": {
        "description": "Geneva private-bank pairing: Baskerville serif titles with Helvetica Neue tabular data.",
        "header_bar_rgb": "14, 37, 71",      # Deep Midnight Institutional Blue (#0E2547)
        "accent_rgb": "14, 37, 71",          # Deep Midnight Institutional Blue
        "ink_rgb": "18, 22, 28",             # Crisp Ink Black (#12161C)
        "rule_rgb": "214, 220, 228",         # Fine Hairline Divider
        "tint_rgb": "244, 247, 251",         # Barely-there Blue Tint
        "muted_rgb": "75, 85, 99",           # Clean Charcoal for Footers
        "title_font": "Baskerville",
        "body_font": "Helvetica Neue",
        "serif_titles": True,
    },
    "black_editorial": {
        "description": "Ultra-minimal Ink Black headers with Deep Midnight Blue structural rules and key accents.",
        "header_bar_rgb": "18, 22, 28",      # Crisp Ink Black (#12161C)
        "accent_rgb": "14, 37, 71",          # Deep Midnight Institutional Blue (#0E2547)
        "ink_rgb": "18, 22, 28",             # Crisp Ink Black
        "rule_rgb": "214, 220, 228",         # Fine Hairline Divider
        "tint_rgb": "244, 247, 251",         # Barely-there Blue Tint
        "muted_rgb": "75, 85, 99",           # Clean Charcoal for Footers
        "title_font": "Helvetica Neue",
        "body_font": "Helvetica Neue",
        "serif_titles": False,
    },
}


# ---------------------------------------------------------------------------
# Verified Legal & Product Metadata (Indicative Termsheet + IMA + website)
# ---------------------------------------------------------------------------
PRODUCT_METADATA: Dict[str, str] = {
    "product_name": "Athénée Lazarus Alpha",
    "product_subtitle": "Actively Managed Certificate (AMC) — Multi-Strategy Uncorrelated Alpha",
    "sspa_type": "Dynamic Tracker-Certificate (SSPA Code 1300)",
    "isin": "CH1591479816",
    "valoren": "159147981",
    "currency": "USD",
    "issue_price": "USD 100",
    "total_amount": "Up to USD 10,000,000 (100,000 units, reopening clause)",
    "min_trade_size": "100 Certificates (multiples of 1 thereafter)",
    "issue_date": "22 December 2026",
    "maturity": "Open-ended (Not Listed / Private Placement)",
    "lock_up": "6 months from Issue Date",
    "liquidity": "Quarterly (best-effort, 60-day notice, 25 bps buy/sell)",
    "management_fee": "0.00% p.a. (2027); 0.50% p.a. (from 2028)",
    "running_fee": "0.50% p.a.",
    "performance_fee": "20% with High-Water Mark (quarterly)",
    "leverage_cap": "Up to 500% (per Termsheet)",
    "issuer": "AIS PCC Limited (Reg. No. 68802, Guernsey)",
    "issuer_cell": "Athénée Lazarus Alpha Protected Cell",
    "issuer_address": "Suite 6, Provident House, Havilland Street, St. Peter Port, GY1 2QE Guernsey",
    "issuer_email": "Securitization@aisfg.com",
    "base_prospectus_date": "29 June 2021",
    "final_terms_date": "22 December 2026",
    "administrator": "Albecq Trust Company Limited (Guernsey)",
    "calculation_agent": "AIS PCC Limited (Guernsey)",
    "paying_agent": "European Depositary Bank SA (Luxembourg)",
    "custodian_broker": "Swissquote Bank Ltd (Gland, Switzerland)",
    "clearing": "SIX SIS AG (Olten, Switzerland)",
    "investment_manager": "Athénée Investment SA",
    "im_uid": "CHE-287.340.752",
    "im_finma_reg": "1237",
    "im_so": "SO-FIT",
    "im_address": "Quai des Bergues 23, CH-1201 Geneva, Switzerland",
    "im_website": "www.athenee-investment.com",
    "portfolio_manager": "Arthur Dhonneur",
    "contact_email": "arthur.dhonneur@athenee-investment.com",
    "governing_law": "Swiss Law / Courts of Geneva",
    "target_strategies": "9–15 Uncorrelated Sleeves",
    "target_return": "~20% Net p.a. Target",
    "target_vol": "~5% Ann. Vol Target",
    "target_mdd": "<5% Max DD Target",
}


# ---------------------------------------------------------------------------
# Strategy Naming & Anonymized Institutional Descriptions (IP-Protected)
# ---------------------------------------------------------------------------
DEFAULT_FUND_QUALIFICATIONS: Dict[str, str] = {
    "quantstream": "Quant Commodity Volatility",
    "m1": "Digital Asset Carry Trade",
    "vadantia": "Quant FX & Precious Metals",
    "enko": "African Sovereign Fixed Income",
    "arr": "Quantamental Equity Trading",
    "r_squared": "Dividend & Index Futures Arbitrage",
    "shiprock": "Distressed Corporate Credit",
    "smithson": "Systematic Multi-Asset",
    "26_miles": "Quant Indian Medium-Frequency",
    "adar1": "Biotech Event-Driven",
    "grasshoper": "Quantitative High-Frequency",
    "wizard_quant": "China Equity Market Neutral",
    "h3im": "FX Swap Arbitrage",
    "sam_capital": "Systematic Global Macro",
    "counterpoint": "Crypto Multi-Pair Market Making",
    "hypernova": "Discretionary Global Macro",
    "eltican": "Crypto Long/Short Market Neutral",
    "eltican_2x": "Crypto Long/Short Market Neutral (2x)",
    "qlumina_dubai": "Systematic Alpha Sleeve 1",
    "qlumina_miami": "Systematic Alpha Sleeve 2",
    "qlumina_zurich": "Systematic Alpha Sleeve 3",
    "qlumina_kiruna": "Systematic Alpha Sleeve 4",
    "zavara": "BTC Options Market Making",
    "north_fork_fund": "CFD Structural Arbitrage",
    "falcon_multistrat": "Multi-Strategy First-Loss Platform",
}

DEFAULT_FUND_SHORT_NAMES: Dict[str, str] = {
    "quantstream": "Quant Comm. Vol",
    "m1": "Crypto Carry",
    "vadantia": "Quant FX & Metals",
    "enko": "African Sov. FI",
    "arr": "Equity Trading",
    "r_squared": "Futures Arb",
    "shiprock": "Distressed Debt",
    "smithson": "Syst. Multi-Asset",
    "26_miles": "Quant Indian MFT",
    "adar1": "Biotech Focus",
    "grasshoper": "Quant HFT",
    "wizard_quant": "China Equity MN",
    "h3im": "FX Swap Arb",
    "sam_capital": "Quant Global Macro",
    "counterpoint": "Crypto Market Making",
    "hypernova": "Discretionary Macro",
    "eltican": "Crypto L/S MN",
    "eltican_2x": "Crypto L/S MN (2x)",
    "qlumina_dubai": "Systematic 1",
    "qlumina_miami": "Systematic 2",
    "qlumina_zurich": "Systematic 3",
    "qlumina_kiruna": "Systematic 4",
    "zavara": "BTC Options MM",
    "north_fork_fund": "CFD Arbitrage",
    "falcon_multistrat": "Multi-Strat First Loss",
}

DEFAULT_FUND_DESCRIPTIONS: Dict[str, str] = {
    "m1": (
        "Market-neutral digital asset carry strategy capturing persistent funding-rate "
        "and basis dislocations with strict delta hedging."
    ),
    "vadantia": (
        "High-velocity quantitative trading across G10 FX and precious metals, executing "
        "multiple intraday signals with tight drawdown controls."
    ),
    "enko": (
        "African sovereign fixed income strategy capturing onshore-offshore pricing "
        "inefficiencies and hold-to-maturity yield spreads."
    ),
    "wizard_quant": (
        "Strictly quantitative China A-shares equity market-neutral sleeve balancing "
        "statistical alpha with sector and factor neutrality."
    ),
    "arr": (
        "Quantamental equity and macro trading sleeve targeting asymmetric upside "
        "opportunities under disciplined stop-loss risk governance."
    ),
    "r_squared": (
        "Relative-value arbitrage across equity index futures and dividend futures, "
        "isolating structural term-structure mispricings."
    ),
    "shiprock": (
        "Event-driven distressed corporate credit strategy focused on complex "
        "restructurings and special situations."
    ),
    "grasshoper": (
        "Singapore-based high-frequency market making across liquid Asian and global "
        "venues via a scalable commingled quantitative infrastructure."
    ),
    "26_miles": (
        "India-focused medium-frequency quantitative multi-asset strategy (2–3 hour "
        "average holding period) operated by former proprietary desk specialists."
    ),
    "quantstream": (
        "Systematic volatility-selling strategy diversified across 150+ commodity "
        "underlyings with over two decades of execution experience."
    ),
    "sam_capital": (
        "Systematic global macro program emphasizing cross-asset trend and mean-reversion "
        "signals with dynamic risk-budgeting overlays."
    ),
    "h3im": (
        "Systematic G10 and emerging-market FX swap arbitrage harvesting short-dated "
        "cross-currency funding dislocations with minimal directional beta."
    ),
    "north_fork_fund": (
        "Structural CFD pricing and financing arbitrage capturing persistent broker and "
        "exchange spread anomalies under tightly hedged market-neutral exposure."
    ),
    "counterpoint": (
        "Automated multi-pair digital asset market making capturing bid-ask spreads and "
        "short-horizon order-book imbalances across major liquid venues."
    ),
    "eltican": (
        "Quantitative long/short market-neutral pair trading across liquid digital assets, "
        "targeting idiosyncratic relative-value dispersion with zero net beta."
    ),
    "eltican_2x": (
        "Levered (2x) quantitative long/short market-neutral pair trading across liquid "
        "digital assets, targeting idiosyncratic relative-value dispersion with zero net beta."
    ),
    "qlumina_dubai": (
        "Systematic multi-signal quantitative alpha sleeve operating across liquid global "
        "futures and FX markets with strict risk-parity volatility targeting."
    ),
    "qlumina_miami": (
        "Systematic short-to-medium horizon quantitative alpha sleeve exploiting cross-market "
        "microstructure and statistical mean-reversion inefficiencies."
    ),
    "qlumina_zurich": (
        "Systematic market-neutral quantitative pod combining orthogonal statistical signals "
        "with disciplined drawdown and factor-exposure controls."
    ),
    "qlumina_kiruna": (
        "Systematic absolute-return quantitative sleeve capturing persistent cross-asset "
        "dispersion with low correlation to traditional risk premia."
    ),
    "hypernova": (
        "Discretionary global macro mandate expressing asymmetric views across rates, "
        "FX, commodities, and equity indices with active tail-risk management."
    ),
    "zavara": (
        "Systematic Bitcoin options market making and volatility surface arbitrage, "
        "monetizing implied-versus-realized volatility spreads under delta-hedged controls."
    ),
    "falcon_multistrat": (
        "Diversified multi-strategy allocation structured with a first-loss risk-transfer "
        "buffer, enhancing downside protection across uncorrelated underlying pods."
    ),
    "smithson": (
        "Systematic multi-asset absolute-return strategy combining orthogonal statistical "
        "signals across equities, fixed income, currencies, and commodities."
    ),
}


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------
def _find_tex_binary(name: str) -> Optional[str]:
    """Locate a TeX engine executable (`xelatex` or `pdflatex`) on macOS/Linux."""
    candidate = shutil.which(name)
    if candidate:
        return candidate
    for path in [
        f"/Library/TeX/texbin/{name}",
        f"/usr/local/bin/{name}",
        f"/opt/homebrew/bin/{name}",
        f"/usr/bin/{name}",
    ]:
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None


def find_pdflatex() -> Optional[str]:
    """Locate `pdflatex` executable on macOS/Linux."""
    return _find_tex_binary("pdflatex")


def find_xelatex() -> Optional[str]:
    """Locate `xelatex` executable on macOS/Linux."""
    return _find_tex_binary("xelatex")


def find_latex_engine(prefer_xelatex: bool = True) -> Tuple[str, str]:
    """Return `(engine_name, binary_path)`, preferring XeLaTeX for crisp institutional typography."""
    if prefer_xelatex:
        xe = find_xelatex()
        if xe:
            return ("xelatex", xe)
    pdf = find_pdflatex()
    if pdf:
        return ("pdflatex", pdf)
    raise RuntimeError(
        "Neither `xelatex` nor `pdflatex` executable was found on PATH or standard TeX locations."
    )


def escape_latex(text: Any) -> str:
    """Safely escape special LaTeX characters for plain prose and table cells."""
    if text is None:
        return ""
    s = str(text)
    # Escape backslash first if present
    replacements = [
        ("\\", r"\textbackslash{}"),
        ("&", r"\&"),
        ("%", r"\%"),
        ("$", r"\$"),
        ("#", r"\#"),
        ("_", r"\_"),
        ("{", r"\{"),
        ("}", r"\}"),
        ("~", r"\textasciitilde{}"),
        ("^", r"\textasciicircum{}"),
    ]
    for old, new in replacements:
        s = s.replace(old, new)
    return s


def resolve_strategy_label(
    fund_key: str,
    mapping: Optional[Dict[str, str]],
    default_map: Dict[str, str],
) -> str:
    """Resolve clean, typo-corrected strategy label without exposing raw manager names."""
    raw = None
    if mapping and fund_key in mapping and mapping[fund_key]:
        raw = str(mapping[fund_key]).strip()
    if not raw or raw.lower() in {"generic strategy", ""}:
        raw = default_map.get(fund_key, fund_key.replace("_", " ").title())
    # Fix common typos from notebook dictionaries cleanly
    typo_fixes = {
        "Discretionnary": "Discretionary",
        "Marker Making": "Market Making",
        "FX Swap arbitrage": "FX Swap Arbitrage",
    }
    for bad, good in typo_fixes.items():
        raw = raw.replace(bad, good)
    return raw


def _copy_logo(target_dir: Path, logo_path: Optional[Path] = None) -> Optional[str]:
    """Copy Athénée logo PNG into the LaTeX build directory so pdflatex embeds it cleanly."""
    candidates = [p for p in [logo_path, DEFAULT_LOGO_PATH, FALLBACK_LOGO_PATH] if p is not None]
    for src in candidates:
        if src.exists():
            dst = target_dir / "athenee_logo.png"
            if src.resolve() != dst.resolve():
                shutil.copy2(src, dst)
            return "athenee_logo.png"
    return None


# ---------------------------------------------------------------------------
# Quantitative Statistics Engine (Single Source of Truth)
# ---------------------------------------------------------------------------
def compute_stats_raw(fund_ret: pd.Series, sp500_ret: pd.Series) -> Dict[str, Any]:
    """Compute raw numeric quantitative statistics for a return series vs. S&P 500."""
    c_idx = fund_ret.dropna().index.intersection(sp500_ret.dropna().index)
    f_align = fund_ret.loc[c_idx].astype(float)
    s_align = sp500_ret.loc[c_idx].astype(float)

    n_months = len(f_align)
    if n_months == 0:
        return {}

    n_years = n_months / 12.0
    cum_wealth = (1.0 + f_align).cumprod()
    cum_ret = float(cum_wealth.iloc[-1] - 1.0)
    cagr = float(cum_wealth.iloc[-1] ** (1.0 / n_years) - 1.0) if cum_wealth.iloc[-1] > 0 else np.nan
    ann_mean = float(f_align.mean() * 12.0)
    std = float(f_align.std(ddof=1) * np.sqrt(12.0)) if n_months > 1 else np.nan
    proxy_sharpe = ann_mean / std if (pd.notna(std) and std > 0) else np.nan

    # Sortino ratio (downside deviation vs 0% target)
    downside = np.minimum(f_align.values, 0.0)
    downside_dev = float(np.sqrt(np.mean(downside ** 2)) * np.sqrt(12.0))
    sortino = ann_mean / downside_dev if downside_dev > 0 else np.nan

    peak = cum_wealth.cummax()
    drawdowns = (cum_wealth - peak) / peak
    mdd = float(drawdowns.min())
    calmar = cagr / abs(mdd) if (pd.notna(cagr) and mdd < 0) else np.nan

    pos_months = float((f_align > 0).sum() / n_months * 100.0)
    best_month = float(f_align.max())
    worst_month = float(f_align.min())

    s_pos = s_align > 0
    s_neg = s_align < 0
    up_capture = (
        float(f_align[s_pos].mean() / s_align[s_pos].mean())
        if s_pos.sum() > 0 and s_align[s_pos].mean() != 0
        else np.nan
    )
    down_capture = (
        float(f_align[s_neg].mean() / s_align[s_neg].mean())
        if s_neg.sum() > 0 and s_align[s_neg].mean() != 0
        else np.nan
    )
    crisis_hit = (
        float((f_align[s_neg] > 0).sum() / s_neg.sum() * 100.0)
        if s_neg.sum() > 0
        else np.nan
    )

    corr = float(f_align.corr(s_align)) if n_months > 1 else np.nan
    alpha, alpha_t, beta = np.nan, np.nan, np.nan
    if n_months > 2 and s_align.std() > 0:
        X = sm.add_constant(s_align)
        model = sm.OLS(f_align, X).fit()
        alpha = float(model.params.iloc[0] * 12.0)
        alpha_t = float(model.tvalues.iloc[0])
        beta = float(model.params.iloc[1])

    return {
        "cagr": cagr,
        "cum_ret": cum_ret,
        "ann_mean": ann_mean,
        "std": std,
        "proxy_sharpe": proxy_sharpe,
        "sortino": sortino,
        "mdd": mdd,
        "calmar": calmar,
        "pos_months": pos_months,
        "best_month": best_month,
        "worst_month": worst_month,
        "up_capture": up_capture,
        "down_capture": down_capture,
        "crisis_hit": crisis_hit,
        "alpha": alpha,
        "alpha_t": alpha_t,
        "beta": beta,
        "corr": corr,
        "n_months": n_months,
        "start_date": f_align.index.min(),
        "end_date": f_align.index.max(),
    }


def format_stats_dict(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Convert raw quantitative metrics into clean formatted strings for CSV & LaTeX."""
    if not raw:
        return {}

    def pct(v: Any, digits: int = 2) -> str:
        return f"{v * 100:.{digits}f}%" if pd.notna(v) else "--"

    def num(v: Any, digits: int = 2) -> str:
        return f"{v:.{digits}f}" if pd.notna(v) else "--"

    alpha_str = (
        f"{raw['alpha']*100:.2f}% ({raw['alpha_t']:.2f})"
        if pd.notna(raw.get("alpha")) and pd.notna(raw.get("alpha_t"))
        else "--"
    )
    return {
        "CAGR": pct(raw.get("cagr")),
        "Cum Return": pct(raw.get("cum_ret")),
        "Std": pct(raw.get("std")),
        "Proxy Sharpe": num(raw.get("proxy_sharpe")),
        "Sortino": num(raw.get("sortino")),
        "MDD": pct(raw.get("mdd")),
        "Calmar": num(raw.get("calmar")),
        "Pos Months": f"{raw['pos_months']:.1f}%" if pd.notna(raw.get("pos_months")) else "--",
        "Best Month": pct(raw.get("best_month")),
        "Worst Month": pct(raw.get("worst_month")),
        "Crisis Hit Rate": f"{raw['crisis_hit']:.1f}%" if pd.notna(raw.get("crisis_hit")) else "--",
        "Up Capture": num(raw.get("up_capture")),
        "Down Capture": num(raw.get("down_capture")),
        "Alpha": pct(raw.get("alpha")),
        "Alpha t-stat": num(raw.get("alpha_t")),
        "Alpha (t-stat)": alpha_str,
        "Beta": num(raw.get("beta")),
        "Corr SP500": num(raw.get("corr")),
        "N Months": int(raw.get("n_months", 0)),
    }


def build_monthly_matrix(
    port_series: pd.Series,
    df_funds_alloc: pd.DataFrame,
) -> Tuple[pd.DataFrame, Dict[Tuple[int, int], Tuple[int, int]], Dict[int, Tuple[int, int]]]:
    """Build Year x Month + YTD return matrix and positive-fund breadth counts."""
    ret_monthly = port_series.dropna().copy()
    ret_monthly.index = pd.to_datetime(ret_monthly.index)
    grouped = ret_monthly.groupby([ret_monthly.index.year, ret_monthly.index.month]).sum()
    monthly_df = grouped.unstack()
    for m in range(1, 13):
        if m not in monthly_df.columns:
            monthly_df[m] = np.nan
    monthly_df = monthly_df.sort_index(axis=1)
    monthly_df["YTD"] = (1.0 + monthly_df.fillna(0.0)).prod(axis=1) - 1.0

    # Positive active funds / total active funds
    common_alloc_idx = df_funds_alloc.index.intersection(ret_monthly.index)
    df_alloc_m = df_funds_alloc.loc[common_alloc_idx].copy()
    df_alloc_m.index = pd.to_datetime(df_alloc_m.index)

    pos_active_monthly: Dict[Tuple[int, int], Tuple[int, int]] = {}
    for dt, f_row in df_alloc_m.iterrows():
        n_act = int(f_row.notna().sum())
        n_pos = int((f_row > 0).sum())
        pos_active_monthly[(dt.year, dt.month)] = (n_pos, n_act)

    pos_active_ytd: Dict[int, Tuple[int, int]] = {}
    for yr, yr_df in df_alloc_m.groupby(df_alloc_m.index.year):
        active_cols = yr_df.columns[yr_df.notna().any(axis=0)]
        n_act_yr = len(active_cols)
        yr_rets = (1.0 + yr_df[active_cols].fillna(0.0)).prod(axis=0) - 1.0
        n_pos_yr = int((yr_rets > 0).sum())
        pos_active_ytd[int(yr)] = (n_pos_yr, n_act_yr)

    return monthly_df, pos_active_monthly, pos_active_ytd


# ---------------------------------------------------------------------------
# Publication-Grade Vector Chart Generator (Athénée Institutional Styling)
# ---------------------------------------------------------------------------
def _apply_institutional_style() -> None:
    """Configure matplotlib rcParams for crisp, white-background Blue & Black Swiss charts."""
    plt.rcParams.update(
        {
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "axes.edgecolor": "#12161C",
            "axes.linewidth": 0.75,
            "axes.grid": True,
            "grid.color": COLOR_GRID,
            "grid.linestyle": "-",
            "grid.linewidth": 0.5,
            "grid.alpha": 0.85,
            "axes.axisbelow": True,
            "font.family": "sans-serif",
            "font.sans-serif": ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"],
            "axes.titlesize": 10.8,
            "axes.titleweight": "medium",
            "axes.titlecolor": COLOR_BLACK,
            "axes.labelsize": 9.0,
            "axes.labelcolor": COLOR_BLACK,
            "xtick.color": COLOR_BLACK,
            "ytick.color": COLOR_BLACK,
            "xtick.labelsize": 8.2,
            "ytick.labelsize": 8.2,
            "legend.frameon": False,
            "legend.fontsize": 8.2,
        }
    )


def generate_report_charts(
    df_funds_full: pd.DataFrame,
    df_funds_alloc: pd.DataFrame,
    all_portfolios_df: pd.DataFrame,
    sp500: pd.Series,
    selected_funds: List[str],
    fund_short_names: Optional[Dict[str, str]],
    out_dir: Path,
    primary_portfolio_col: str = "6-Month Reb Initial Alloc",
) -> Dict[str, Path]:
    """Generate clean, strictly Blue & Black vector PDF charts sized to never overflow LaTeX pages."""
    _apply_institutional_style()
    out_dir.mkdir(parents=True, exist_ok=True)
    saved: Dict[str, Path] = {}

    port_6m = all_portfolios_df[primary_portfolio_col].dropna()
    sp500_clean = sp500.dropna()
    common_idx = port_6m.index.intersection(sp500_clean.index)
    p_align = port_6m.loc[common_idx]
    s_align = sp500_clean.loc[common_idx]

    short_map = {
        f: resolve_strategy_label(f, fund_short_names, DEFAULT_FUND_SHORT_NAMES)
        for f in selected_funds
    }

    # ------------------------------------------------------------------
    # 1. Combined Growth of $100 + Worst 20% S&P 500 Months (Page 1)
    # ------------------------------------------------------------------
    cum_p = 100.0 * (1.0 + p_align).cumprod()
    cum_s = 100.0 * (1.0 + s_align).cumprod()

    q20 = s_align.quantile(0.20)
    worst20 = pd.DataFrame({"sp500": s_align, "lazarus": p_align})
    worst20 = worst20[worst20["sp500"] <= q20].sort_values("sp500", ascending=True) * 100.0

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 3.80), gridspec_kw={"width_ratios": [1.05, 1.0]})

    # Left panel: Cumulative Growth (Blue vs Black)
    ax1.plot(cum_p.index, cum_p.values, label="Athénée Lazarus Alpha (Sim. Net)", color=COLOR_BLUE, linewidth=2.1)
    ax1.fill_between(cum_p.index, 100.0, cum_p.values, color=COLOR_BLUE, alpha=0.05)
    ax1.plot(cum_s.index, cum_s.values, label="S&P 500", color=COLOR_BLACK, linewidth=1.35, linestyle="--")
    ax1.axhline(100.0, color="#9CA3AF", linewidth=0.65, linestyle=":")
    ax1.set_title("Simulated Growth of USD 100 vs. S&P 500", pad=8)
    ax1.set_ylabel("Indexed Value (Base = 100)")
    ax1.xaxis.set_major_locator(mdates.YearLocator())
    ax1.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.grid(axis="x", visible=False)
    ax1.legend(loc="upper left")

    # Right panel: Worst 20% S&P 500 Months (Black vs Blue)
    x = np.arange(len(worst20))
    w = 0.37
    ax2.bar(x - w / 2, worst20["sp500"].values, w, label="S&P 500", color=COLOR_BLACK, alpha=0.78)
    ax2.bar(x + w / 2, worst20["lazarus"].values, w, label="Lazarus Alpha", color=COLOR_BLUE)
    ax2.axhline(0.0, color=COLOR_BLACK, linewidth=0.85)
    ax2.set_title("Crisis Resilience: Worst 20% S&P 500 Months", pad=8)
    ax2.set_ylabel("Monthly Return (%)")
    ax2.set_xticks(x)
    ax2.set_xticklabels([d.strftime("%Y-%m") for d in worst20.index], rotation=40, ha="right", fontsize=7.6)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.grid(axis="x", visible=False)
    ax2.legend(loc="lower right")

    plt.tight_layout(w_pad=2.4)
    p1 = out_dir / "combined_growth_worst20_sp500.pdf"
    fig.savefig(p1, bbox_inches="tight")
    plt.close(fig)
    saved["combined_growth_worst20_sp500"] = p1

    # ------------------------------------------------------------------
    # 2. Correlation Matrix Heatmap (Page 3 — Graphite/Black <-> White <-> Blue)
    # ------------------------------------------------------------------
    avail_sel = [f for f in selected_funds if f in df_funds_full.columns]
    corr_mat = df_funds_full[avail_sel].corr()
    corr_labels = [short_map[f] for f in avail_sel]
    corr_mat.index = corr_labels
    corr_mat.columns = corr_labels

    n_f = len(avail_sel)
    fig_h = max(4.6, min(6.2, 0.52 * n_f + 1.5))
    fig_w = max(7.8, min(10.5, 0.78 * n_f + 3.0))
    fig, ax = plt.subplots(figsize=(fig_w, fig_h))
    cmap = mcolors.LinearSegmentedColormap.from_list(
        "athenee_blue_black_corr", ["#262B33", "#FFFFFF", COLOR_BLUE]
    )
    sns.heatmap(
        corr_mat,
        annot=False,
        cmap=cmap,
        vmin=-1.0,
        vmax=1.0,
        center=0.0,
        linewidths=0.6,
        linecolor="#E5E7EB",
        square=False,
        cbar_kws={"shrink": 0.88, "label": "Pearson Correlation"},
        ax=ax,
    )
    ann_fs = 8.4 if n_f <= 11 else 7.2
    for i in range(corr_mat.shape[0]):
        for j in range(corr_mat.shape[1]):
            v = corr_mat.iloc[i, j]
            if pd.notna(v):
                txt_color = "white" if abs(v) > 0.55 else COLOR_BLACK
                weight = "semibold" if i == j else "normal"
                ax.text(
                    j + 0.5,
                    i + 0.5,
                    f"{v:.2f}",
                    ha="center",
                    va="center",
                    color=txt_color,
                    fontsize=ann_fs,
                    fontweight=weight,
                )
    ax.set_title("Pairwise Return Correlation Matrix (Underlying Strategy Sleeves)", pad=10, fontsize=11.0)
    ax.set_xticklabels(ax.get_xticklabels(), rotation=35, ha="right", fontsize=8.2)
    ax.set_yticklabels(ax.get_yticklabels(), rotation=0, fontsize=8.2)
    ax.grid(False)
    plt.tight_layout()
    p2 = out_dir / "correlation.pdf"
    fig.savefig(p2, bbox_inches="tight")
    plt.close(fig)
    saved["correlation"] = p2

    # ------------------------------------------------------------------
    # 3. Worst 10% S&P 500 Months — All Selected Strategies (Page 4 top)
    # ------------------------------------------------------------------
    df_win = pd.concat(
        [sp500_clean.rename("S&P 500"), df_funds_alloc[[f for f in avail_sel if f in df_funds_alloc.columns]]],
        axis=1,
    )
    df_win = df_win.loc[df_win.index.intersection(common_idx)].copy()
    df_win.rename(columns=short_map, inplace=True)

    q10 = df_win["S&P 500"].quantile(0.10)
    worst10 = df_win[df_win["S&P 500"] <= q10].sort_values("S&P 500", ascending=True) * 100.0
    cols_plot = list(worst10.columns)
    n_cols = len(cols_plot)

    fig, ax = plt.subplots(figsize=(11.8, 4.35))
    x10 = np.arange(len(worst10))
    bw = 0.82 / max(n_cols, 1)
    for idx_c, col in enumerate(cols_plot):
        offset = (idx_c - (n_cols - 1) / 2.0) * bw
        c_hex = COLOR_BLACK if col == "S&P 500" else STRATEGY_PALETTE[(idx_c - 1) % len(STRATEGY_PALETTE)]
        ax.bar(x10 + offset, worst10[col].values, bw * 0.92, label=col, color=c_hex, alpha=0.95)
    ax.axhline(0.0, color=COLOR_BLACK, linewidth=0.85)
    ax.set_title("Underlying Strategy Performance During Worst 10% S&P 500 Months", pad=8)
    ax.set_ylabel("Monthly Return (%)")
    ax.set_xticks(x10)
    ax.set_xticklabels([d.strftime("%Y-%m") for d in worst10.index], rotation=25, ha="right", fontsize=8.4)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="x", visible=False)
    ax.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, -0.16),
        ncol=min(5, n_cols),
        fontsize=7.8,
        frameon=False,
    )
    plt.tight_layout()
    p3 = out_dir / "worst_sp500_months.pdf"
    fig.savefig(p3, bbox_inches="tight")
    plt.close(fig)
    saved["worst_sp500_months"] = p3

    # ------------------------------------------------------------------
    # 4. Yearly Returns by Strategy (Page 4 bottom)
    # ------------------------------------------------------------------
    yearly_df = ((1.0 + df_win).groupby(df_win.index.year).prod() - 1.0) * 100.0
    for col in yearly_df.columns:
        valid_counts = df_win[col].groupby(df_win.index.year).count()
        yearly_df.loc[valid_counts == 0, col] = np.nan

    fig, ax = plt.subplots(figsize=(11.8, 4.35))
    xy = np.arange(len(yearly_df))
    for idx_c, col in enumerate(cols_plot):
        offset = (idx_c - (n_cols - 1) / 2.0) * bw
        c_hex = COLOR_BLACK if col == "S&P 500" else STRATEGY_PALETTE[(idx_c - 1) % len(STRATEGY_PALETTE)]
        ax.bar(xy + offset, yearly_df[col].values, bw * 0.92, label=col, color=c_hex, alpha=0.95)
    ax.axhline(0.0, color=COLOR_BLACK, linewidth=0.85)
    ax.set_title("Annual Calendar-Year Returns by Underlying Strategy Sleeve (vs. S&P 500)", pad=8)
    ax.set_ylabel("Annual Return (%)")
    ax.set_xticks(xy)
    ax.set_xticklabels([str(y) for y in yearly_df.index], fontsize=9)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="x", visible=False)
    ax.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, -0.14),
        ncol=min(5, n_cols),
        fontsize=7.8,
        frameon=False,
    )
    plt.tight_layout()
    p4 = out_dir / "yearly_returns_all_funds.pdf"
    fig.savefig(p4, bbox_inches="tight")
    plt.close(fig)
    saved["yearly_returns_all_funds"] = p4

    # ------------------------------------------------------------------
    # 5. Four Portfolio Weighting Methodologies (Page 5 top — Blue & Black)
    # ------------------------------------------------------------------
    cum_all = 100.0 * (1.0 + all_portfolios_df.dropna()).cumprod()
    style_map = {
        "6-Month Reb Initial Alloc": (COLOR_BLUE, "-", 2.2),
        "Monthly Equal Weight": (COLOR_BLACK, "--", 1.6),
        "Drifting Initial Alloc": (COLOR_MID_BLUE, "-.", 1.6),
        "Monthly Reb Initial Alloc": (COLOR_SLATE, ":", 1.7),
    }
    fig, ax = plt.subplots(figsize=(11.5, 3.0))
    for col in cum_all.columns:
        c, ls, lw = style_map.get(col, (COLOR_BLUE, "-", 1.6))
        ax.plot(cum_all.index, cum_all[col].values, label=col, color=c, linestyle=ls, linewidth=lw)
    ax.set_title("Portfolio Weighting & Rebalancing Sensitivity (Indexed to 100, Simulated Net)", pad=7)
    ax.set_ylabel("Indexed Value")
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper left", ncol=2, fontsize=8.2)
    plt.tight_layout()
    p5 = out_dir / "4_strategies_growth.pdf"
    fig.savefig(p5, bbox_inches="tight")
    plt.close(fig)
    saved["4_strategies_growth"] = p5

    # ------------------------------------------------------------------
    # 6. Month-over-Month Sign Transitions (Page 5 middle — Blue & Black Ramp)
    # ------------------------------------------------------------------
    df_live = df_funds_alloc.loc[df_funds_alloc.index.intersection(all_portfolios_df.index)].copy()
    df_live.index = pd.to_datetime(df_live.index)
    is_pos = df_live > 0
    is_act = df_live.notna()
    prev_pos = is_pos.shift(1, fill_value=False)
    prev_act = is_act.shift(1, fill_value=False)
    both_act = is_act & prev_act

    b1 = (both_act & prev_pos & is_pos).sum(axis=1).iloc[1:]
    b2 = (both_act & (~prev_pos) & is_pos).sum(axis=1).iloc[1:]
    b3 = (both_act & prev_pos & (~is_pos)).sum(axis=1).iloc[1:]
    b4 = (both_act & (~prev_pos) & (~is_pos)).sum(axis=1).iloc[1:]
    dates = b1.index

    tot_np, tot_nn = int(b2.sum()), int(b4.sum())
    rebound_rate = (tot_np / (tot_np + tot_nn) * 100.0) if (tot_np + tot_nn) > 0 else np.nan
    repeat_neg_rate = (tot_nn / (tot_np + tot_nn) * 100.0) if (tot_np + tot_nn) > 0 else np.nan

    fig, ax = plt.subplots(figsize=(11.5, 3.05))
    w_bar = 20
    ax.bar(dates, b1, width=w_bar, label="Stay Positive (+ to +)", color=COLOR_BLUE, alpha=0.95)
    ax.bar(dates, b2, width=w_bar, bottom=b1, label="Rebounded (- to +)", color=COLOR_LIGHT_BLUE, alpha=0.95)
    ax.bar(dates, b3, width=w_bar, bottom=b1 + b2, label="New Negative (+ to -)", color="#9CA3AF", alpha=0.92)
    ax.bar(dates, b4, width=w_bar, bottom=b1 + b2 + b3, label="Repeat Negative (- to -)", color=COLOR_BLACK, alpha=0.92)
    ax.set_title(
        f"Month-over-Month Sleeve Breadth & Sign Transitions  |  Rebound: {rebound_rate:.1f}%  |  Repeat Negative: {repeat_neg_rate:.1f}%",
        pad=7,
    )
    ax.set_ylabel("Active Sleeves (t-1 & t)")
    ax.set_ylim(0, float(both_act.sum(axis=1).max()) + 2.2)
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=3))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    plt.setp(ax.get_xticklabels(), rotation=35, ha="right", fontsize=7.8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper left", ncol=4, fontsize=7.8)
    plt.tight_layout()
    p6 = out_dir / "monthly_sign_transitions.pdf"
    fig.savefig(p6, bbox_inches="tight")
    plt.close(fig)
    saved["monthly_sign_transitions"] = p6

    # ------------------------------------------------------------------
    # 7. OLS Regression Scatter vs. S&P 500 (Page 5 bottom — Blue dots, Black OLS)
    # ------------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(11.5, 2.95))
    ax.scatter(
        s_align.values * 100.0,
        p_align.values * 100.0,
        color=COLOR_BLUE,
        edgecolors="white",
        linewidth=0.6,
        s=42,
        alpha=0.88,
        zorder=3,
    )
    ax.axvline(0.0, color="#9CA3AF", linestyle="--", linewidth=0.75, alpha=0.8)
    ax.axhline(0.0, color="#9CA3AF", linestyle="--", linewidth=0.75, alpha=0.8)

    X_ols = sm.add_constant(s_align.values)
    ols_mod = sm.OLS(p_align.values, X_ols).fit()
    alpha_ann = ols_mod.params[0] * 12.0 * 100.0
    beta_val = ols_mod.params[1]
    x_grid = np.linspace(s_align.min(), s_align.max(), 100)
    y_grid = (ols_mod.params[0] + beta_val * x_grid) * 100.0
    ax.plot(
        x_grid * 100.0,
        y_grid,
        color=COLOR_BLACK,
        linewidth=1.8,
        label=f"OLS Fit: Beta = {beta_val:.2f}  |  Ann. Alpha = {alpha_ann:.2f}% (t = {ols_mod.tvalues[0]:.2f})",
        zorder=4,
    )
    ax.set_title("Monthly Return Dispersion & Market Neutrality: Lazarus Alpha vs. S&P 500", pad=7)
    ax.set_xlabel("S&P 500 Monthly Return (%)")
    ax.set_ylabel("Lazarus Alpha Monthly Return (%)")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="lower right", fontsize=8.4)
    plt.tight_layout()
    p7 = out_dir / "scatter_6_month_reb_initial_alloc_vs_sp500.pdf"
    fig.savefig(p7, bbox_inches="tight")
    plt.close(fig)
    saved["scatter_vs_sp500"] = p7

    return saved


# ---------------------------------------------------------------------------
# Shared LaTeX Components (Preamble, Header, Monthly Matrix, Legal Appendix)
# ---------------------------------------------------------------------------
def _resolve_theme(theme: str) -> Dict[str, Any]:
    """Return theme dictionary, validating against FACTSHEET_THEMES."""
    if theme not in FACTSHEET_THEMES:
        valid = ", ".join(FACTSHEET_THEMES.keys())
        raise ValueError(f"Unknown theme '{theme}'. Choose one of: {valid}")
    return FACTSHEET_THEMES[theme]


def _tex_sym(name: str, use_xelatex: bool) -> str:
    """Return crisp body-font math/statistical notation (zero Computer Modern clash)."""
    if use_xelatex:
        mapping = {
            "rf0": r"\textit{r}\textsubscript{f}\,=\,0\%",
            "beta_spx": r"$\beta$\textsubscript{SPX}",
            "lt0": r"<\,0",
            "tstat": r"\textit{t}-stat",
        }
    else:
        mapping = {
            "rf0": r"\textit{r}\textsubscript{f}\,=\,0\%",
            "beta_spx": r"$\beta_{\text{\sffamily SPX}}$",
            "lt0": r"<\,0",
            "tstat": r"\textit{t}-stat",
        }
    return mapping[name]


def _latex_preamble(
    doc_title: str,
    generated_str: str,
    as_of_str: str,
    theme: str = "swiss_blue",
    use_xelatex: bool = True,
    table_frame: str = "rounded",
) -> str:
    """Crisp Swiss-institutional LaTeX preamble (Darker Blue & Black palette, zero gold)."""
    cfg = _resolve_theme(theme)
    if table_frame not in {"rounded", "open", "boxed"}:
        raise ValueError("`table_frame` must be 'rounded', 'open', or 'boxed'.")

    if use_xelatex:
        title_font = cfg["title_font"]
        body_font = cfg["body_font"]
        title_weight = "SemiBold" if cfg["serif_titles"] else "Bold"
        font_block = rf"""\usepackage{{fontspec}}
\usepackage[protrusion=true,expansion=false]{{microtype}}
\setmainfont{{{body_font}}}[
  UprightFont={{*}},
  BoldFont={{* Medium}},
  ItalicFont={{* Italic}},
  BoldItalicFont={{* Medium Italic}}
]
\setsansfont{{{body_font}}}[
  UprightFont={{*}},
  BoldFont={{* Medium}},
  ItalicFont={{* Italic}},
  BoldItalicFont={{* Medium Italic}}
]
\newfontfamily\heavyfont{{{body_font}}}[
  UprightFont={{* Bold}},
  BoldFont={{* Bold}}
]
\newfontfamily\titlefont{{{title_font}}}[
  UprightFont={{* {title_weight}}},
  BoldFont={{* Bold}}
]
\newcommand{{\trackedcaps}}[1]{{{{\addfontfeature{{LetterSpace=7.5}}\MakeUppercase{{#1}}}}}}"""
    else:
        font_block = r"""\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage{microtype}
\usepackage{helvet}
\renewcommand{\familydefault}{\sfdefault}
\newcommand{\heavyfont}{\bfseries}
\newcommand{\titlefont}{\bfseries}
\newcommand{\trackedcaps}[1]{\MakeUppercase{#1}}"""

    if table_frame == "rounded":
        table_wrap_start = (
            r"\newcommand{\insttableopen}[1]{"
            r"\begin{tcolorbox}[colback=white, colframe=headerbar, colbacktitle=headerbar, "
            r"title={\color{white}\fontsize{7.7}{9.2}\selectfont\bfseries\strut #1}, "
            r"arc=3.8pt, boxrule=0.65pt, toptitle=3.0pt, bottomtitle=2.6pt, lefttitle=5.5pt, righttitle=5.5pt, "
            r"left=2.5pt, right=2.5pt, top=1.0pt, bottom=2.5pt, before skip=0pt, after skip=0pt]}"
            "\n"
            r"\newcommand{\insttableopencenter}[1]{"
            r"\begin{tcolorbox}[colback=white, colframe=headerbar, colbacktitle=headerbar, "
            r"title={\color{white}\fontsize{8.2}{9.8}\selectfont\bfseries\strut #1}, halign title=center, "
            r"arc=3.8pt, boxrule=0.65pt, toptitle=3.2pt, bottomtitle=2.8pt, "
            r"left=3pt, right=3pt, top=1.5pt, bottom=2.5pt, before skip=0pt, after skip=0pt]}"
            "\n"
            r"\newcommand{\insttableclose}{\end{tcolorbox}}"
        )
        bot_rule_def = r"\newcommand{\tblbotrule}{}"
    elif table_frame == "boxed":
        table_wrap_start = (
            r"\newcommand{\insttableopen}[1]{"
            r"\begin{tcolorbox}[sharp corners, boxrule=0.45pt, colframe=inkblack, colback=white, "
            r"boxsep=0pt, left=0pt, right=0pt, top=0pt, bottom=0pt, before skip=0pt, after skip=0pt]"
            r"\insttablebar{#1}}"
            "\n"
            r"\newcommand{\insttableopencenter}[1]{"
            r"\begin{tcolorbox}[sharp corners, boxrule=0.45pt, colframe=inkblack, colback=white, "
            r"boxsep=0pt, left=0pt, right=0pt, top=0pt, bottom=0pt, before skip=0pt, after skip=0pt]"
            r"\insttablebarcenter{#1}}"
            "\n"
            r"\newcommand{\insttableclose}{\end{tcolorbox}}"
        )
        bot_rule_def = r"\newcommand{\tblbotrule}{}"
    else:
        table_wrap_start = (
            r"\newcommand{\insttableopen}[1]{\insttablebar{#1}}"
            "\n"
            r"\newcommand{\insttableopencenter}[1]{\insttablebarcenter{#1}}"
            "\n"
            r"\newcommand{\insttableclose}{}"
        )
        bot_rule_def = (
            r"\newcommand{\tblbotrule}{\arrayrulecolor{inkblack}\specialrule{0.85pt}{0pt}{0pt}\arrayrulecolor{hairline}}"
        )

    return rf"""\documentclass[10pt,a4paper]{{article}}
\usepackage[left=0.42in, right=0.42in, top=0.36in, bottom=0.72in, footskip=32pt]{{geometry}}
{font_block}
\usepackage{{graphicx}}
\usepackage{{booktabs}}
\usepackage{{xcolor}}
\usepackage{{colortbl}}
\usepackage{{tabularx}}
\usepackage{{array}}
\usepackage{{tcolorbox}}
\usepackage{{titlesec}}
\usepackage{{amsmath,amssymb}}
\usepackage{{enumitem}}
\usepackage{{fancyhdr}}
\usepackage{{lastpage}}
\usepackage{{hyperref}}

\tcbuselibrary{{skins,breakable}}

% Athénée Institutional Palette — Darker Blue, Crisp Black & White (Zero Gold)
\definecolor{{inkblack}}{{RGB}}{{{cfg['ink_rgb']}}}
\definecolor{{headerbar}}{{RGB}}{{{cfg['header_bar_rgb']}}}
\definecolor{{blueaccent}}{{RGB}}{{{cfg['accent_rgb']}}}
\definecolor{{hairline}}{{RGB}}{{{cfg['rule_rgb']}}}
\definecolor{{softtint}}{{RGB}}{{{cfg['tint_rgb']}}}
\definecolor{{footertext}}{{RGB}}{{{cfg['muted_rgb']}}}
\definecolor{{posgreen}}{{RGB}}{{22, 163, 74}}
\definecolor{{negred}}{{RGB}}{{220, 38, 38}}

\color{{inkblack}}

\hypersetup{{
    colorlinks=true,
    linkcolor=blueaccent,
    urlcolor=blueaccent,
    pdftitle={{{escape_latex(doc_title)}}},
    pdfauthor={{Ath\'en\'ee Investment SA}}
}}

% Unified Architectural Table Grammar (pixel-aligned headers, fine rules, selectable frame)
\newcommand{{\insttablebar}}[1]{{%
  {{\setlength{{\fboxsep}}{{0pt}}\noindent\colorbox{{headerbar}}{{%
    \parbox{{\linewidth}}{{\vspace{{3.0pt}}\hspace{{4.5pt}}{{\color{{white}}\fontsize{{7.7}}{{9.2}}\selectfont\bfseries\strut #1}}\vspace{{2.6pt}}}}%
  }}}}\par\nointerlineskip%
}}
\newcommand{{\insttablebarcenter}}[1]{{%
  {{\setlength{{\fboxsep}}{{0pt}}\noindent\colorbox{{headerbar}}{{%
    \parbox{{\linewidth}}{{\vspace{{3.2pt}}\centering{{\color{{white}}\fontsize{{8.2}}{{9.8}}\selectfont\bfseries\strut #1}}\vspace{{2.8pt}}}}%
  }}}}\par\nointerlineskip%
}}
{table_wrap_start}
\newcommand{{\tblheadrule}}{{\arrayrulecolor{{inkblack}}\specialrule{{0.60pt}}{{0pt}}{{0pt}}\arrayrulecolor{{hairline}}}}
\newcommand{{\tblrowrule}}{{\arrayrulecolor{{hairline}}\specialrule{{0.30pt}}{{0pt}}{{0pt}}}}
{bot_rule_def}
\newcommand{{\tbltopstrut}}{{\rule{{0pt}}{{2.55ex}}}}

% Institutional Running Footer (Crisp hairline, restrained typography)
\pagestyle{{fancy}}
\fancyhf{{}}
\renewcommand{{\headrulewidth}}{{0pt}}
\renewcommand{{\footrulewidth}}{{0.45pt}}
\renewcommand{{\footrule}}{{\hbox to\headwidth{{\color{{hairline}}\leaders\hrule height \footrulewidth\hfill}}}}
\fancyfoot[L]{{%
    \begin{{minipage}}[b]{{0.82\textwidth}}
    \fontsize{{6.2}}{{7.5}}\selectfont\textcolor{{footertext}}{{%
        \textbf{{Marketing Material — Qualified \& Institutional Investors Only.}} Prior or simulated performance is not indicative of future results. Any investment is subject to the risk of loss of principal. See \textit{{Important Disclosures \& Legal Notice}} on the final page.\\
        \textbf{{Ath\'en\'ee Investment SA}} $\vert$ Quai des Bergues 23, CH-1201 Geneva $\vert$ UID: CHE-287.340.752 $\vert$ FINMA Reg. No. 1237 (SO-FIT) $\vert$ As of {escape_latex(as_of_str)}
    }}
    \end{{minipage}}%
}}
\fancyfoot[R]{{%
    \begin{{minipage}}[b]{{0.16\textwidth}}
    \raggedleft
    \fontsize{{6.3}}{{7.5}}\selectfont\textcolor{{inkblack}}{{\textbf{{Page \thepage\ of \pageref{{LastPage}}}}}}\\
    \fontsize{{5.8}}{{7.0}}\selectfont\textcolor{{footertext}}{{Run: {escape_latex(generated_str)}}}
    \end{{minipage}}%
}}

\hyphenpenalty=8000
\exhyphenpenalty=8000
\setlength{{\parindent}}{{0pt}}
"""


def _latex_page_header(
    title: str,
    subtitle: str,
    meta_line: str,
    logo_rel_path: Optional[str],
    right_tag: str = "ACTIVELY MANAGED CERTIFICATE (AMC)",
    compact: bool = False,
) -> str:
    """Crisp Swiss institutional masthead with Blue + Black double-hairline rule (zero gold)."""
    logo_block = (
        rf"\includegraphics[height={'0.88cm' if compact else '1.04cm'}, keepaspectratio]{{{logo_rel_path}}}\\[2pt]"
        if logo_rel_path
        else r"{\normalsize \heavyfont \textcolor{inkblack}{ATH\'EN\'EE INVESTMENT}}\\[2pt]"
    )
    title_size = r"\fontsize{14}{17}\selectfont" if compact else r"\fontsize{18.5}{21.5}\selectfont"
    return rf"""\noindent
\begin{{minipage}}[c]{{0.69\textwidth}}
    {{{title_size} \titlefont \textcolor{{inkblack}}{{{title}}}}}\\[2.2pt]
    {{\fontsize{{8.3}}{{10}}\selectfont \bfseries \textcolor{{blueaccent}}{{{subtitle}}}}}\\[2.2pt]
    {{\fontsize{{7.0}}{{8.5}}\selectfont \textcolor{{inkblack}}{{{meta_line}}}}}
\end{{minipage}}%
\hfill
\begin{{minipage}}[c]{{0.29\textwidth}}
    \raggedleft
    {logo_block}
    {{\fontsize{{5.8}}{{7.0}}\selectfont \bfseries \textcolor{{blueaccent}}{{\trackedcaps{{{escape_latex(right_tag)}}}}}}}
\end{{minipage}}

\vspace{{0.24em}}
\noindent{{\color{{blueaccent}}\rule{{\textwidth}}{{1.35pt}}}}\\[-7.2pt]
\noindent{{\color{{inkblack}}\rule{{\textwidth}}{{0.35pt}}}}
\vspace{{0.42em}}
"""


def _format_monthly_cell(
    val: float,
    sub_label: Optional[str] = None,
    is_ytd: bool = False,
    show_breadth_sublabels: bool = True,
) -> str:
    """Format a monthly or YTD return cell with crisp black text and restrained shading."""
    if pd.isna(val) or val == 0:
        return r"\textcolor{inkblack}{--}"
    val_str = escape_latex(f"{val * 100:.1f}%")
    val_fmt = rf"{{\heavyfont {val_str}}}" if is_ytd else val_str

    if sub_label and show_breadth_sublabels:
        cell = (
            rf"\begin{{tabular}}{{@{{}}c@{{}}}}{val_fmt}\\[-3.2pt]"
            rf"{{\fontsize{{5.3}}{{6.0}}\selectfont\textcolor{{inkblack}}{{{sub_label}}}}}\end{{tabular}}"
        )
    else:
        cell = val_fmt

    if is_ytd:
        bg = "posgreen!30!white" if val > 0 else "negred!26!white"
        return rf"\cellcolor{{{bg}}}{cell}"

    # Lively yet crisp institutional green/red shading so black numbers remain ultra-legible
    intensity = min(max(int(abs(val) * 800), 8), 38)
    if val > 0:
        return rf"\cellcolor{{posgreen!{intensity}!white}}{cell}"
    return rf"\cellcolor{{negred!{intensity}!white}}{cell}"


def _build_monthly_matrix_latex(
    monthly_df: pd.DataFrame,
    pos_active_monthly: Dict[Tuple[int, int], Tuple[int, int]],
    pos_active_ytd: Dict[int, Tuple[int, int]],
    show_pct: bool = False,
    show_breadth_sublabels: bool = True,
    apply_fees: bool = True,
    mgt_fee_annual: float = 0.005,
    perf_fee: float = 0.20,
    table_frame: str = "rounded",
) -> str:
    """Build crisp Year x Month + YTD return matrix matching the unified institutional table grammar."""

    def fmt_sub(counts: Optional[Tuple[int, int]]) -> Optional[str]:
        if not counts or counts[1] == 0:
            return None
        n_pos, n_act = counts
        if show_pct:
            return escape_latex(f"{int(round(n_pos / n_act * 100))}%")
        return f"{n_pos}/{n_act}"

    rows_tex = []
    years_list = list(monthly_df.index)
    for idx_y, year in enumerate(years_list):
        row = monthly_df.loc[year]
        m_cells = [
            _format_monthly_cell(
                row[m],
                fmt_sub(pos_active_monthly.get((int(year), m))),
                is_ytd=False,
                show_breadth_sublabels=show_breadth_sublabels,
            )
            for m in range(1, 13)
        ]
        ytd_cell = _format_monthly_cell(
            row["YTD"],
            fmt_sub(pos_active_ytd.get(int(year))),
            is_ytd=True,
            show_breadth_sublabels=show_breadth_sublabels,
        )
        sep = r" \tblrowrule" if idx_y < len(years_list) - 1 else ""
        rows_tex.append(
            rf"\hspace{{2pt}}{{\heavyfont {int(year)}}} & " + " & ".join(m_cells + [ytd_cell]) + rf" \\{sep}"
        )

    fee_note = (
        f"Simulated net monthly returns (6-month rebalanced target allocation; modeled with {mgt_fee_annual*100:.2f}\\% p.a. management fee and {perf_fee*100:.0f}\\% HWM performance fee; see Endnote 1)."
        if apply_fees
        else "Simulated gross monthly returns (6-month rebalanced target allocation; prior to AMC-level fees; see Endnote 1)."
    )
    breadth_note = (
        " Sub-labels indicate positive vs. active underlying strategy sleeves (\\textit{n}/\\textit{N}) in each period."
        if show_breadth_sublabels
        else ""
    )

    stretch = "1.12" if show_breadth_sublabels else "1.34"
    footnote_tex = (
        rf"\vspace{{2.5pt}}"
        "\n"
        rf"\par\noindent{{\fontsize{{6.25}}{{7.5}}\selectfont\textcolor{{inkblack}}{{\textsuperscript{{1}}\,{fee_note}{breadth_note}}}}}"
    )

    if table_frame == "rounded":
        return rf"""\insttableopencenter{{Simulated Historical Net Monthly Returns (\%)\textsuperscript{{1}}}}
{{\renewcommand{{\arraystretch}}{{{stretch}}}%
\setlength{{\tabcolsep}}{{2pt}}%
\fontsize{{7.8}}{{9.2}}\selectfont
\begin{{tabularx}}{{\linewidth}}{{@{{}}l *{{12}}{{>{{\centering\arraybackslash}}X}} !{{\color{{hairline}}\vrule width 0.5pt}} >{{\centering\arraybackslash}}p{{1.22cm}}@{{}}}}
\tbltopstrut\hspace{{2pt}}\textbf{{Year}} & \textbf{{Jan}} & \textbf{{Feb}} & \textbf{{Mar}} & \textbf{{Apr}} & \textbf{{May}} & \textbf{{Jun}} & \textbf{{Jul}} & \textbf{{Aug}} & \textbf{{Sep}} & \textbf{{Oct}} & \textbf{{Nov}} & \textbf{{Dec}} & {{\heavyfont YTD}} \\
\tblheadrule
{chr(10).join(rows_tex)}
\end{{tabularx}}}}%
{footnote_tex}
\insttableclose"""

    pad_note_left = r"\hspace{4pt}" if table_frame == "boxed" else ""
    pad_note_bot = r"\vspace{2.5pt}" if table_frame == "boxed" else ""
    return rf"""\insttableopencenter{{Simulated Historical Net Monthly Returns (\%)\textsuperscript{{1}}}}
{{\renewcommand{{\arraystretch}}{{{stretch}}}%
\setlength{{\tabcolsep}}{{2pt}}%
\fontsize{{7.8}}{{9.2}}\selectfont
\begin{{tabularx}}{{\linewidth}}{{@{{}}l *{{12}}{{>{{\centering\arraybackslash}}X}} !{{\color{{hairline}}\vrule width 0.5pt}} >{{\centering\arraybackslash}}p{{1.22cm}}@{{}}}}
\tbltopstrut\hspace{{2pt}}\textbf{{Year}} & \textbf{{Jan}} & \textbf{{Feb}} & \textbf{{Mar}} & \textbf{{Apr}} & \textbf{{May}} & \textbf{{Jun}} & \textbf{{Jul}} & \textbf{{Aug}} & \textbf{{Sep}} & \textbf{{Oct}} & \textbf{{Nov}} & \textbf{{Dec}} & {{\heavyfont YTD}} \\
\tblheadrule
{chr(10).join(rows_tex)}
\tblbotrule
\end{{tabularx}}}}%
\insttableclose
\vspace{{2.5pt}}
\par\noindent{pad_note_left}{{\fontsize{{6.3}}{{7.6}}\selectfont\textcolor{{inkblack}}{{\textsuperscript{{1}}\,{fee_note}{breadth_note}}}}}{pad_note_bot}"""


def _build_legal_appendix_page(
    meta: Dict[str, str],
    logo_rel_path: Optional[str],
    as_of_str: str,
    apply_fees: bool,
    mgt_fee_annual: float,
    perf_fee: float,
    n_strategies: int,
    is_full_factsheet: bool = True,
) -> str:
    """
    Build the institutional Important Disclosures, Risk Factors, Selling Restrictions & Legal Notice page.
    Tailored precisely to Swiss FinSA/CISA/FinIA, Guernsey PCC law (AIS PCC Limited),
    and the Athénée Lazarus Alpha Indicative Termsheet.
    """
    header = _latex_page_header(
        title="Important Disclosures, Risk Factors \\& Legal Notice",
        subtitle=f"{escape_latex(meta['product_name'])} AMC (SSPA 1300)  $\\vert$  ISIN: {escape_latex(meta['isin'])}  $\\vert$  Valoren: {escape_latex(meta['valoren'])}",
        meta_line=f"Marketing Material (Art. 68 FinSA)  $\\vert$  As of {escape_latex(as_of_str)}  $\\vert$  Strictly Confidential — Qualified Investors Only",
        logo_rel_path=logo_rel_path,
        right_tag="IMPORTANT LEGAL DISCLOSURES",
        compact=True,
    )

    sim_fee_desc = (
        f"a modeled {mgt_fee_annual*100:.2f}\\% p.a. management fee and {perf_fee*100:.0f}\\% performance fee above a High-Water Mark"
        if apply_fees
        else "gross of AMC-level fees"
    )
    endnote_4 = (
        "Strategy-level metrics on Page 3 cover each sleeve's full available history in the Ath\\'en\\'ee database (with documented target leverage/financing adjustments where applicable); portfolio-level simulations reflect the common analysis window shown on Page 1."
        if is_full_factsheet
        else "Portfolio-level simulations reflect the common analysis window shown on Page 1 (with documented target leverage/financing adjustments on underlying sleeves where applicable). Full sleeve-level diagnostics are available in the full factsheet upon request."
    )

    return rf"""\clearpage
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
%% FINAL PAGE: IMPORTANT DISCLOSURES, RISK FACTORS & LEGAL NOTICE
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
{header}

\begin{{tcolorbox}}[arc=3pt, colback=softtint, colframe=blueaccent, boxrule=0.60pt, left=6.5pt, right=6.5pt, top=4.5pt, bottom=4.5pt, before skip=0pt, after skip=0pt]
\fontsize{{6.7}}{{8.1}}\selectfont\textcolor{{inkblack}}{{%
\textbf{{IMPORTANT — MARKETING MATERIAL — NOT AN OFFER OR PROSPECTUS:}} THIS DOCUMENT QUALIFIES AS MARKETING MATERIAL / ADVERTISING WITHIN THE MEANING OF ART. 68 OF THE SWISS FINANCIAL SERVICES ACT (\textbf{{FinSA / FIDLEG}}). IT DOES \textbf{{NOT}} CONSTITUTE A PROSPECTUS, A KEY INFORMATION DOCUMENT (KID), AN OFFER TO SELL, OR THE SOLICITATION OF AN OFFER TO BUY UNITS OR INTERESTS IN \textbf{{ATH\'EN\'EE LAZARUS ALPHA}} (ISIN: {escape_latex(meta['isin'])} / VALOREN: {escape_latex(meta['valoren'])}, THE ``\textbf{{PRODUCT}}'') OR ANY OTHER FINANCIAL INSTRUMENT. ANY INVESTMENT MAY BE MADE SOLELY ON THE BASIS OF THE OFFICIAL ISSUING DOCUMENTATION, COMPRISING THE BASE PROSPECTUS DATED {escape_latex(meta['base_prospectus_date'])}, THE FINAL TERMS DATED {escape_latex(meta['final_terms_date'])} (AS AMENDED), AND THE ARTICLES OF INCORPORATION OF \textbf{{AIS PCC LIMITED}} (TOGETHER, THE ``\textbf{{ISSUING DOCUMENTATION}}''), WHICH ARE AVAILABLE FREE OF CHARGE FROM THE ISSUER (\href{{mailto:{meta['issuer_email']}}}{{{escape_latex(meta['issuer_email'])}}}) OR THE INVESTMENT MANAGER. IN THE EVENT OF ANY DISCREPANCY BETWEEN THIS DOCUMENT AND THE ISSUING DOCUMENTATION, THE ISSUING DOCUMENTATION SHALL PREVAIL.%
}}
\end{{tcolorbox}}

\vspace{{0.42em}}
{{\fontsize{{6.8}}{{8.2}}\selectfont\color{{inkblack}}
\textbf{{1. Product Structure, Issuer \& Regulatory Status (Non-CISA / Non-Supervised Issuer).}}
The Product is an Actively Managed Certificate (\textbf{{AMC}}; Dynamic Tracker-Certificate, SSPA Code 1300) structured as a limited-recourse debt obligation linked synthetically to a notional, actively managed multi-strategy basket of underlying hedge fund sleeves and cash. \textbf{{AMCs do not constitute collective investment schemes within the meaning of the Swiss Federal Act on Collective Investment Schemes (CISA / KAG) and are therefore neither governed by CISA nor subject to authorization or supervision by the Swiss Financial Market Supervisory Authority (FINMA).}} Accordingly, holders of the Product do not benefit from the specific investor protections provided under CISA and bear full issuer/cell counterparty risk. The Issuer, \textbf{{AIS PCC Limited}} (Registration No. 68802), was incorporated on 15 February 2021 as a protected cell company limited by shares under the laws of Guernsey (registered office: {escape_latex(meta['issuer_address'])}). Under Guernsey law, each cell (including the \textit{{{escape_latex(meta['issuer_cell'])}}}) is a legally segregated protected cell of assets and liabilities. \textbf{{IMPORTANT: AIS PCC Limited and its cells are neither licensed nor registered in Guernsey by the Guernsey Financial Services Commission (GFSC), nor supervised by FINMA or any other Swiss supervisory authority, and neither the GFSC nor FINMA has reviewed or approved the Product or this document.}}

\vspace{{3.5pt}}
\textbf{{2. Investment Manager \& Distributor.}}
This document has been prepared by \textbf{{{escape_latex(meta['investment_manager'])}}} (Soci\'et\'e Anonyme under Swiss law; Swiss UID: \textbf{{{escape_latex(meta['im_uid'])}}}; Commercial Register of the Canton of Geneva; registered office: {escape_latex(meta['im_address'])}; \href{{https://{meta['im_website']}}}{{{escape_latex(meta['im_website'])}}}), acting as Investment Manager and Distributor of the Product. {escape_latex(meta['investment_manager'])} is authorised as an independent asset manager by \textbf{{FINMA}} (Registration No. {escape_latex(meta['im_finma_reg'])}) pursuant to the Swiss Federal Act on Financial Institutions (\textbf{{FinIA / FINIG}}) and is subject to ongoing prudential supervision by \textbf{{{escape_latex(meta['im_so'])}}} (\textit{{Organisme de Surveillance pour Interm\'ediaires Financiers \& Trustees}}). Regulatory authorisation does not imply endorsement of the Product or any particular level of skill, training, or future investment performance.

\vspace{{3.5pt}}
\textbf{{3. Confidentiality, No Advice, Fee Transparency \& Conflicts of Interest.}}
This document is strictly confidential, intended exclusively for the original recipient, and may not be reproduced, forwarded, or distributed (in whole or in part) without prior written consent. Nothing herein constitutes investment, legal, accounting, regulatory, or tax advice, or a personal recommendation regarding suitability or appropriateness. Prospective investors should review the Issuing Documentation carefully and consult independent legal, tax, and financial advisors before investing. Pursuant to Art. 26 FinSA, applicable Product fees (Running Fee, Management Fee, Performance Fee with High-Water Mark, brokerage/custody costs, and secondary market spreads) and any distribution remuneration or retrocessions are disclosed in the Final Terms and client agreements. The Issuer, Investment Manager, and their respective affiliates, directors, or employees may hold interests in, act as counterparty or service provider to, or maintain commercial relationships with entities referenced in connection with the Product.

\vspace{{3.5pt}}
\textbf{{4. Hypothetical / Simulated Backtest Performance, Forward-Looking Statements \& Third-Party Data.}}
\textbf{{Prior or simulated performance is not indicative of, nor a guarantee of, future results.}} Performance figures shown prior to the Product's Issue Date ({escape_latex(meta['issue_date'])}) represent \textbf{{hypothetical, backtested, simulated results}} of a model target portfolio of {n_strategies} underlying hedge fund strategies (rebalanced semi-annually to target weights, with pro-rata reweighting across available sleeves in earlier periods where inception dates differ). Simulated performance has inherent material limitations: it is constructed with the benefit of hindsight, does not reflect actual trading, and cannot fully account for execution slippage, liquidity gates, subscription/redemption lags, currency hedging costs, custody/brokerage fees, running fees ({escape_latex(meta['running_fee'])}), or tracking errors. Actual investor returns may differ materially. Certain underlying return data is sourced from third-party fund managers believed to be reliable, is unaudited, and is provided ``as is'' without representation or warranty as to accuracy or completeness. Target returns, volatility, and drawdown figures are forward-looking objectives—not guarantees—and actual results may vary materially.

\vspace{{3.5pt}}
\textbf{{5. Key Risk Factors.}}
An investment in the Product is speculative, involves a \textbf{{high degree of risk}}, is \textbf{{not principal-protected}}, and in a worst-case scenario holders may \textbf{{lose their entire invested capital}} (the Redemption Amount may be as low as zero). Principal risks include, without limitation: (i) \textbf{{Market, Credit \& Liquidity Risk}} of the Underlying-Components; (ii) \textbf{{Issuer / Counterparty Risk}} (holders have no direct legal title to underlying real assets and hold only a limited-recourse contractual claim against the relevant protected cell of AIS PCC Limited); (iii) \textbf{{Leverage, Derivatives \& Asset-Class Risk}} (underlying strategies and/or the Investment Strategy may deploy leverage up to 500\%, short-selling, futures, options, OTC swaps, FX, commodities, and digital assets, which can magnify losses and trigger margin calls); (iv) \textbf{{Illiquidity, Lock-Up \& Transfer Restrictions}} (the Product is not listed on any exchange, carries a \textbf{{6-month lock-up}} from the Issue Date, offers quarterly secondary-market liquidity strictly on a best-effort basis with 60-day prior notice and an indicative 25 bps spread per side (0.25\% buying / 0.25\% selling) under normal conditions, and units may only be sold back to the Issuer; underlying illiquidity may result in deferred or modified redemption); (v) \textbf{{Discretionary Management \& Termination Risk}} (dependency on the continued services and discretionary allocation decisions of the Investment Manager; right of the Issuer or Investment Manager to terminate the Product early); and (vi) \textbf{{Tax \& Regulatory Risk}}. Please refer to Chapter II of the Base Prospectus for a full description of risk factors.

\vspace{{3.5pt}}
\textbf{{6. Benchmarks \& Index Comparisons.}}
References to the S\&P 500 Index (``SPX'') are included strictly for informational purposes to illustrate broad equity market trends. The Product does not seek to track any benchmark; its holdings, risk profile, cash allocation, and volatility differ fundamentally from equity indices. Indices are unmanaged, do not reflect fees or expenses, and cannot be invested in directly.

\vspace{{3.5pt}}
\textbf{{7. Private Placement, Selling Restrictions \& Governing Law.}}
The Product is distributed strictly by way of \textbf{{private placement}} and may not be issued to more than \textbf{{50 investors}}; public distribution is strictly prohibited. \textbf{{Switzerland:}} In and from Switzerland, the Product may be offered or sold exclusively to \textbf{{Institutional and Professional Clients}} under FinSA and \textbf{{Qualified Investors}} pursuant to Art. 10 para. 3 and 3ter CISA. \textbf{{Restricted Jurisdictions:}} Neither this document nor the Product may be offered, sold, distributed, or subscribed in or to persons located in or residents/nationals of: the \textbf{{United States of America (including U.S. Persons)}}, \textbf{{United Kingdom}}, \textbf{{Canada}}, \textbf{{Cayman Islands}}, \textbf{{Guernsey}}, \textbf{{Russian Federation}}, \textbf{{Belarus}}, \textbf{{Ukraine}}, \textbf{{Iran}}, \textbf{{North Korea}}, \textbf{{Syria}}, \textbf{{Myanmar}}, \textbf{{Venezuela}}, \textbf{{Yemen}}, Albania, Barbados, Cambodia, Colombia, Haiti, Jamaica, Nicaragua, Pakistan, Vanuatu, \textbf{{all African countries except Mauritius and South Africa}}, \textbf{{all Commonwealth of Independent States (CIS) countries}}, or any person, entity, or jurisdiction subject to sanctions imposed by \textbf{{OFAC}}, the \textbf{{UN Security Council}}, the \textbf{{European Union}}, \textbf{{UK HMT}}, \textbf{{Guernsey}}, or \textbf{{Swiss SECO}}. \textbf{{Governing Law \& Jurisdiction:}} Swiss law (excluding PILA and CISG); exclusive place of jurisdiction is the Courts of Geneva, Switzerland.\par
}}

\vspace{{0.50em}}
\begin{{tcolorbox}}[arc=3.5pt, colback=white, colframe=blueaccent, boxrule=0.55pt, left=6.5pt, right=6.5pt, top=4.5pt, bottom=4.5pt, before skip=0pt, after skip=0pt]
{{\fontsize{{6.7}}{{8.0}}\selectfont\bfseries\textcolor{{blueaccent}}{{\trackedcaps{{Endnotes \& Quantitative Methodology}}}}}}\\[3pt]
{{\fontsize{{6.35}}{{7.6}}\selectfont\color{{inkblack}}
\begin{{enumerate}}[leftmargin=1.2em, itemsep=1.3pt, topsep=0pt, parsep=0pt]
    \item \textbf{{Simulated Net Returns \& Fee Schedule:}} Backtested monthly returns reflect 6-month rebalancing to initial target allocations across available underlying sleeves (reweighted pro-rata to 100\% where historical track records start later), simulated using {sim_fee_desc}. Official Termsheet AMC fees: Management Fee {escape_latex(meta['management_fee'])}; Running Fee {escape_latex(meta['running_fee'])}; Performance Fee {escape_latex(meta['performance_fee'])}; plus underlying broker/custody fees.
    \item \textbf{{Breadth Indicators (\textit{{n}}/\textit{{N}}):}} Sub-labels in the monthly matrix denote the count of underlying strategy sleeves posting positive returns (\textit{{n}}) out of total active sleeves with reported data (\textit{{N}}) during that month or calendar year.
    \item \textbf{{Statistical Definitions:}} CAGR is geometric annualized return $(\prod(1+r_t))^{{12/T}}-1$; Ann. Vol is $\hat{{\sigma}}_m\sqrt{{12}}$; Proxy Sharpe assumes $r_f = 0\%$ ($\bar{{r}}_{{\text{{ann}}}} / \sigma_{{\text{{ann}}}}$); Sortino uses downside deviation below 0\%; MDD is peak-to-trough compounded drawdown; Calmar is $\text{{CAGR}}/|\text{{MDD}}|$. OLS Alpha ($\alpha_{{\text{{ann}}}} = 12\alpha_m$) and Beta ($\beta$) are estimated against monthly S\&P 500 returns.
    \item \textbf{{Benchmark \& Underlying Sleeve Data:}} {endnote_4}
\end{{enumerate}}\par
}}
\end{{tcolorbox}}
"""


# ---------------------------------------------------------------------------
# Document 1: Full Institutional Factsheet (Multi-Page)
# ---------------------------------------------------------------------------
def build_full_factsheet_latex(
    strat_stats_fmt: Dict[str, Any],
    sp500_stats_fmt: Dict[str, Any],
    funds_stats_df: pd.DataFrame,
    monthly_df: pd.DataFrame,
    pos_active_monthly: Dict[Tuple[int, int], Tuple[int, int]],
    pos_active_ytd: Dict[int, Tuple[int, int]],
    allocations: Dict[str, float],
    fund_qualifications: Optional[Dict[str, str]],
    fund_descriptions: Optional[Dict[str, str]],
    as_of_str: str,
    period_str: str,
    generated_str: str,
    logo_rel_path: Optional[str],
    apply_fees: bool = True,
    mgt_fee_annual: float = 0.005,
    perf_fee: float = 0.20,
    show_positive_as_pct: bool = False,
    show_breadth_sublabels: bool = True,
    theme: str = "swiss_blue",
    table_frame: str = "rounded",
    use_xelatex: bool = True,
    meta: Optional[Dict[str, str]] = None,
) -> str:
    """Assemble the complete, overflow-proof multi-page institutional Factsheet LaTeX document."""
    m = dict(PRODUCT_METADATA)
    if meta:
        m.update(meta)

    n_strats = len(allocations)
    total_alloc = sum(allocations.values())

    preamble = _latex_preamble(
        doc_title=f"{m['product_name']} — Factsheet",
        generated_str=generated_str,
        as_of_str=as_of_str,
        theme=theme,
        use_xelatex=use_xelatex,
        table_frame=table_frame,
    )

    page1_header = _latex_page_header(
        title=escape_latex(m["product_name"]),
        subtitle=escape_latex(m["product_subtitle"]),
        meta_line=(
            f"\\textbf{{ISIN:}} {escape_latex(m['isin'])} \\quad $\\vert$ \\quad "
            f"\\textbf{{Valoren:}} {escape_latex(m['valoren'])} \\quad $\\vert$ \\quad "
            f"\\textbf{{Window:}} {escape_latex(period_str)} \\quad $\\vert$ \\quad "
            f"\\textbf{{As of:}} {escape_latex(as_of_str)}"
        ),
        logo_rel_path=logo_rel_path,
        right_tag="FACTSHEET",
        compact=False,
    )

    monthly_box = _build_monthly_matrix_latex(
        monthly_df=monthly_df,
        pos_active_monthly=pos_active_monthly,
        pos_active_ytd=pos_active_ytd,
        show_pct=show_positive_as_pct,
        show_breadth_sublabels=show_breadth_sublabels,
        apply_fees=apply_fees,
        mgt_fee_annual=mgt_fee_annual,
        perf_fee=perf_fee,
        table_frame=table_frame,
    )

    # Page 1: Side-by-side Performance Statistics & Market Neutrality (unified sharp Blue-header tables)
    s = strat_stats_fmt
    b = sp500_stats_fmt
    rf0 = _tex_sym("rf0", use_xelatex)
    beta_spx = _tex_sym("beta_spx", use_xelatex)
    lt0 = _tex_sym("lt0", use_xelatex)
    tstat = _tex_sym("tstat", use_xelatex)

    stats_panels = rf"""\noindent
\begin{{minipage}}[t]{{0.488\textwidth}}
\insttableopen{{Performance \& Risk Statistics (Simulated Net)\textsuperscript{{3}}}}
{{\renewcommand{{\arraystretch}}{{1.28}}%
\setlength{{\tabcolsep}}{{4pt}}%
\fontsize{{7.4}}{{8.8}}\selectfont
\begin{{tabular*}}{{\linewidth}}{{@{{\hspace{{4.5pt}}}}l@{{\extracolsep{{\fill}}}}rr@{{\hspace{{4.5pt}}}}}}
\tbltopstrut\textbf{{Metric}} & \textbf{{Lazarus Alpha}} & \textbf{{S\&P 500}} \\
\tblheadrule
CAGR (Annualized) & \textbf{{{escape_latex(s.get('CAGR', '--'))}}} & {escape_latex(b.get('CAGR', '--'))} \\ \tblrowrule
Cumulative Return & \textbf{{{escape_latex(s.get('Cum Return', '--'))}}} & {escape_latex(b.get('Cum Return', '--'))} \\ \tblrowrule
Annualized Volatility & \textbf{{{escape_latex(s.get('Std', '--'))}}} & {escape_latex(b.get('Std', '--'))} \\ \tblrowrule
Proxy Sharpe Ratio ({rf0}) & \textbf{{{escape_latex(s.get('Proxy Sharpe', '--'))}}} & {escape_latex(b.get('Proxy Sharpe', '--'))} \\ \tblrowrule
Sortino / Calmar Ratio & \textbf{{{escape_latex(s.get('Sortino', '--'))} / {escape_latex(s.get('Calmar', '--'))}}} & {escape_latex(b.get('Sortino', '--'))} / {escape_latex(b.get('Calmar', '--'))} \\ \tblrowrule
Maximum Drawdown (MDD) & \textbf{{{escape_latex(s.get('MDD', '--'))}}} & {escape_latex(b.get('MDD', '--'))} \\ \tblrowrule
Best / Worst Month & {escape_latex(s.get('Best Month', '--'))} / {escape_latex(s.get('Worst Month', '--'))} & {escape_latex(b.get('Best Month', '--'))} / {escape_latex(b.get('Worst Month', '--'))} \\
\tblbotrule
\end{{tabular*}}}}%
\insttableclose
\end{{minipage}}\hfill
\begin{{minipage}}[t]{{0.488\textwidth}}
\insttableopen{{Market Neutrality \& Equity Sensitivity (vs. S\&P 500)\textsuperscript{{3}}}}
{{\renewcommand{{\arraystretch}}{{1.28}}%
\setlength{{\tabcolsep}}{{4pt}}%
\fontsize{{7.4}}{{8.8}}\selectfont
\begin{{tabular*}}{{\linewidth}}{{@{{\hspace{{4.5pt}}}}l@{{\extracolsep{{\fill}}}}r@{{\hspace{{4.5pt}}}}}}
\tbltopstrut\textbf{{Indicator}} & \textbf{{Estimate}} \\
\tblheadrule
Annualized OLS Alpha ({tstat}) & \textbf{{{escape_latex(s.get('Alpha (t-stat)', '--'))}}} \\ \tblrowrule
Equity Market Beta ({beta_spx}) & \textbf{{{escape_latex(s.get('Beta', '--'))}}} \\ \tblrowrule
Pearson Correlation to S\&P 500 & \textbf{{{escape_latex(s.get('Corr SP500', '--'))}}} \\ \tblrowrule
Positive Months (Hit Rate) & \textbf{{{escape_latex(s.get('Pos Months', '--'))}}} \\ \tblrowrule
Crisis Hit Rate (Pos. when SPX {lt0}) & \textbf{{{escape_latex(s.get('Crisis Hit Rate', '--'))}}} \\ \tblrowrule
Upside / Downside Capture Ratio & \textbf{{{escape_latex(s.get('Up Capture', '--'))} / {escape_latex(s.get('Down Capture', '--'))}}} \\ \tblrowrule
Simulated Track Record Length & {escape_latex(str(s.get('N Months', '--')))} Months \\
\tblbotrule
\end{{tabular*}}}}%
\insttableclose
\end{{minipage}}"""

    # Page 2: Target Strategy Allocation Table (clean hairline rows, zero zebra striping)
    alloc_rows = []
    desc_map = dict(DEFAULT_FUND_DESCRIPTIONS)
    if fund_descriptions:
        for k, v in fund_descriptions.items():
            if v and "description to be added" not in str(v).lower() and not str(v).lower().endswith("fund description."):
                desc_map[k] = v

    sorted_allocs = sorted(allocations.items(), key=lambda kv: kv[1], reverse=True)
    for idx_r, (fund_key, alloc_val) in enumerate(sorted_allocs):
        strat_name = resolve_strategy_label(fund_key, fund_qualifications, DEFAULT_FUND_QUALIFICATIONS)
        desc_text = desc_map.get(
            fund_key,
            "Uncorrelated alternative alpha sleeve selected for idiosyncratic return generation and low equity beta.",
        )
        pct = (alloc_val / total_alloc * 100.0) if total_alloc > 0 else 0.0
        alloc_rows.append(
            f"\\textbf{{{escape_latex(strat_name)}}} & {escape_latex(desc_text)} & "
            f"\\textbf{{\\textcolor{{blueaccent}}{{{pct:.1f}\\%}}}} \\\\ \\tblrowrule"
        )

    page2_header = _latex_page_header(
        title="Target Portfolio Allocation \\& Product Terms",
        subtitle=f"{escape_latex(m['product_name'])}  $\\vert$  ISIN: {escape_latex(m['isin'])}  $\\vert$  Valoren: {escape_latex(m['valoren'])}",
        meta_line=f"Dynamic Discretionary Allocation Across {n_strats} Uncorrelated Sleeves  $\\vert$  Subject to Active Rebalancing",
        logo_rel_path=logo_rel_path,
        right_tag="PORTFOLIO & KEY TERMS",
        compact=True,
    )

    # Page 3: Native-scale Strategy Statistics Table (no \resizebox distortion, no box-in-box)
    stat_cols = [
        "CAGR",
        "Std",
        "Proxy Sharpe",
        "MDD",
        "Calmar",
        "Pos Months",
        "Up Capture",
        "Down Capture",
        "Alpha (t-stat)",
        "Beta",
        "Corr SP500",
        "N Months",
    ]
    fund_stat_rows = []
    n_fund_rows = len(funds_stats_df)
    for idx_r, (idx_name, row) in enumerate(funds_stats_df.iterrows()):
        vals = [escape_latex(str(row.get(c, "--"))) for c in stat_cols]
        sep = r" \tblrowrule" if idx_r < n_fund_rows - 1 else ""
        fund_stat_rows.append(
            f"\\textbf{{{escape_latex(idx_name)}}} & " + " & ".join(vals) + rf" \\{sep}"
        )

    page3_header = _latex_page_header(
        title="Underlying Strategy Quantitative Diagnostics",
        subtitle=f"{escape_latex(m['product_name'])}  $\\vert$  Sleeve-Level Performance \\& Correlation Structure",
        meta_line="Full Available Database History per Underlying Sleeve (Anonymized to Protect Proprietary Manager Selection)\\textsuperscript{4}",
        logo_rel_path=logo_rel_path,
        right_tag="QUANTITATIVE DIAGNOSTICS",
        compact=True,
    )

    page4_header = _latex_page_header(
        title="Crisis Stress-Testing \\& Calendar-Year Attribution",
        subtitle=f"{escape_latex(m['product_name'])}  $\\vert$  Downside Protection \\& Annual Sleeve Dispersion",
        meta_line=f"Analysis Window: {escape_latex(period_str)}  $\\vert$  Benchmark: S\\&P 500",
        logo_rel_path=logo_rel_path,
        right_tag="STRESS TESTING & ATTRIBUTION",
        compact=True,
    )

    page5_header = _latex_page_header(
        title="Portfolio Construction \\& Market-Neutrality Diagnostics",
        subtitle=f"{escape_latex(m['product_name'])}  $\\vert$  Rebalancing Sensitivity, Breadth Persistence \\& OLS Regression",
        meta_line=f"Analysis Window: {escape_latex(period_str)}  $\\vert$  Primary Model: 6-Month Rebalanced Target Allocation",
        logo_rel_path=logo_rel_path,
        right_tag="METHODOLOGY APPENDIX",
        compact=True,
    )

    legal_page = _build_legal_appendix_page(
        meta=m,
        logo_rel_path=logo_rel_path,
        as_of_str=as_of_str,
        apply_fees=apply_fees,
        mgt_fee_annual=mgt_fee_annual,
        perf_fee=perf_fee,
        n_strategies=n_strats,
    )

    return rf"""{preamble}
\begin{{document}}

%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
%% PAGE 1: EXECUTIVE OVERVIEW, MONTHLY RETURNS, STATS & PERFORMANCE CHARTS
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
{page1_header}

\noindent
\begin{{tcolorbox}}[arc=3pt, colback=white, colframe=blueaccent, boxrule=0.55pt, leftrule=2.6pt, left=7pt, right=7pt, top=4.5pt, bottom=4.5pt, before skip=0pt, after skip=0pt]
{{\fontsize{{6.8}}{{8.2}}\selectfont\bfseries\textcolor{{blueaccent}}{{\trackedcaps{{Investment Objective \& Strategy Overview}}}}}}\\[2.5pt]
{{\fontsize{{7.9}}{{10.2}}\selectfont\textcolor{{inkblack}}{{%
\textbf{{Ath\'en\'ee Lazarus Alpha}} is an Actively Managed Certificate (AMC) managed by Ath\'en\'ee Investment SA designed to deliver consistent, uncorrelated absolute returns across equity market cycles. The portfolio allocates to a curated basket of niche, systematic, and high-turnover capacity-constrained hedge fund strategies capturing pure idiosyncratic alpha. By combining orthogonal return streams with disciplined risk governance, the Product targets a zero-beta profile balancing strong risk-adjusted compounding with rigorous drawdown mitigation.%
}}}}
\end{{tcolorbox}}

\vspace{{0.62em}}
{monthly_box}

\vspace{{0.65em}}
{stats_panels}

\vspace{{0.60em}}
\begin{{center}}
    \includegraphics[width=\textwidth, height=0.295\textheight, keepaspectratio]{{combined_growth_worst20_sp500.pdf}}
\end{{center}}

\clearpage
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
%% PAGE 2: TARGET ALLOCATION & PRODUCT KEY TERMS / SERVICE PROVIDERS
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
{page2_header}

\insttableopen{{Target Strategy Allocation \& Sleeve Profiles}}
{{\renewcommand{{\arraystretch}}{{1.30}}%
\setlength{{\tabcolsep}}{{4.5pt}}%
\fontsize{{7.4}}{{9.0}}\selectfont
\begin{{tabularx}}{{\linewidth}}{{@{{\hspace{{4.5pt}}}}>{{\raggedright\arraybackslash}}p{{4.35cm}} >{{\raggedright\arraybackslash}}X >{{\raggedleft\arraybackslash}}p{{1.45cm}}@{{\hspace{{4.5pt}}}}}}
\tbltopstrut\textbf{{Strategy Sleeve}} & \textbf{{Mandate \& Alpha Edge}} & \textbf{{Target Wt.}} \\
\tblheadrule
{chr(10).join(alloc_rows)}
\rowcolor{{softtint}}
{{\heavyfont Total Model Portfolio ({n_strats} Sleeves)}} & \textit{{Illustrative target weights; subject to discretionary active rebalancing by the Investment Manager.}} & {{\heavyfont \textcolor{{blueaccent}}{{100.0\%}}}} \\
\tblbotrule
\end{{tabularx}}}}%
\insttableclose

\vspace{{0.75em}}

\noindent
\begin{{minipage}}[t]{{0.488\textwidth}}
\insttableopen{{Product Key Terms (Indicative Termsheet)}}
{{\renewcommand{{\arraystretch}}{{1.30}}%
\setlength{{\tabcolsep}}{{2pt}}%
\fontsize{{7.1}}{{8.5}}\selectfont
\begin{{tabularx}}{{\linewidth}}{{@{{\hspace{{2.5pt}}}}l >{{\raggedleft\arraybackslash}}X@{{\hspace{{2.5pt}}}}}}
\tbltopstrut Legal Structure & {escape_latex(m['sspa_type'])} \\ \tblrowrule
ISIN / Valoren & \textbf{{{escape_latex(m['isin'])}}} / {escape_latex(m['valoren'])} \\ \tblrowrule
Currency / Issue Price & {escape_latex(m['currency'])} / {escape_latex(m['issue_price'])} \\ \tblrowrule
Issue Size & Up to USD 10M (reopening clause) \\ \tblrowrule
Issue Date / Maturity & {escape_latex(m['issue_date'])} / Open-ended \\ \tblrowrule
Offering Type & Private Placement (Not Listed; max. 50) \\ \tblrowrule
Min. Trade Size & {escape_latex(m['min_trade_size'])} \\ \tblrowrule
Lock-Up Period & {escape_latex(m['lock_up'])} \\ \tblrowrule
Secondary Liquidity & {escape_latex(m['liquidity'])} \\ \tblrowrule
Management Fee & {escape_latex(m['management_fee'])} \\ \tblrowrule
Running Fee & {escape_latex(m['running_fee'])} \\ \tblrowrule
Performance Fee & {escape_latex(m['performance_fee'])} \\
\tblbotrule
\end{{tabularx}}}}%
\insttableclose
\end{{minipage}}\hfill
\begin{{minipage}}[t]{{0.488\textwidth}}
\insttableopen{{Parties, Service Providers \& Governance}}
{{\renewcommand{{\arraystretch}}{{1.30}}%
\setlength{{\tabcolsep}}{{2pt}}%
\fontsize{{7.1}}{{8.5}}\selectfont
\begin{{tabularx}}{{\linewidth}}{{@{{\hspace{{2.5pt}}}}l >{{\raggedleft\arraybackslash}}X@{{\hspace{{2.5pt}}}}}}
\tbltopstrut Issuer & \textbf{{AIS PCC Limited}} (Reg. No. 68802) \\ \tblrowrule
Protected Cell & {escape_latex(m['issuer_cell'])} \\ \tblrowrule
\tbltopstrut Investment Manager & \textbf{{{escape_latex(m['investment_manager'])}}} \\ \tblrowrule
IM Supervision & FINMA Reg. No. {escape_latex(m['im_finma_reg'])} ({escape_latex(m['im_so'])}) \\ \tblrowrule
IM UID / Domicile & {escape_latex(m['im_uid'])} / Geneva, CH \\ \tblrowrule
Distributor & {escape_latex(m['investment_manager'])} \\ \tblrowrule
Custodian \& Broker & {escape_latex(m['custodian_broker'])} \\ \tblrowrule
Paying Agent & {escape_latex(m['paying_agent'])} \\ \tblrowrule
Administrator & {escape_latex(m['administrator'])} \\ \tblrowrule
Calculation Agent & {escape_latex(m['calculation_agent'])} \\ \tblrowrule
Clearing / Depositary & {escape_latex(m['clearing'])} \\ \tblrowrule
Governing Law & {escape_latex(m['governing_law'])} \\
\tblbotrule
\end{{tabularx}}}}%
\insttableclose
\end{{minipage}}

\vspace{{0.45em}}
\noindent{{\fontsize{{6.6}}{{8.0}}\selectfont\textcolor{{footertext}}{{\textit{{Note: The summary above is strictly indicative and qualified in its entirety by the Base Prospectus dated {escape_latex(m['base_prospectus_date'])} and the Final Terms dated {escape_latex(m['final_terms_date'])}. Contact: \href{{mailto:{m['contact_email']}}}{{{escape_latex(m['contact_email'])}}} ({escape_latex(m['portfolio_manager'])}) $\vert$ Issuer Documentation: \href{{mailto:{m['issuer_email']}}}{{{escape_latex(m['issuer_email'])}}}.}}}}}}

\clearpage
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
%% PAGE 3: DETAILED UNDERLYING STRATEGY STATISTICS & CORRELATION MATRIX
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
{page3_header}

\insttableopen{{Underlying Strategy Performance \& Risk Metrics (Full Sleeve History)\textsuperscript{{4}}}}
{{\renewcommand{{\arraystretch}}{{1.36}}%
\setlength{{\tabcolsep}}{{2.6pt}}%
\fontsize{{6.9}}{{8.3}}\selectfont
\begin{{tabular*}}{{\linewidth}}{{@{{\hspace{{4.5pt}}}}l@{{\extracolsep{{\fill}}}}r r r r r r r r r r r r@{{\hspace{{4.5pt}}}}}}
\tbltopstrut\textbf{{Strategy Sleeve}} & \textbf{{CAGR}} & \textbf{{\shortstack[r]{{Ann.\\Vol}}}} & \textbf{{\shortstack[r]{{Proxy\\Sharpe}}}} & \textbf{{MDD}} & \textbf{{Calmar}} & \textbf{{\shortstack[r]{{Pos.\\Mos}}}} & \textbf{{\shortstack[r]{{Up\\Cap.}}}} & \textbf{{\shortstack[r]{{Down\\Cap.}}}} & \textbf{{\shortstack[r]{{Alpha\\(t-stat)}}}} & \textbf{{Beta}} & \textbf{{\shortstack[r]{{Corr\\SPX}}}} & \textbf{{\shortstack[r]{{N\\Mos}}}} \\
\tblheadrule
{chr(10).join(fund_stat_rows)}
\tblbotrule
\end{{tabular*}}}}%
\insttableclose

\vspace{{0.9em}}
\begin{{center}}
    \includegraphics[width=0.94\textwidth, height=0.49\textheight, keepaspectratio]{{correlation.pdf}}
\end{{center}}

\clearpage
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
%% PAGE 4: CRISIS STRESS-TESTING & ANNUAL CALENDAR-YEAR ATTRIBUTION
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
{page4_header}

\begin{{center}}
    \includegraphics[width=0.98\textwidth, height=0.395\textheight, keepaspectratio]{{worst_sp500_months.pdf}}

    \vspace{{0.85em}}

    \includegraphics[width=0.98\textwidth, height=0.395\textheight, keepaspectratio]{{yearly_returns_all_funds.pdf}}
\end{{center}}

\clearpage
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
%% PAGE 5: PORTFOLIO CONSTRUCTION & MARKET-NEUTRALITY DIAGNOSTICS
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
{page5_header}

\begin{{center}}
    \includegraphics[width=0.97\textwidth, height=0.255\textheight, keepaspectratio]{{4_strategies_growth.pdf}}

    \vspace{{0.55em}}

    \includegraphics[width=0.97\textwidth, height=0.265\textheight, keepaspectratio]{{monthly_sign_transitions.pdf}}

    \vspace{{0.55em}}

    \includegraphics[width=0.97\textwidth, height=0.255\textheight, keepaspectratio]{{scatter_6_month_reb_initial_alloc_vs_sp500.pdf}}
\end{{center}}

{legal_page}

\end{{document}}
"""


# ---------------------------------------------------------------------------
# Document 2: Executive Factsheet One-Pager (2 Pages: Summary + Legal Appendix)
# ---------------------------------------------------------------------------
def build_one_pager_factsheet_latex(
    strat_stats_fmt: Dict[str, Any],
    sp500_stats_fmt: Dict[str, Any],
    monthly_df: pd.DataFrame,
    pos_active_monthly: Dict[Tuple[int, int], Tuple[int, int]],
    pos_active_ytd: Dict[int, Tuple[int, int]],
    n_strategies: int,
    as_of_str: str,
    period_str: str,
    generated_str: str,
    logo_rel_path: Optional[str],
    apply_fees: bool = True,
    mgt_fee_annual: float = 0.005,
    perf_fee: float = 0.20,
    show_positive_as_pct: bool = False,
    show_breadth_sublabels: bool = True,
    theme: str = "swiss_blue",
    table_frame: str = "rounded",
    use_xelatex: bool = True,
    meta: Optional[Dict[str, str]] = None,
) -> str:
    """Assemble the crisp 2-page Executive Factsheet (Page 1 Summary + Page 2 Legal Shield)."""
    m = dict(PRODUCT_METADATA)
    if meta:
        m.update(meta)

    preamble = _latex_preamble(
        doc_title=f"{m['product_name']} — Executive Factsheet",
        generated_str=generated_str,
        as_of_str=as_of_str,
        theme=theme,
        use_xelatex=use_xelatex,
        table_frame=table_frame,
    )

    page1_header = _latex_page_header(
        title=escape_latex(m["product_name"]),
        subtitle=escape_latex(m["product_subtitle"]),
        meta_line=(
            f"\\textbf{{ISIN:}} {escape_latex(m['isin'])} \\quad $\\vert$ \\quad "
            f"\\textbf{{Valoren:}} {escape_latex(m['valoren'])} \\quad $\\vert$ \\quad "
            f"\\textbf{{Window:}} {escape_latex(period_str)} \\quad $\\vert$ \\quad "
            f"\\textbf{{As of:}} {escape_latex(as_of_str)}"
        ),
        logo_rel_path=logo_rel_path,
        right_tag="EXECUTIVE FACTSHEET",
        compact=False,
    )

    monthly_box = _build_monthly_matrix_latex(
        monthly_df=monthly_df,
        pos_active_monthly=pos_active_monthly,
        pos_active_ytd=pos_active_ytd,
        show_pct=show_positive_as_pct,
        show_breadth_sublabels=show_breadth_sublabels,
        apply_fees=apply_fees,
        mgt_fee_annual=mgt_fee_annual,
        perf_fee=perf_fee,
        table_frame=table_frame,
    )

    s = strat_stats_fmt
    b = sp500_stats_fmt
    rf0 = _tex_sym("rf0", use_xelatex)
    beta_spx = _tex_sym("beta_spx", use_xelatex)
    lt0 = _tex_sym("lt0", use_xelatex)
    tstat = _tex_sym("tstat", use_xelatex)

    legal_page = _build_legal_appendix_page(
        meta=m,
        logo_rel_path=logo_rel_path,
        as_of_str=as_of_str,
        apply_fees=apply_fees,
        mgt_fee_annual=mgt_fee_annual,
        perf_fee=perf_fee,
        n_strategies=n_strategies,
        is_full_factsheet=False,
    )

    return rf"""{preamble}
\begin{{document}}

%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
%% PAGE 1: EXECUTIVE FACTSHEET SUMMARY
%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%%
{page1_header}

% --- SLEEK ROUNDED 4-COLUMN INSTITUTIONAL KPI STRIP ---
\noindent
\begin{{tcolorbox}}[arc=3.8pt, colback=white, colframe=blueaccent, boxrule=0.65pt, left=2pt, right=2pt, top=5.5pt, bottom=5.5pt, before skip=0pt, after skip=0pt]
{{\renewcommand{{\arraystretch}}{{1.0}}%
\setlength{{\tabcolsep}}{{0pt}}%
\begin{{tabularx}}{{\linewidth}}{{>{{\centering\arraybackslash}}X !{{\color{{hairline}}\vrule width 0.45pt}} >{{\centering\arraybackslash}}X !{{\color{{hairline}}\vrule width 0.45pt}} >{{\centering\arraybackslash}}X !{{\color{{hairline}}\vrule width 0.45pt}} >{{\centering\arraybackslash}}X}}
{{\fontsize{{6.2}}{{7.5}}\selectfont\bfseries\textcolor{{blueaccent}}{{\trackedcaps{{Diversification}}}}}} &
{{\fontsize{{6.2}}{{7.5}}\selectfont\bfseries\textcolor{{blueaccent}}{{\trackedcaps{{Return Objective}}}}}} &
{{\fontsize{{6.2}}{{7.5}}\selectfont\bfseries\textcolor{{blueaccent}}{{\trackedcaps{{Volatility Target}}}}}} &
{{\fontsize{{6.2}}{{7.5}}\selectfont\bfseries\textcolor{{blueaccent}}{{\trackedcaps{{Risk Governance}}}}}} \\[4pt]
{{\fontsize{{11.5}}{{13.5}}\selectfont\heavyfont\textcolor{{inkblack}}{{{n_strategies}–15 Sleeves}}}} &
{{\fontsize{{11.5}}{{13.5}}\selectfont\heavyfont\textcolor{{inkblack}}{{20\% Net Target}}}} &
{{\fontsize{{11.5}}{{13.5}}\selectfont\heavyfont\textcolor{{inkblack}}{{5\% Ann. Target}}}} &
{{\fontsize{{11.5}}{{13.5}}\selectfont\heavyfont\textcolor{{inkblack}}{{5\% Max DD Target}}}} \\[3pt]
{{\fontsize{{6.4}}{{7.8}}\selectfont\textcolor{{footertext}}{{Uncorrelated Alpha Sources}}}} &
{{\fontsize{{6.4}}{{7.8}}\selectfont\textcolor{{footertext}}{{Sim. CAGR: {escape_latex(s.get('CAGR', '--'))}}}}} &
{{\fontsize{{6.4}}{{7.8}}\selectfont\textcolor{{footertext}}{{Sim. Vol: {escape_latex(s.get('Std', '--'))}}}}} &
{{\fontsize{{6.4}}{{7.8}}\selectfont\textcolor{{footertext}}{{Sim. MDD: {escape_latex(s.get('MDD', '--'))}}}}} \\
\end{{tabularx}}}}
\end{{tcolorbox}}

\vspace{{0.70em}}

\noindent
\begin{{tcolorbox}}[arc=3pt, colback=white, colframe=blueaccent, boxrule=0.55pt, leftrule=2.6pt, left=7pt, right=7pt, top=4.5pt, bottom=4.5pt, before skip=0pt, after skip=0pt]
{{\fontsize{{7.9}}{{10.2}}\selectfont\textcolor{{inkblack}}{{%
\textbf{{Strategy Summary:}} Ath\'en\'ee Lazarus Alpha is a zero-beta Actively Managed Certificate allocating across niche, systematic, and high-turnover capacity-constrained hedge fund strategies. Combining strictly uncorrelated alpha engines aims to deliver resilient compounding and robust capital preservation across market regimes.%
}}}}
\end{{tcolorbox}}

\vspace{{0.72em}}
{monthly_box}

\vspace{{0.78em}}

% --- PERFORMANCE & MARKET ANALYSIS PANELS ---
\noindent
\begin{{minipage}}[t]{{0.488\textwidth}}
\insttableopen{{Performance \& Risk (Simulated Net)\textsuperscript{{3}}}}
{{\renewcommand{{\arraystretch}}{{1.36}}%
\setlength{{\tabcolsep}}{{4pt}}%
\fontsize{{7.4}}{{8.8}}\selectfont
\begin{{tabular*}}{{\linewidth}}{{@{{\hspace{{4.5pt}}}}l@{{\extracolsep{{\fill}}}}rr@{{\hspace{{4.5pt}}}}}}
\tbltopstrut\textbf{{Metric}} & \textbf{{Lazarus}} & \textbf{{S\&P 500}} \\
\tblheadrule
CAGR (Annualized) & \textbf{{{escape_latex(s.get('CAGR', '--'))}}} & {escape_latex(b.get('CAGR', '--'))} \\ \tblrowrule
Annualized Volatility & \textbf{{{escape_latex(s.get('Std', '--'))}}} & {escape_latex(b.get('Std', '--'))} \\ \tblrowrule
Proxy Sharpe ({rf0}) & \textbf{{{escape_latex(s.get('Proxy Sharpe', '--'))}}} & {escape_latex(b.get('Proxy Sharpe', '--'))} \\ \tblrowrule
Sortino / Calmar Ratio & \textbf{{{escape_latex(s.get('Sortino', '--'))} / {escape_latex(s.get('Calmar', '--'))}}} & {escape_latex(b.get('Sortino', '--'))} / {escape_latex(b.get('Calmar', '--'))} \\ \tblrowrule
Maximum Drawdown & \textbf{{{escape_latex(s.get('MDD', '--'))}}} & {escape_latex(b.get('MDD', '--'))} \\ \tblrowrule
Positive Months & \textbf{{{escape_latex(s.get('Pos Months', '--'))}}} & {escape_latex(b.get('Pos Months', '--'))} \\
\tblbotrule
\end{{tabular*}}}}%
\insttableclose
\end{{minipage}}\hfill
\begin{{minipage}}[t]{{0.488\textwidth}}
\insttableopen{{Market Neutrality \& Equity Sensitivity\textsuperscript{{3}}}}
{{\renewcommand{{\arraystretch}}{{1.36}}%
\setlength{{\tabcolsep}}{{4pt}}%
\fontsize{{7.4}}{{8.8}}\selectfont
\begin{{tabular*}}{{\linewidth}}{{@{{\hspace{{4.5pt}}}}l@{{\extracolsep{{\fill}}}}r@{{\hspace{{4.5pt}}}}}}
\tbltopstrut\textbf{{Indicator (vs. S\&P 500)}} & \textbf{{Estimate}} \\
\tblheadrule
Annualized Alpha ({tstat}) & \textbf{{{escape_latex(s.get('Alpha (t-stat)', '--'))}}} \\ \tblrowrule
Market Beta ({beta_spx}) & \textbf{{{escape_latex(s.get('Beta', '--'))}}} \\ \tblrowrule
Correlation to S\&P 500 & \textbf{{{escape_latex(s.get('Corr SP500', '--'))}}} \\ \tblrowrule
Upside / Downside Capture & \textbf{{{escape_latex(s.get('Up Capture', '--'))} / {escape_latex(s.get('Down Capture', '--'))}}} \\ \tblrowrule
Crisis Hit Rate (SPX {lt0}) & \textbf{{{escape_latex(s.get('Crisis Hit Rate', '--'))}}} \\ \tblrowrule
Track Record Length & {escape_latex(str(s.get('N Months', '--')))} Months \\
\tblbotrule
\end{{tabular*}}}}%
\insttableclose
\end{{minipage}}

\vspace{{0.82em}}

% --- PRODUCT KEY TERMS & PARTIES PANELS ---
\noindent
\begin{{minipage}}[t]{{0.488\textwidth}}
\insttableopen{{Key Product Terms (Indicative)}}
{{\renewcommand{{\arraystretch}}{{1.36}}%
\setlength{{\tabcolsep}}{{3pt}}%
\fontsize{{7.2}}{{8.6}}\selectfont
\begin{{tabularx}}{{\linewidth}}{{@{{\hspace{{4.5pt}}}}l >{{\raggedleft\arraybackslash}}X@{{\hspace{{4.5pt}}}}}}
\tbltopstrut Structure & AMC (SSPA Code 1300) \\ \tblrowrule
ISIN / Valoren & \textbf{{{escape_latex(m['isin'])}}} / {escape_latex(m['valoren'])} \\ \tblrowrule
Currency / Issue Date & {escape_latex(m['currency'])} / {escape_latex(m['issue_date'])} \\ \tblrowrule
Min. Trade Size & 100 Certs (USD 100 Issue Price) \\ \tblrowrule
Management Fee & {escape_latex(m['management_fee'])} \\ \tblrowrule
Running Fee & {escape_latex(m['running_fee'])} \\ \tblrowrule
Performance Fee & {escape_latex(m['performance_fee'])} \\ \tblrowrule
Lock-Up / Liquidity & 6m Lock-Up; Qtrly (60d, 25 bps/side) \\
\tblbotrule
\end{{tabularx}}}}%
\insttableclose
\end{{minipage}}\hfill
\begin{{minipage}}[t]{{0.488\textwidth}}
\insttableopen{{Parties \& Contact Information}}
{{\renewcommand{{\arraystretch}}{{1.36}}%
\setlength{{\tabcolsep}}{{3pt}}%
\fontsize{{7.2}}{{8.6}}\selectfont
\begin{{tabularx}}{{\linewidth}}{{@{{\hspace{{4.5pt}}}}l >{{\raggedleft\arraybackslash}}X@{{\hspace{{4.5pt}}}}}}
\tbltopstrut Investment Manager & \textbf{{{escape_latex(m['investment_manager'])}}} \\ \tblrowrule
Regulation / UID & FINMA Reg. {escape_latex(m['im_finma_reg'])} ({escape_latex(m['im_so'])}) $\vert$ {escape_latex(m['im_uid'])} \\ \tblrowrule
Issuer / Calc. Agent & AIS PCC Limited (Reg. 68802) \\ \tblrowrule
Custodian \& Broker & Swissquote Bank Ltd (CH) \\ \tblrowrule
Paying Agent & European Depositary Bank SA \\ \tblrowrule
Administrator & Albecq Trust Company Ltd \\ \tblrowrule
Portfolio Manager & {escape_latex(m['portfolio_manager'])} \\ \tblrowrule
E-mail & \href{{mailto:{m['contact_email']}}}{{{escape_latex(m['contact_email'])}}} \\
\tblbotrule
\end{{tabularx}}}}%
\insttableclose
\end{{minipage}}

\vspace{{0.55em}}
\noindent{{\fontsize{{6.6}}{{8.0}}\selectfont\textcolor{{footertext}}{{\textit{{Note: Indicative summary qualified in its entirety by the Base Prospectus dated {escape_latex(m['base_prospectus_date'])} and Final Terms dated {escape_latex(m['final_terms_date'])}, available free of charge from \mbox{{\href{{mailto:{m['issuer_email']}}}{{{escape_latex(m['issuer_email'])}}}}} or Ath\'en\'ee Investment SA (\mbox{{\href{{https://{m['im_website']}}}{{{escape_latex(m['im_website'])}}}}}).}}}}}}

{legal_page}

\end{{document}}
"""


# ---------------------------------------------------------------------------
# Compilation, Local History Archiving & Timestamped Google Drive Sync
# ---------------------------------------------------------------------------
def compile_latex_pdf(
    tex_path: Path,
    clean_aux: bool = True,
    engine_bin: Optional[str] = None,
    prefer_xelatex: bool = True,
) -> Path:
    """Compile a .tex file twice (so LastPage resolves) with XeLaTeX (or pdflatex fallback)."""
    if engine_bin is None:
        _, engine_bin = find_latex_engine(prefer_xelatex=prefer_xelatex)

    tex_path = tex_path.resolve()
    cwd = tex_path.parent
    cmd = [engine_bin, "-interaction=nonstopmode", "-halt-on-error", tex_path.name]

    for pass_num in (1, 2):
        res = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True)
        if res.returncode != 0:
            tail = "\n".join(res.stdout.splitlines()[-45:])
            raise RuntimeError(
                f"{Path(engine_bin).name} failed on pass {pass_num} for {tex_path.name}:\n{tail}"
            )

    pdf_path = cwd / f"{tex_path.stem}.pdf"
    if not pdf_path.exists():
        raise RuntimeError(f"Expected PDF was not produced at {pdf_path}")

    if clean_aux:
        for ext in (".aux", ".log", ".out"):
            aux = cwd / f"{tex_path.stem}{ext}"
            if aux.exists():
                aux.unlink()

    return pdf_path


MANAGED_REPO_FOLDERS = {"latest", "history", "logs", "legacy_archive"}
KNOWN_LEGACY_DRIVE_FILES = [
    "presentation_technicals.pdf",
    "presentation_one_pager.pdf",
    "presentation.pdf",
    "presentation_admin.pdf",
]


def cleanup_legacy_drive_files(
    drive_dir: Path | str = DEFAULT_GDRIVE_DIR,
    extra_known_filenames: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Non-destructively tidy the root of the Google Drive folder by moving loose legacy files
    (e.g., `presentation_technicals.pdf`, `presentation_one_pager.pdf`, or any other unmanaged
    root items) into `<drive_dir>/legacy_archive/`.

    Never deletes any user file. If macOS CloudStorage TCC blocks directory enumeration
    (`os.listdir`), still checks and migrates known legacy filenames by exact path.
    """
    root = Path(drive_dir)
    result: Dict[str, Any] = {
        "moved": [],
        "skipped_listing": False,
        "status": "ok",
    }
    if not root.exists():
        result["status"] = f"drive_dir_not_found ({root})"
        return result

    legacy_dir = root / "legacy_archive"
    candidates: List[Path] = []

    try:
        for item in sorted(root.iterdir()):
            if item.name.startswith(".") or item.name == "Icon\r":
                continue
            if item.name in MANAGED_REPO_FOLDERS:
                continue
            candidates.append(item)
    except PermissionError:
        result["skipped_listing"] = True
        known = list(KNOWN_LEGACY_DRIVE_FILES) + list(extra_known_filenames or [])
        for name in known:
            p = root / name
            try:
                if p.exists():
                    candidates.append(p)
            except PermissionError:
                pass

    if candidates:
        legacy_dir.mkdir(parents=True, exist_ok=True)
        for src in candidates:
            dst = legacy_dir / src.name
            if dst.exists():
                stem = dst.stem
                suffix = dst.suffix
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                dst = legacy_dir / f"{stem}_archived_{stamp}{suffix}"
            try:
                shutil.move(str(src), str(dst))
                result["moved"].append(src.name)
            except Exception as exc:
                result["status"] = f"partial_error ({src.name}: {exc})"

    return result


def _write_structured_repository(
    repo_root: Path,
    full_pdf_path: Path,
    one_pager_pdf_path: Path,
    run_timestamp: str,
    generated_str: str,
    as_of_str: str,
    period_str: str,
    allocations: Dict[str, float],
    strat_stats_fmt: Dict[str, Any],
    sp500_stats_fmt: Dict[str, Any],
    apply_fees: bool,
    management_fee_annual: float,
    performance_fee: float,
) -> Dict[str, Path]:
    """
    Write the symmetrical institutional folder hierarchy to `repo_root` (used identically
    for both local `report/factsheet_history/` and Google Drive `Presentation_Final_Product/`):
      - latest/Athenee_Lazarus_Alpha_Factsheet.pdf
      - latest/Athenee_Lazarus_Alpha_Factsheet_OnePager.pdf
      - history/factsheet/Athenee_Lazarus_Alpha_Factsheet_<TIMESTAMP>.pdf
      - history/one_pager/Athenee_Lazarus_Alpha_Factsheet_OnePager_<TIMESTAMP>.pdf
      - logs/run_log.csv
      - logs/run_<TIMESTAMP>.json
    """
    latest_dir = repo_root / "latest"
    hist_fs_dir = repo_root / "history" / "factsheet"
    hist_op_dir = repo_root / "history" / "one_pager"
    logs_dir = repo_root / "logs"

    for d in (latest_dir, hist_fs_dir, hist_op_dir, logs_dir):
        d.mkdir(parents=True, exist_ok=True)

    full_latest_name = "Athenee_Lazarus_Alpha_Factsheet.pdf"
    op_latest_name = "Athenee_Lazarus_Alpha_Factsheet_OnePager.pdf"
    full_hist_name = f"Athenee_Lazarus_Alpha_Factsheet_{run_timestamp}.pdf"
    op_hist_name = f"Athenee_Lazarus_Alpha_Factsheet_OnePager_{run_timestamp}.pdf"

    full_latest_dst = latest_dir / full_latest_name
    op_latest_dst = latest_dir / op_latest_name
    full_hist_dst = hist_fs_dir / full_hist_name
    op_hist_dst = hist_op_dir / op_hist_name

    shutil.copy2(full_pdf_path, full_latest_dst)
    shutil.copy2(one_pager_pdf_path, op_latest_dst)
    shutil.copy2(full_pdf_path, full_hist_dst)
    shutil.copy2(one_pager_pdf_path, op_hist_dst)

    # 1. Append to master CSV log inside `logs/run_log.csv`
    log_csv_path = logs_dir / "run_log.csv"
    fieldnames = [
        "run_timestamp",
        "generated_at",
        "data_as_of",
        "window",
        "n_strategies",
        "cagr",
        "ann_vol",
        "proxy_sharpe",
        "mdd",
        "beta_spx",
        "alpha_tstat",
        "apply_fees",
        "factsheet_file",
        "one_pager_file",
    ]
    write_header = not log_csv_path.exists()
    with open(log_csv_path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if write_header:
            writer.writeheader()
        writer.writerow(
            {
                "run_timestamp": run_timestamp,
                "generated_at": generated_str,
                "data_as_of": as_of_str,
                "window": period_str,
                "n_strategies": len(allocations),
                "cagr": strat_stats_fmt.get("CAGR", ""),
                "ann_vol": strat_stats_fmt.get("Std", ""),
                "proxy_sharpe": strat_stats_fmt.get("Proxy Sharpe", ""),
                "mdd": strat_stats_fmt.get("MDD", ""),
                "beta_spx": strat_stats_fmt.get("Beta", ""),
                "alpha_tstat": strat_stats_fmt.get("Alpha (t-stat)", ""),
                "apply_fees": apply_fees,
                "factsheet_file": f"history/factsheet/{full_hist_name}",
                "one_pager_file": f"history/one_pager/{op_hist_name}",
            }
        )

    # 2. Write complete per-run JSON audit manifest inside `logs/run_<TIMESTAMP>.json`
    total_alloc = sum(allocations.values())
    alloc_weights = {
        k: round((v / total_alloc) * 100.0, 2) if total_alloc > 0 else 0.0
        for k, v in allocations.items()
    }
    manifest = {
        "run_timestamp": run_timestamp,
        "generated_at": generated_str,
        "product": {
            "name": PRODUCT_METADATA["product_name"],
            "isin": PRODUCT_METADATA["isin"],
            "valoren": PRODUCT_METADATA["valoren"],
            "issuer": PRODUCT_METADATA["issuer"],
            "investment_manager": PRODUCT_METADATA["investment_manager"],
        },
        "data_window": period_str,
        "data_as_of": as_of_str,
        "fee_model": {
            "apply_fees": apply_fees,
            "management_fee_annual": management_fee_annual,
            "performance_fee": performance_fee,
        },
        "allocations_usd_m": {k: float(v) for k, v in allocations.items()},
        "allocations_weight_pct": alloc_weights,
        "strategy_stats": strat_stats_fmt,
        "benchmark_sp500_stats": sp500_stats_fmt,
        "files": {
            "latest_factsheet": f"latest/{full_latest_name}",
            "latest_one_pager": f"latest/{op_latest_name}",
            "archived_factsheet": f"history/factsheet/{full_hist_name}",
            "archived_one_pager": f"history/one_pager/{op_hist_name}",
        },
    }
    manifest_path = logs_dir / f"run_{run_timestamp}.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    return {
        "latest_factsheet": full_latest_dst,
        "latest_one_pager": op_latest_dst,
        "history_factsheet": full_hist_dst,
        "history_one_pager": op_hist_dst,
        "run_log_csv": log_csv_path,
        "run_manifest_json": manifest_path,
    }


# ---------------------------------------------------------------------------
# Main Public Orchestrator (Called from target_pflio.ipynb or CLI)
# ---------------------------------------------------------------------------
def generate_all_factsheets(
    df_funds_full: pd.DataFrame,
    df_funds_alloc: pd.DataFrame,
    all_portfolios_df: pd.DataFrame,
    sp500: pd.Series,
    allocations: Dict[str, float],
    fund_qualifications: Optional[Dict[str, str]] = None,
    fund_short_names: Optional[Dict[str, str]] = None,
    fund_descriptions: Optional[Dict[str, str]] = None,
    primary_portfolio_col: str = "6-Month Reb Initial Alloc",
    apply_fees: bool = True,
    management_fee_annual: float = 0.005,
    performance_fee: float = 0.20,
    show_positive_funds_as_pct: bool = False,
    show_breadth_sublabels: bool = True,
    theme: str = "swiss_blue",
    table_frame: str = "rounded",
    prefer_xelatex: bool = True,
    report_dir: Path | str = DEFAULT_REPORT_DIR,
    admin_report_dir: Path | str = DEFAULT_ADMIN_REPORT_DIR,
    history_dir: Path | str = DEFAULT_HISTORY_DIR,
    drive_dir: Optional[Path | str] = DEFAULT_GDRIVE_DIR,
    copy_to_drive: bool = True,
    organize_drive: bool = True,
    regenerate_charts: bool = True,
    product_metadata: Optional[Dict[str, str]] = None,
    run_timestamp: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Generate both institutional LaTeX PDF factsheets (Full Factsheet + Executive One-Pager),
    export CSV datasets, archive timestamped copies locally into `report/factsheet_history/`,
    and sync timestamped copies to Google Drive.

    Presentation options:
      - theme: 'swiss_blue' (default), 'geneva_serif', or 'black_editorial'
      - table_frame: 'rounded' (default, crisp rounded borders), 'open' (borderless sides), or 'boxed' (sharp 0pt border)
      - show_breadth_sublabels: True (crisp black n/N under monthly returns) or False (pure returns)
      - prefer_xelatex: True (Helvetica Neue / Baskerville via XeLaTeX; falls back to pdflatex)
    """
    _resolve_theme(theme)
    engine_name, engine_bin = find_latex_engine(prefer_xelatex=prefer_xelatex)
    use_xelatex = engine_name == "xelatex"

    now = datetime.now()
    ts = run_timestamp or now.strftime("%Y%m%d_%H%M%S")
    generated_str = now.strftime("%d %b %Y %H:%M")

    report_path = Path(report_dir).resolve()
    admin_path = Path(admin_report_dir).resolve()
    history_path = Path(history_dir).resolve()
    gdrive_path = Path(drive_dir) if drive_dir is not None else None

    report_path.mkdir(parents=True, exist_ok=True)
    admin_path.mkdir(parents=True, exist_ok=True)
    history_path.mkdir(parents=True, exist_ok=True)

    selected_funds = [f for f in allocations.keys() if f in df_funds_full.columns]
    port_6m = all_portfolios_df[primary_portfolio_col].dropna()
    sp500_clean = sp500.dropna()
    common_idx = port_6m.index.intersection(sp500_clean.index)
    p_align = port_6m.loc[common_idx]
    s_align = sp500_clean.loc[common_idx]

    # 1. Quantitative statistics
    strat_raw = compute_stats_raw(p_align, s_align)
    sp500_raw = compute_stats_raw(s_align, s_align)
    strat_fmt = format_stats_dict(strat_raw)
    sp500_fmt = format_stats_dict(sp500_raw)

    as_of_dt = strat_raw["end_date"]
    start_dt = strat_raw["start_date"]
    as_of_str = as_of_dt.strftime("%b %Y")
    period_str = f"{start_dt.strftime('%b %Y')} – {as_of_dt.strftime('%b %Y')}"

    funds_stats_rows = []
    funds_index = []
    for f in selected_funds:
        raw_f = compute_stats_raw(df_funds_full[f], sp500_clean)
        if raw_f:
            funds_stats_rows.append(format_stats_dict(raw_f))
            funds_index.append(resolve_strategy_label(f, fund_short_names, DEFAULT_FUND_SHORT_NAMES))
    funds_stats_df = pd.DataFrame(funds_stats_rows, index=funds_index)

    # Monthly matrix + breadth
    monthly_df, pos_active_monthly, pos_active_ytd = build_monthly_matrix(p_align, df_funds_alloc)

    # Save CSV outputs in both working directories
    strat_csv_df = pd.DataFrame([strat_fmt], index=["Lazarus Alpha"])
    csv_monthly = monthly_df.map(lambda v: "-" if (pd.isna(v) or v == 0) else f"{v*100:.1f}%")
    csv_monthly.columns = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec", "YTD"]
    csv_monthly.index.name = "Year"

    for out_d in (report_path, admin_path):
        funds_stats_df.to_csv(out_d / "funds_statistics.csv")
        strat_csv_df.to_csv(out_d / "6m_strategy_statistics.csv")
        csv_monthly.to_csv(out_d / "6m_monthly_returns.csv")

    # 2. Generate crisp institutional charts into report_path
    if regenerate_charts:
        generate_report_charts(
            df_funds_full=df_funds_full,
            df_funds_alloc=df_funds_alloc,
            all_portfolios_df=all_portfolios_df,
            sp500=sp500_clean,
            selected_funds=selected_funds,
            fund_short_names=fund_short_names,
            out_dir=report_path,
            primary_portfolio_col=primary_portfolio_col,
        )

    # 3. Ensure Athénée logo is staged for pdflatex
    logo_full = _copy_logo(report_path)
    logo_admin = _copy_logo(admin_path)

    # 4. Build & compile Full Institutional Factsheet
    full_tex_str = build_full_factsheet_latex(
        strat_stats_fmt=strat_fmt,
        sp500_stats_fmt=sp500_fmt,
        funds_stats_df=funds_stats_df,
        monthly_df=monthly_df,
        pos_active_monthly=pos_active_monthly,
        pos_active_ytd=pos_active_ytd,
        allocations=allocations,
        fund_qualifications=fund_qualifications,
        fund_descriptions=fund_descriptions,
        as_of_str=as_of_str,
        period_str=period_str,
        generated_str=generated_str,
        logo_rel_path=logo_full,
        apply_fees=apply_fees,
        mgt_fee_annual=management_fee_annual,
        perf_fee=performance_fee,
        show_positive_as_pct=show_positive_funds_as_pct,
        show_breadth_sublabels=show_breadth_sublabels,
        theme=theme,
        table_frame=table_frame,
        use_xelatex=use_xelatex,
        meta=product_metadata,
    )
    full_tex_path = report_path / "factsheet.tex"
    full_tex_path.write_text(full_tex_str, encoding="utf-8")
    full_pdf_path = compile_latex_pdf(full_tex_path, clean_aux=True, engine_bin=engine_bin)

    # 5. Build & compile Executive Factsheet One-Pager (2 pages with Legal Shield)
    one_pager_tex_str = build_one_pager_factsheet_latex(
        strat_stats_fmt=strat_fmt,
        sp500_stats_fmt=sp500_fmt,
        monthly_df=monthly_df,
        pos_active_monthly=pos_active_monthly,
        pos_active_ytd=pos_active_ytd,
        n_strategies=len(selected_funds),
        as_of_str=as_of_str,
        period_str=period_str,
        generated_str=generated_str,
        logo_rel_path=logo_admin,
        apply_fees=apply_fees,
        mgt_fee_annual=management_fee_annual,
        perf_fee=performance_fee,
        show_positive_as_pct=show_positive_funds_as_pct,
        show_breadth_sublabels=show_breadth_sublabels,
        theme=theme,
        table_frame=table_frame,
        use_xelatex=use_xelatex,
        meta=product_metadata,
    )
    one_pager_tex_path = admin_path / "factsheet_one_pager.tex"
    one_pager_tex_path.write_text(one_pager_tex_str, encoding="utf-8")
    one_pager_pdf_path = compile_latex_pdf(one_pager_tex_path, clean_aux=True, engine_bin=engine_bin)

    # 6. Symmetrical Structured Archiving (Local History + Google Drive)
    local_repo = _write_structured_repository(
        repo_root=history_path,
        full_pdf_path=full_pdf_path,
        one_pager_pdf_path=one_pager_pdf_path,
        run_timestamp=ts,
        generated_str=generated_str,
        as_of_str=as_of_str,
        period_str=period_str,
        allocations=allocations,
        strat_stats_fmt=strat_fmt,
        sp500_stats_fmt=sp500_fmt,
        apply_fees=apply_fees,
        management_fee_annual=management_fee_annual,
        performance_fee=performance_fee,
    )

    drive_repo: Optional[Dict[str, Path]] = None
    drive_cleanup_info: Optional[Dict[str, Any]] = None
    drive_status = "skipped"
    if copy_to_drive and gdrive_path is not None:
        try:
            if gdrive_path.exists():
                if organize_drive:
                    drive_cleanup_info = cleanup_legacy_drive_files(gdrive_path)
                drive_repo = _write_structured_repository(
                    repo_root=gdrive_path,
                    full_pdf_path=full_pdf_path,
                    one_pager_pdf_path=one_pager_pdf_path,
                    run_timestamp=ts,
                    generated_str=generated_str,
                    as_of_str=as_of_str,
                    period_str=period_str,
                    allocations=allocations,
                    strat_stats_fmt=strat_fmt,
                    sp500_stats_fmt=sp500_fmt,
                    apply_fees=apply_fees,
                    management_fee_annual=management_fee_annual,
                    performance_fee=performance_fee,
                )
                drive_status = "synced"
            else:
                drive_status = f"drive_dir_not_found ({gdrive_path})"
        except PermissionError as exc:
            drive_status = f"permission_denied ({exc})"
        except Exception as exc:
            drive_status = f"failed ({exc})"

    print(f"[OK] Full Factsheet compiled:      {full_pdf_path}")
    print(f"[OK] One-Pager Factsheet compiled: {one_pager_pdf_path}")
    print(f"[OK] Local latest & archive:       {local_repo['history_factsheet']}")
    print(f"[OK] Local one-pager archive:      {local_repo['history_one_pager']}")
    print(f"[OK] Local run log & manifest:     {local_repo['run_log_csv']}")
    print(f"[INFO] Google Drive sync status:   {drive_status}")
    if drive_repo is not None:
        print(f"[OK] Drive latest factsheet:       {drive_repo['latest_factsheet']}")
        print(f"[OK] Drive history factsheet:      {drive_repo['history_factsheet']}")
        print(f"[OK] Drive run log & manifest:     {drive_repo['run_log_csv']}")
    if drive_cleanup_info and drive_cleanup_info.get("moved"):
        print(f"[OK] Moved legacy Drive files -> legacy_archive/: {drive_cleanup_info['moved']}")
    elif drive_cleanup_info and drive_cleanup_info.get("skipped_listing"):
        print("[INFO] Drive root listing restricted by macOS sandbox; run `factsheet_pipeline.cleanup_legacy_drive_files()` in Jupyter/Terminal to sweep any other unknown loose files into `legacy_archive/`.")

    return {
        "run_timestamp": ts,
        "full_pdf": full_pdf_path,
        "one_pager_pdf": one_pager_pdf_path,
        "full_archive": local_repo["history_factsheet"],
        "one_pager_archive": local_repo["history_one_pager"],
        "local_repo": local_repo,
        "drive_repo": drive_repo,
        "drive_cleanup": drive_cleanup_info,
        "drive_status": drive_status,
        "run_log": local_repo["run_log_csv"],
        "strategy_stats": strat_fmt,
    }


# ---------------------------------------------------------------------------
# Portfolio Construction, Missing-Data & Fee Engine (Single Source of Truth)
# ---------------------------------------------------------------------------
def apply_fees(
    gross_returns: pd.Series,
    mgt_fee_annual: float = 0.005,
    perf_fee: float = 0.20,
) -> pd.Series:
    """Apply monthly management fee and High-Water-Mark performance fee to gross returns."""
    mgt_fee_monthly = mgt_fee_annual / 12.0
    net_returns = []
    hwm = 1.0
    current_nav = 1.0

    for ret in gross_returns:
        if pd.isna(ret):
            net_returns.append(np.nan)
            continue
        nav_before_fees = current_nav * (1.0 + ret)
        nav_after_mgt = nav_before_fees * (1.0 - mgt_fee_monthly)
        if nav_after_mgt > hwm:
            nav_after_all = nav_after_mgt - (nav_after_mgt - hwm) * perf_fee
            hwm = nav_after_all
        else:
            nav_after_all = nav_after_mgt
        net_returns.append((nav_after_all / current_nav) - 1.0)
        current_nav = nav_after_all

    return pd.Series(net_returns, index=gross_returns.index)


def construct_portfolios(
    df_funds: pd.DataFrame,
    allocations: Dict[str, float],
    apply_fees_flag: bool = True,
    management_fee_annual: float = 0.005,
    performance_fee: float = 0.20,
    strict: bool = False,
) -> Dict[str, Any]:
    """
    Construct the four target portfolios with dynamic 100% pro-rata recomposition across
    available sleeves whenever historical track records start later or have missing months:
      1. Monthly Equal Weight
      2. Drifting Initial Alloc
      3. Monthly Reb Initial Alloc
      4. 6-Month Reb Initial Alloc

    Returns both gross (`gross_portfolios_df`) and active net/gross (`all_portfolios_df`)
    DataFrames, plus aligned weights and active 6-month weight history.
    """
    missing_cols = [k for k in allocations if k not in df_funds.columns]
    if missing_cols:
        msg = f"Allocated fund(s) not found in dataset and excluded: {missing_cols}"
        if strict:
            raise KeyError(msg)
        print(f"[WARNING] {msg}")

    alloc_s = pd.Series(
        {k: float(v) for k, v in allocations.items() if k in df_funds.columns},
        dtype=float,
    )
    if alloc_s.empty or alloc_s.sum() <= 0:
        raise ValueError("No valid positive allocations matched columns in df_funds.")

    df_funds_alloc = df_funds[alloc_s.index].dropna(how="all")
    w_init = alloc_s / alloc_s.sum()

    # 1. Monthly Equal Weight (recomposed to 100% across available allocated funds)
    eq_gross = df_funds_alloc.mean(axis=1)

    # Dynamic target weights recomposed to 100% across available funds each month
    active_w = df_funds_alloc.notna().mul(alloc_s, axis=1)
    active_w = active_w.div(active_w.sum(axis=1).replace(0, np.nan), axis=0)
    active_w = active_w.where(df_funds_alloc.notna())

    # 2. Monthly Rebalanced Initial Allocation
    monthly_reb_gross = (df_funds_alloc * active_w).sum(axis=1, min_count=1)

    # 3. Drifting Initial Allocation
    cum_r = (1.0 + df_funds_alloc.fillna(0.0)).cumprod()
    w_drift = cum_r.shift(1).fillna(1.0).mul(alloc_s, axis=1).where(df_funds_alloc.notna())
    w_drift = w_drift.div(w_drift.sum(axis=1).replace(0, np.nan), axis=0)
    drifting_gross = (df_funds_alloc * w_drift).sum(axis=1, min_count=1)

    # 4. 6-Month Rebalanced Initial Allocation
    returns_6m: List[float] = []
    weights_6m_hist: List[pd.Series] = []
    cw = active_w.iloc[0].copy()
    for i in range(len(df_funds_alloc)):
        avail = df_funds_alloc.notna().iloc[i]
        cw_act = cw.where(avail)
        w_sum = cw_act.sum()
        if pd.notna(w_sum) and w_sum > 0:
            cw_act = cw_act / w_sum
        elif avail.any():
            cw_act = active_w.iloc[i].copy()
        else:
            cw_act = pd.Series(np.nan, index=alloc_s.index)

        weights_6m_hist.append(cw_act)
        returns_6m.append((df_funds_alloc.iloc[i] * cw_act).sum(min_count=1))

        if i + 1 < len(df_funds_alloc):
            if (i + 1) % 6 == 0:
                cw = active_w.iloc[i + 1].copy()
            else:
                drifted = cw_act * (1.0 + df_funds_alloc.iloc[i].fillna(0.0))
                d_sum = drifted.sum()
                cw = (drifted / d_sum) if (pd.notna(d_sum) and d_sum > 0) else active_w.iloc[i + 1].copy()

    returns_6m_gross = pd.Series(returns_6m, index=df_funds_alloc.index)
    weights_6m_df = pd.DataFrame(weights_6m_hist, index=df_funds_alloc.index)

    gross_portfolios_df = pd.DataFrame(
        {
            "Monthly Equal Weight": eq_gross,
            "Drifting Initial Alloc": drifting_gross,
            "Monthly Reb Initial Alloc": monthly_reb_gross,
            "6-Month Reb Initial Alloc": returns_6m_gross,
        }
    ).dropna()

    if apply_fees_flag:
        all_portfolios_df = gross_portfolios_df.apply(
            lambda col: apply_fees(col, management_fee_annual, performance_fee)
        )
    else:
        all_portfolios_df = gross_portfolios_df.copy()

    return {
        "allocations_s": alloc_s,
        "w_init": w_init,
        "df_funds_alloc": df_funds_alloc,
        "weights_6m_df": weights_6m_df,
        "gross_portfolios_df": gross_portfolios_df,
        "all_portfolios_df": all_portfolios_df,
        "missing_cols": missing_cols,
    }


def summarize_missing_data(
    df_full: pd.DataFrame,
    df_funds_alloc: pd.DataFrame,
    weights_6m_df: pd.DataFrame,
    allocations_s: pd.Series,
    fund_qualifications: Optional[Dict[str, str]] = None,
) -> Dict[str, pd.DataFrame]:
    """
    Produce concise allocation & missing-data diagnostics:
      - `allocation_overview`: per-manager weight, strategy label, date coverage & window gaps
      - `missing_by_year`: yearly count and names of selected funds with missing months
      - `missing_months`: month-level recomposition audit verifying 6M weights sum to 100%
    """
    w_init = allocations_s / allocations_s.sum()
    n_window = len(df_funds_alloc)

    overview_rows = []
    for f in allocations_s.index:
        s_full = df_full[f].dropna() if f in df_full.columns else pd.Series(dtype=float)
        s_win = df_funds_alloc[f]
        n_obs = int(s_win.notna().sum())
        overview_rows.append(
            {
                "Manager": f,
                "Strategy": resolve_strategy_label(f, fund_qualifications, DEFAULT_FUND_QUALIFICATIONS),
                "Target (M USD)": round(float(allocations_s[f]), 3),
                "Weight (%)": round(float(w_init[f]) * 100.0, 2),
                "First Month": s_full.index.min().strftime("%Y-%m") if len(s_full) else "N/A",
                "Last Month": s_full.index.max().strftime("%Y-%m") if len(s_full) else "N/A",
                "Window Obs": f"{n_obs}/{n_window}",
                "Missing Months": int(n_window - n_obs),
            }
        )
    allocation_overview = (
        pd.DataFrame(overview_rows)
        .sort_values("Weight (%)", ascending=False)
        .reset_index(drop=True)
    )

    year_rows = []
    for year in sorted(df_funds_alloc.index.year.unique()):
        yr_data = df_funds_alloc.loc[df_funds_alloc.index.year == year]
        miss_mask = yr_data.isna().any(axis=0)
        n_miss = int(miss_mask.sum())
        year_rows.append(
            {
                "Year": int(year),
                "Selected Funds": len(allocations_s),
                "Funds w/ Missing": n_miss,
                "Missing Fund Names": ", ".join(miss_mask[miss_mask].index) if n_miss > 0 else "None",
            }
        )
    missing_by_year = pd.DataFrame(year_rows).set_index("Year")

    month_rows = []
    for dt, row in df_funds_alloc.iterrows():
        missing = row[row.isna()].index.tolist()
        if missing:
            month_rows.append(
                {
                    "Month": dt.strftime("%Y-%m"),
                    "Active Funds": f"{int(row.notna().sum())}/{len(allocations_s)}",
                    "6M Reb Weight Sum (%)": round(float(weights_6m_df.loc[dt].sum()) * 100.0, 2),
                    "Missing Funds": ", ".join(missing),
                }
            )
    missing_months = pd.DataFrame(month_rows)

    return {
        "allocation_overview": allocation_overview,
        "missing_by_year": missing_by_year,
        "missing_months": missing_months,
    }


def analyze_annual_fees(
    gross_returns: pd.Series,
    mgt_fee_annual: float = 0.005,
    perf_fee: float = 0.20,
    initial_capital: float = 1_000_000.0,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Compute exact monthly and calendar-year fee breakdown from GROSS portfolio returns
    (management fee accrued monthly; performance fee charged above High-Water Mark).
    """
    gross_clean = gross_returns.dropna().copy()
    mgt_fee_monthly = mgt_fee_annual / 12.0
    rows = []
    hwm = 1.0
    nav = 1.0

    for dt, r_gross in gross_clean.items():
        nav_pre = nav * (1.0 + r_gross)
        mgt_amt = nav_pre * mgt_fee_monthly
        nav_mgt = nav_pre - mgt_amt
        if nav_mgt > hwm:
            perf_amt = (nav_mgt - hwm) * perf_fee
            nav_net = nav_mgt - perf_amt
            hwm = nav_net
        else:
            perf_amt = 0.0
            nav_net = nav_mgt
        r_net = (nav_net / nav) - 1.0
        rows.append(
            {
                "Date": dt,
                "Gross_Return": r_gross,
                "Net_Return": r_net,
                "Mgt_Fee_USD": mgt_amt * initial_capital,
                "Perf_Fee_USD": perf_amt * initial_capital,
                "Total_Fee_USD": (mgt_amt + perf_amt) * initial_capital,
                "NAV_after_fees": nav_net,
            }
        )
        nav = nav_net

    monthly_df = pd.DataFrame(rows).set_index("Date")
    monthly_df["Year"] = monthly_df.index.year

    yearly_rows = []
    start_cap = float(initial_capital)
    for year, grp in monthly_df.groupby("Year"):
        mgt_usd = float(grp["Mgt_Fee_USD"].sum())
        perf_usd = float(grp["Perf_Fee_USD"].sum())
        tot_usd = float(grp["Total_Fee_USD"].sum())
        end_cap = float(grp["NAV_after_fees"].iloc[-1]) * initial_capital
        gross_yr = float((1.0 + grp["Gross_Return"]).prod() - 1.0) * 100.0
        net_yr = float((1.0 + grp["Net_Return"]).prod() - 1.0) * 100.0
        yearly_rows.append(
            {
                "Year": str(int(year)),
                "Starting Capital (USD)": start_cap,
                "Ending Capital (USD)": end_cap,
                "Gross Return (%)": gross_yr,
                "Net Return (%)": net_yr,
                "Mgt Fee (USD)": mgt_usd,
                "Perf Fee (USD)": perf_usd,
                "50% Perf Fee (USD)": perf_usd * 0.50,
                "70% Perf Fee (USD)": perf_usd * 0.70,
                "Total Fee (USD)": tot_usd,
                "Total Fee (%)": (tot_usd / start_cap) * 100.0,
            }
        )
        start_cap = end_cap

    # Cumulative total row across full sample
    tot_mgt = float(monthly_df["Mgt_Fee_USD"].sum())
    tot_perf = float(monthly_df["Perf_Fee_USD"].sum())
    tot_all = float(monthly_df["Total_Fee_USD"].sum())
    cum_gross = float((1.0 + monthly_df["Gross_Return"]).prod() - 1.0) * 100.0
    cum_net = float((1.0 + monthly_df["Net_Return"]).prod() - 1.0) * 100.0
    final_cap = float(monthly_df["NAV_after_fees"].iloc[-1]) * initial_capital
    yearly_rows.append(
        {
            "Year": "Total",
            "Starting Capital (USD)": float(initial_capital),
            "Ending Capital (USD)": final_cap,
            "Gross Return (%)": cum_gross,
            "Net Return (%)": cum_net,
            "Mgt Fee (USD)": tot_mgt,
            "Perf Fee (USD)": tot_perf,
            "50% Perf Fee (USD)": tot_perf * 0.50,
            "70% Perf Fee (USD)": tot_perf * 0.70,
            "Total Fee (USD)": tot_all,
            "Total Fee (%)": (tot_all / initial_capital) * 100.0,
        }
    )

    yearly_summary_df = pd.DataFrame(yearly_rows).set_index("Year")
    return yearly_summary_df, monthly_df


def summarize_portfolios(
    all_portfolios_df: pd.DataFrame,
    sp500: pd.Series,
) -> pd.DataFrame:
    """Compact summary table comparing all constructed portfolios against the S&P 500."""
    sp500_clean = sp500.dropna()
    common_idx = all_portfolios_df.index.intersection(sp500_clean.index)
    cols_keep = [
        "CAGR",
        "Std",
        "Proxy Sharpe",
        "MDD",
        "Calmar",
        "Pos Months",
        "Crisis Hit Rate",
        "Alpha (t-stat)",
        "Beta",
        "Corr SP500",
    ]
    rows = []
    names = []
    for col in all_portfolios_df.columns:
        fmt = format_stats_dict(compute_stats_raw(all_portfolios_df[col].loc[common_idx], sp500_clean))
        rows.append({k: fmt.get(k, "--") for k in cols_keep})
        names.append(col)
    fmt_spx = format_stats_dict(compute_stats_raw(sp500_clean.loc[common_idx], sp500_clean))
    rows.append({k: fmt_spx.get(k, "--") for k in cols_keep})
    names.append("S&P 500")
    return pd.DataFrame(rows, index=names)


# ---------------------------------------------------------------------------
# Standalone Portfolio Runner (mirrors target_pflio.ipynb exact parameters)
# ---------------------------------------------------------------------------
def run_standalone(
    data_path: Path = DEFAULT_DATA_PATH,
    start_date: str = "2022-01-01",
    cutoff_date: str = "2026-11-01",
    apply_fees: bool = True,
    management_fee_annual: float = 0.005,
    performance_fee: float = 0.20,
    theme: str = "swiss_blue",
    table_frame: str = "rounded",
    show_breadth_sublabels: bool = True,
    prefer_xelatex: bool = True,
    copy_to_drive: bool = True,
) -> Dict[str, Any]:
    """Run the full target portfolio estimation and factsheet build standalone without Jupyter."""
    df = pd.read_csv(data_path, parse_dates=["date"]).set_index("date")
    df.index = pd.to_datetime(df.index)

    allocations = {
        "vadantia": 0.25,
        "26_miles": 0.30,
        "h3im": 0.40,
        "north_fork_fund": 0.40,
        "counterpoint": 0.25,
        "eltican": 0.10,
        "hypernova": 0.25,
        "falcon_multistrat": 0.60,
    }
    funds = list(allocations.keys())
    cols_to_keep = [c for c in funds + ["sp500"] if c in df.columns]

    if "smithson" in df.columns:
        n_smithson = 2
        df["smithson"] = (df["smithson"] * n_smithson - (n_smithson - 1) * 0.04 / 12) * 0.65
    if "26_miles" in df.columns:
        df["26_miles"] *= 0.7
    if "counterpoint" in df.columns:
        df["counterpoint"] = df["counterpoint"] * 0.8 - 0.02 / 12
    if "sam_capital" in df.columns:
        df["sam_capital"] = df["sam_capital"] * 4 - 3 * 0.04 / 12

    df = df[cols_to_keep]
    df_full = df.copy()
    df_win = df[(df.index >= pd.to_datetime(start_date)) & (df.index <= pd.to_datetime(cutoff_date))]

    df_funds_full = df_full[[f for f in funds if f in df_full.columns]].dropna(how="all")
    df_funds = df_win[[f for f in funds if f in df_win.columns]].dropna(how="all")

    port = construct_portfolios(
        df_funds=df_funds,
        allocations=allocations,
        apply_fees_flag=apply_fees,
        management_fee_annual=management_fee_annual,
        performance_fee=performance_fee,
    )

    return generate_all_factsheets(
        df_funds_full=df_funds_full,
        df_funds_alloc=port["df_funds_alloc"],
        all_portfolios_df=port["all_portfolios_df"],
        sp500=df_full["sp500"].dropna(),
        allocations=allocations,
        apply_fees=apply_fees,
        management_fee_annual=management_fee_annual,
        performance_fee=performance_fee,
        show_breadth_sublabels=show_breadth_sublabels,
        theme=theme,
        table_frame=table_frame,
        prefer_xelatex=prefer_xelatex,
        copy_to_drive=copy_to_drive,
    )


if __name__ == "__main__":
    run_standalone()
