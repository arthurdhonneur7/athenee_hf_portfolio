# CFD Arbitrage & Relative Value Strategies

This folder contains the quantitative due-diligence data and correlation analysis for **H3IM** and **North Fork Fund**.

## Fund Profiles

| Metric / Term | H3IM (Pollux Vertex) | North Fork Fund (Orion Vanguard) |
| :--- | :--- | :--- |
| **Fund Identifier** | `h3im` (ATH-265) | `north_fork_fund` (ATH-459) |
| **Strategy** | Systematic G10 & EM FX Swap Arbitrage Strategy | CFD Arbitrage |
| **Vehicle Structure** | Commingled Fund (Cayman Islands) | Commingled Fund (Cayman Islands) |
| **Fee Structure** | 2% Management / 20% Performance | 2% Management / 20% Performance |
| **Liquidity / Terms** | Quarterly Liquidity, No Lockup | Monthly Liquidity, No Lockup |
| **Min Investment** | $1,000,000 USD | $250,000 USD |
| **Track Record Span** | 2024-04 to 2026-06 (27 months) | 2024-04 to 2026-09 (30 months) |
| **Common Sample** | 2024-04 to 2026-06 (27 overlapping months) | 2024-04 to 2026-06 (27 overlapping months) |

## Strategy Overview & Key Correlation Insights

- **H3IM (FX Swap Arbitrage)**: Capitalizes on covered and uncovered interest rate parity dislocations across G10 and emerging market FX forward/swap curves.
- **North Fork Fund (CFD Arbitrage)**: Captures microstructural price discrepancies, funding-rate arbitrage, and index/single-stock CFD dispersion.
- **Statistical Independence**: Despite both operating as systematic arbitrage / market-neutral vehicles, their monthly return streams demonstrate virtually **zero linear correlation** (**Pearson $r = +0.1289$, $p = 0.5217$**) and **zero monotonic rank correlation** (**Spearman $\rho = +0.0118$, $p = 0.9536$**).
- **Portfolio Diversification**: Combining both strategies in an equal-weighted 50/50 portfolio generates an annualized return of **26.48%** at **1.27% annualized volatility**, achieving a Sharpe ratio of **20.89** (or **17.73** assuming $R_f = 4\%$) with **0% drawdown** across the entire 27-month period.
