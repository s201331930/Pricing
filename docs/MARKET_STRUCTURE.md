# TASI Market Structure Reference (Main Market equities)

As of 2026-12-26. Riyadh time (UTC+3, no DST).

**How this was sourced.** Exchange, Argaam and journal pages could not be opened from this container. Facts come from
search-engine extracts of the linked pages; only the GitHub READMEs and PyPI metadata were opened directly. Read the
official PDFs before trading real money.

**Flags.** `C` confirmed: official exchange text in the extract, or two or more independent sources. `S` single source.
`U` unverified: conflicting, garbled or undated. `NF` not found. `D` derived here by arithmetic.

## 1. Sessions

| Phase | Time | Flag | Source |
|---|---|---|---|
| Opening auction | 09:30-10:00, uncross at a random time 10:00:00-10:00:30 | C | [1], [2] |
| Continuous trading | 10:00-15:00 | C | [1], [2], [3] |
| Closing auction | 15:00-15:10, uncross at a random time 15:10:00-15:10:30 | C | [2], [4] |
| Trade-at-last (closing price only) | end of auction to 15:20 | C | [2], [3] |
| Post-trade (no matching) | 15:20-16:00 | S | [3] |
| Trading days | Sunday-Thursday, since 29 Jun 2013 | C | [5] |
| Ramadan 2023, 2024, 2025, 2026 | Hours unchanged each year | C | [6], [7], [8], [9] |
| Change of hours or days, 2023-2026 | None found | U (absence of evidence) | searches, Dec 2026 |

- 2026 closures seen: Founding Day 22 Feb; Eid al-Fitr 17-23 Mar (resumed 24 Mar); Eid al-Adha 24-28 May (resumed 31 May); National Day 23 Sep. `C`/`S` [3], [10]
- 183 trading days in 9M 2026, about 20 a month. `S` [11]
- An older notice with a 13:00 Ramadan close exists. It predates 2023 and must not be applied to this sample.

**For the backtest:** the first bar of the day contains the opening uncross. The last tradable continuous price is just
before 15:00. A flat-by-close exit can use the closing auction, but its fill price is not known when the order is sent.

## 2. Tick size

| Price band (SAR), from **29 Jun 2025** | Tick | Price band (SAR), **4 Jun 2017 - 26 Jun 2025** | Tick |
|---|---|---|---|
| below 25.00 | 0.01 | below 10.00 | 0.01 |
| 25.00-49.98 | 0.02 | 10.00-24.98 | 0.02 |
| 50.00-99.95 | 0.05 | 25.00-49.95 | 0.05 |
| 100.00-249.90 | 0.10 | 50.00-99.90 | 0.10 |
| 250.00-499.80 | 0.20 | 100.00 and above | 0.20 |
| 500.00 and above | 0.50 | | |

- New table `C`: exchange procedures, Table 2 [12]; Arabic press [13]; an independent open-source rebuild [14]. Effective date `C` [12], [15].
- Old table `C`: Tadawul 2017 announcement [16], [14].
- Changes in 2023-2026: only the one of 29 Jun 2025. No 2026 tick change found (`U`, absence of evidence).
- 27-28 Jun 2025 was a weekend. All resting orders were cancelled after the 26 Jun 2025 close. `C` [13], [17]
- Applies to Main Market and Nomu, excluding debt instruments. `C` [15]
- Not every band improved: below 10 and 250-499.80 are unchanged, and **500 and above went up from 0.20 to 0.50**. `D`

**One tick in bps** (`D`):

| Price | Old | New | | Price | Old | New |
|---|---|---|---|---|---|---|
| 5 | 20.0 | 20.0 | | 63.30 | 15.8 | 7.9 |
| 10 | 20.0 | 10.0 | | 99.95 | 10.0 | 5.0 |
| 24.99 | 8.0 | 4.0 | | 100 | 20.0 | 10.0 |
| 25 | 20.0 | 8.0 | | 249.90 | 8.0 | 4.0 |
| 49.98 | 10.0 | 4.0 | | 250 | 8.0 | 8.0 |
| 50 | 20.0 | 10.0 | | 500 | 4.0 | 10.0 |

**For the backtest:** choose the tick by date AND by the *raw, unadjusted* price at that time. Split- or
bonus-adjusted prices give the wrong band. Pooling results across 29 Jun 2025 mixes two cost regimes.

## 3. Price limits and volatility guards

| Rule | Value | Flag | Source |
|---|---|---|---|
| Daily limit, Main Market | +/-10% of previous close | C | [18] |
| New listings, first 3 trading days | +/-30% daily, plus +/-10% static | C | [18], [19] |
| From day 4 | +/-10% daily, static limit no longer applies | C | [18] |
| Volatility auction | 5 minutes, triggered by a static-limit breach | S (2020 report) | [20] |
| Volatility auction on seasoned stocks | None indicated, because they have no static limit | D | [18] |
| Closing auction limits | Same as the daily limits | S | [2] |

Seasoned stocks therefore have no circuit-breaker pause that we found, only the 10% wall. A long locked limit-down cannot
be sold. Exclude the first 3 days after listing.

**Order-handling changes late in 2026** (live execution, and any fill model):

| Date | Change | Flag | Source |
|---|---|---|---|
| 4 Oct 2026 | Market orders sweep up to **5 ticks**, and the remainder becomes a limit order at the last fill. Before: best price only | C | [21], [22] |
| 13 Dec 2026 | No broker internalisation; orders must reach the exchange gross | C | [23] |
| Approved Dec 2026 | Algorithmic orders capped at **20 per executed trade**, per registered trader, per stock, per day; excess may be charged. Market making and ETFs exempt | C | [24], [25] |
| same | Start date (1 Nov 2026 draft vs on publication, about 24 Dec 2026) and whether the "Very High Liquidity" group stays exempt | U | [24], [25], [26] |

## 4. Costs, settlement, same-day trading

| Item | Value | Flag | Source |
|---|---|---|---|
| Standard maximum commission | 0.155% per side, all-in before VAT | C | [27], [28] |
| Pass-through inside it | CMA 3.0 bps; exchange 0.9, settlement 0.5, safekeeping 0.1 bps (4.5 total). Another source gives 2.0 bps for the Tadawul group, so 5.0 | C on order of size, U on 4.5 vs 5.0 | [29], [27] |
| Zero-commission broker | Derayah, on Saudi equities since 18 Jan 2026; exchange and regulatory charges and VAT may still apply | C on the offer, U on what is still charged | [30], [31] |
| VAT | 15%, on commission | S | [28] |
| Minimum commission per order | NF | | |
| Settlement | T+2 since 23 Apr 2017 | C | [32] |

**Same-day buy, sell, rebuy with cash is possible.** Tadawul's equities FAQ says buyers can sell immediately without waiting
for settlement, and sellers get purchasing power immediately for new purchases [4]. The Tadawul CEO said the same at the T+2 launch:
buying power returns at once, and only cash withdrawal waits two days [33]. Sahm's help page says unsettled funds can be
traded but not withdrawn [34]. `C`. Counter-evidence: one broker blog says cash accounts cannot fully reuse proceeds
for two days [35], `S`. The rule permits it, so **get the chosen broker's policy in writing**. No pattern-day-trader rule was found (`NF`).

**Zero commission is not zero cost.** If pass-through fees still apply, the floor is about 9-10 bps per round trip before VAT and
spread (`D`). One full-capital round trip a day must net about 9.4-9.9 bps to reach 2% a month (`D`, 20-21 days).

## 5. Spread, liquidity, participants

| Measure | Value | Flag | Source |
|---|---|---|---|
| Midday quoted spread by liquidity group | **Group A 6.1 bps, Group E 33.0 bps** (single partial session, 15 Oct 2026) | S | [36], [37] |
| Value at best bid and ask | Group A SAR 20,000; Groups B-E SAR 6,400 (same session) | S | [37] |
| Share of trading value, Q3 2026 | Group A 88.7%; Groups B-E 11.3% | S | [37] |
| Market-maker maximum spread | Group A 0.65%, 80% presence; Group B 0.75%, 70%. These are obligations, not typical spreads | C | [38] |
| Average trade size | SAR 6,400 in 2025, down 86% from 2015 | S | [36] |
| Average daily value, 2024 | SAR 7.45bn | C (official) | [39] |
| Average daily value, 2025 | SAR 5.18bn (-30.5%) | C (official) | [39] |
| Average daily value, H1 / 9M 2026 | SAR 5.25bn / 4.89bn | S / S | [40], [11] |
| Average daily value, Nov 2026 | SAR 3.61bn | U | [41] |
| Most traded in 2025 | Al Rajhi (1120) SAR 86.7bn; Aramco (2222) 71.4bn; SNB (1180) 43.5bn | C | [39], [42] |
| Most trades in 2025 | Aramco 4.71m; Alinma (1150) 2.34m; Al Rajhi 2.25m | S | [42] |
| Often near the top on 2026 days | 1120, 2222, 1180, 1150, plus 2020, 2380 | U | [41], [43] |
| Individuals' share of value | About 53-54% in Feb 2025, of which "retail" about 30%; below 44% in 9M 2026 (implied by institutions above 56%) | U (garbled table; implied) | [44], [45] |
| Algorithmic share of value | About 25% (CMA chairman, Sep 2024) | S | [46] |
| Constituents of Group A | NF; reviewed every 1 Jan and 1 Jul | | [38] |

- **Capacity:** about SAR 20,000 at the best quote, even in the most liquid group. Larger orders walk the book.
- **Cost model check (`D`):** Al Rajhi near SAR 63 has a tick of 7.9 bps and Aramco near 26.6 has 7.5 bps, so a 6.1 bps group average means a large-cap spread of about one tick. The charter's **1/2 tick per side is the realistic crossing cost for Group A at midday**; 0 ticks assumes passive fills with no adverse selection; 1 tick per side is a fair stress. Groups B-E need more than 1 tick for many names.
- Spreads are widest near the open (section 6), exactly when breakout strategies trade. Midday figures understate their cost.

## 6. Published evidence on intraday behaviour

| Topic | Finding | Flag | Source |
|---|---|---|---|
| Spread shape | Saudi intraday patterns resemble other markets; the relative spread is highest at the open and falls through the first session (1990s data) | C, but old | [47], [48] |
| Limit vs market orders | Limit orders do better on average when filled; unfilled ones carry a significant cost | S (SSRN) | [49] |
| Block trades | Impact +0.5% for buys, -0.38% for sells. **Continuation after block buys, reversal after block sells.** Impact largest early in the day (inverse J). 1-minute data, all 124 firms, 2005-2008 | S (peer-reviewed), old | [50], [51] |
| Intraday momentum, first to last half hour | Significant in 12 of 16 markets, stronger when volatility is high and liquidity low. **Sample described as developed markets; no Saudi result found** | C abroad, NF Saudi | [52] |
| Overnight vs intraday returns | Many indices earn their return overnight and little or nothing intraday. No Saudi study found | C abroad, NF Saudi | [53] |
| Opening range breakout | No Saudi test found; foreign practitioner results are mixed | NF Saudi | |
| Day of week | Thursday mean return positive under the current calendar (daily data) | S (peer-reviewed) | [5] |
| Ramadan | Lower volatility and activity; return effect inconsistent between studies | C / U | [54], [55] |
| Earnings news | Abnormal returns before and after announcements (1,601 events, 2009-2014, daily) | S (peer-reviewed) | [56] |
| Lottery-type stocks | High recent maximum return (MAX) and high idiosyncratic volatility predict **lower** later returns, 2006-2018; linked to retail attention | S (peer-reviewed) | [57] |
| Short-term momentum | Mixed: negative momentum for heavily traded stocks, some short-run continuation (monthly data) | U | [58] |
| Tick reform of Jun 2025 | Range volatility of treated stocks fell 14.5% relative to controls (339 stocks, 40 days) | S (working paper) | [59] |
| Price-limit magnet effect | No Saudi study found; mixed abroad | NF Saudi | |
| Daily predictability | Drift and XGBoost did not beat a no-change forecast on 187 Saudi stocks; direction right 50-52% at 1 week to 1 month | S (open-source project) | [60] |
| Closing auction size | SAR 1.1bn (31 Mar 2026), 4.5bn (30 Nov 2026), 3.8bn (MSCI day, about 52% of that day's value, `D`) | S | [61], [62], [63] |
| Hourly volume profile, opening-hour share of value | NF; estimate from data | | |
| Account-level day-trader profitability in Saudi | NF | | |

**Evidence quality.** Nothing found shows a profitable, cost-adjusted intraday strategy on Saudi stocks. The Saudi
microstructure papers predate the closing auction, T+2, foreign access and the present tick table.

### Testable hypotheses (long only, flat by close), strongest prior first
1. **Continuation after abnormal buying volume.** Enter after an up bar with extreme relative volume, hold 30-120 minutes. Basis: Saudi 1-minute evidence [50].
2. **Fade of short, high-volume sell-offs** in Group A names, no negative news filing, exit in 15-60 minutes. Basis: reversal after block sells [50] and retail participation. Edge must exceed one full tick of round-trip spread.
3. **First-half-hour return predicts the last half hour**, entry about 14:30 and exit just before 15:00 or in the closing auction, only on high-volume or high-volatility days. Basis: 12 of 16 foreign markets [52]. One trade a day, so few costs but a hard ceiling on return.
4. **Negative filter: skip high-MAX, high-idiosyncratic-volatility names** and stocks near the +10% limit. Basis: Saudi evidence [57]. A selection filter for 1-3, not a standalone strategy.
5. **Opening range breakout, starting after 10:15-10:30**, with relative volume. Weakest prior: no Saudi evidence, and it trades when spreads are widest.

Null to beat: the open-to-close return may be about zero or negative, with gains overnight [53]. The charter forbids overnight holding,
so **measure the overnight/intraday split first**. If intraday drift is negative, every long-only strategy starts behind.

## 7. Free and public data

| Source | Coverage and limits | Flag |
|---|---|---|
| Yahoo Finance, `<code>.SR`, `^TASI.SR` (yfinance) | 1m: 7-8 days per request, up to about 30 days back; 5m-30m: 60 days; 1h: 730 days; daily: years | C on general limits [64], [65]; NF for `.SR` intraday quality and delay |
| Known Yahoo `.SR` faults | Late data, gaps, retroactive changes, zero-volume repeats, unadjusted rights and bonus issues, bad high/low on small caps | S [14] |
| [Reef-mohammed/Saudi-Stock-Forecasting](https://github.com/Reef-mohammed/Saudi-Stock-Forecasting) | `app_data/prices.parquet` (3.4 MB, reachable here through raw.githubusercontent.com): **daily closes only**, active companies, 2001 to 2026. Not intraday | C (file checked, contents not) |
| [msghamdy/tadawul-pulse](https://github.com/msghamdy/tadawul-pulse) | MIT. Main Market ticker list (`pipeline/data/main_market.csv`, as of 22 Sep 2026), tick and limit-price code, cleaning rules. No prices committed | C (opened) |
| [Kaggle salwaalzahrani](https://www.kaggle.com/datasets/salwaalzahrani/saudi-stock-exchange-tadawul) | Daily OHLC, volume, value, trades, 2000 to 2020, CC0. Kaggle login needed | C |
| [Kaggle abdulmalekx](https://www.kaggle.com/datasets/abdulmalekx/saudi-stocks-prediction-data-tadawul-2020-2026) | Daily, 16 companies, 2020-2026 | S |
| [sahmk](https://pypi.org/project/sahmk/) (PyPI 1.3.0, 11 Dec 2026) | Free: 100 requests a day, delayed quotes, **no history**. Paid Pro: 15-60min, 90 days. Business: 5min 90 days, 60min 1 year. 1min Enterprise only | C (README opened) |
| Saudi Exchange site | Daily and statistical reports; no free intraday history found | S |
| Free intraday TASI dataset on GitHub, Kaggle or Hugging Face | **NF** | |

**Consequence for the split.** Yahoo 1h data (about Dec 2024 to Dec 2026) spans the tick change of 29 Jun 2025, so the training half falls
largely in the old regime and the test in the new one. Yahoo 5m data (about 60 days) is all in the new regime, but it is
too short for a train/validate/test verdict and sits in an unusually low-turnover period.

## 8. Gaps and conflicts
- Spread by time of day, and spread per stock: NF. One partial session is the only recent spread evidence.
- Group A constituents, minimum commission, fees left under "zero commission", and final text of the algorithm cap: NF.
- Pass-through fees: 4.5 or 5.0 bps. Individuals' share of value: definitions differ between sources.
- Quote delay and closing-auction treatment in Yahoo `.SR` bars: to be measured by the data-quality team.

## Sources
[1] https://fi.saudiexchange.sa/wps/portal/international/general-information?locale=en
[2] https://www.saudiexchange.sa/wps/portal/saudiexchange/rules-guidance/capital-market-overview/closing-auction-and-trade-at-last
[3] https://mondovisione.com/media-and-resources/news/trading-hours-during-the-holy-month-of-ramadan-and-eid-al-fiter-holiday-for-the-2026320/ (Feb 2026)
[4] https://www.tadawul.com.sa/wps/portal/tadawul/knowledge-center/faq-label/faq-equities?locale=en (undated)
[5] https://vuir.vu.edu.au/46257/1/IMFI_2022_04_Alsayari.pdf (Alsayari and Wickremasinghe 2022)
[6] https://www.argaam.com/en/article/articledetail/id/1627303 (2023, year inferred from article order)
[7] https://www.argaam.com/en/article/articledetail/id/1708414 (2024, year inferred from article order)
[8] https://www.argaam.com/en/article/articledetail/id/1793779 (Feb 2025)
[9] https://www.argaam.com/en/article/articledetail/id/1878731 (Feb 2026)
[10] https://www.saudiexchange.sa/wps/portal/saudiexchange/about-saudi-exchange/exchange-media-centre/saudi-exchange-holiday-calendar?locale=ar
[11] https://alkhaircapital.com.sa/wp-content/uploads/2026/10/Saudi-Market-Performance-9M-2026-EN.pdf (5 Oct 2026)
[12] https://www.saudiexchange.sa/wps/wcm/connect/4b78093f-8d45-40bc-b906-9a02ecc2dfaf/Amended+Trading+and+Membership+Procedures.pdf?MOD=AJPERES (one of three editions returned by the search)
[13] https://slaati.com/2025/06/26/p2708826.html and https://www.okaz.com.sa/economy/saudi/2202084 (Jun 2025)
[14] https://github.com/msghamdy/tadawul-pulse (README opened, 26 Dec 2026)
[15] https://www.argaam.com/en/article/articledetail/id/1823880 and https://mondovisione.com/media-and-resources/news/the-saudi-exchange-amends-tick-size-bands-of-securities-to-enhance-market-effici-2025626 (26 Jun 2025)
[16] https://mondovisione.com/news/tadawul-announces-approval-of-securities-tick-size-amendment-2017522/ and https://www.argaam.com/en/article/articledetail/id/487772 (May 2017)
[17] https://qnb.com/sites/qnb/qnbfs/document/ar/enDMR29June2025
[18] Procedures section 11.5, same document family as [12]; https://www.saudiexchange.sa/wps/portal/saudiexchange/rules-guidance/capital-market-overview
[19] https://www.bloomberg.com/news/articles/2020-10-26/saudi-stock-market-triples-daily-trading-limit-for-new-listings
[20] https://annualreport2020.saudiexchange.sa/Resources/AnnualReport2020/mda/a_resilient_market.html
[21] https://mondovisione.com/media-and-resources/news/saudi-exchange-announces-enhancement-to-market-order-behavior-2026101 (1 Oct 2026)
[22] https://english.mubasher.info/news/21577835/Tadawul-updates-market-order-execution-mechanism
[23] https://www.argaam.com/en/article/articledetail/id/1947692 (Oct 2026)
[24] https://www.argaam.com/en/article/articledetail/id/1963545 (Dec 2026)
[25] https://ajel.sa/economy/hx5fphiyy (Dec 2026)
[26] https://cma.gov.sa/en/MediaCenter/NEWS/Pages/CMA_N_4125.aspx (Sep 2026 draft)
[27] https://www.argaam.com/en/article/articledetail/id/1546615 (about 2021-22); 2.0 + 3.0 split also in https://github.com/raf3khan/rafay-portfolio/pull/15 (code comment)
[28] https://bitarabi.com/%D8%B4%D8%B1%D9%83%D8%A7%D8%AA-%D8%AA%D8%AF%D8%A7%D9%88%D9%84-%D8%A7%D9%84%D8%A3%D8%B3%D9%87%D9%85-%D9%81%D9%8A-%D8%A7%D9%84%D8%B3%D8%B9%D9%88%D8%AF%D9%8A%D8%A9 (cap) and https://tadawulstocks.com/trade/costs/fees/ (VAT)
[29] https://www.sahmcapital.com/support/detail/saudi-arabia-stock-fees-schedule (undated)
[30] https://stockanalysis.com/quote/tadawul/4084/transcripts/745112-q2-2026/
[31] https://www.expatwealthplus.com/derayah-financial-review/ (2026)
[32] https://www.prnewswire.com/news-releases/saudi-stock-exchange-officially-transitions-to-t2-settlement-cycle-620440813.html
[33] https://www.argaam.com/ar/article/articledetail/id/463414 (about 2017)
[34] https://www.sahmcapital.com/support/detail/portfolio-details-description (undated)
[35] https://blog.afaq.trade/ar/%D8%AA%D8%AF%D8%A7%D9%88%D9%84-%D8%A7%D9%84%D8%A3%D8%B3%D9%87%D9%85/%D9%87%D9%84-%D8%A3%D8%B3%D8%AA%D8%B7%D9%8A%D8%B9-%D8%B4%D8%B1%D8%A7%D8%A1-%D9%88%D8%A8%D9%8A%D8%B9-%D8%A7%D9%84%D8%A3%D8%B3%D9%87%D9%85-%D9%81%D9%8A-%D9%86%D9%81%D8%B3-%D8%A7%D9%84%D9%8A%D9%88%D9%85/ (undated; page attribution inferred from the search result list)
[36] https://www.argaam.com/en/article/articledetail/id/1960637 (Dec 2026)
[37] https://www.argaam.com/en/article/articledetail/id/1962178 (Dec 2026; Argaam calls the group gap provisional)
[38] https://www.saudiexchange.sa/wps/portal/saudiexchange/trading/participants-directory/market-makers/obligations-incentives
[39] https://www.saudiexchange.sa/wps/wcm/connect/8e569a4e-343e-4a21-ad52-afec4bad1a73/Saudi+Exchange+Statistical+Annual+Report+2025en.pdf?MOD=AJPERES
[40] https://www.tadawulgroup.sa/wps/wcm/connect/ca91bb4f-0f0d-4759-b2bf-722e8e094deb/STG+H1+2026+Earnings+Presentation+-+English+FF.V.pdf?MOD=AJPERES&CVID=p-zmelX
[41] https://www.saudiexchange.sa/wps/portal/tadawul/home/ and https://www.saudiexchange.sa/Resources/Reports-v2/Monthly_en.html (live pages, month not shown on the second)
[42] https://www.sahmcapital.com/news/content/saudi-exchange-2025-report-aramco-2222-al-rajhi-1120-top-the-charts-2026-01-04
[43] https://alrajhi-capital.sa/-/media/Feature/AlRajhiCapital/ResearchListing/Daily-Reports/2026/july/DMR-English---26-July-2026.pdf
[44] https://www.saudiexchange.sa/wps/wcm/connect/6aed9bc8-ee18-4206-9a55-79b3da809735/Monthly+Trading+and+Ownership+By+Nationality+Report+28-2-2025.pdf?MOD=AJPERES&CACHEID=ROOTWORKSPACE-6aed9bc8-ee18-4206-9a55-79b3da809735-plrKd91
[45] https://maaal.com/news/details/56--%D8%AD%D8%B5%D8%A9-%D8%AA%D8%AF%D8%A7%D9%88%D9%84%D8%A7%D8%AA-%D8%A7%D9%84%D9%85%D8%B3%D8%AA%D8%AB%D9%85/ (2026)
[46] https://www.argaam.com/en/article/articledetail/id/1752342
[47] https://econpapers.repec.org/article/eeejbfina/v_3a24_3ay_3a2000_3ai_3a8_3ap_3a1323-1357.htm (Al-Suhaibani and Kryzanowski, JBF 2000)
[48] https://www.researchgate.net/publication/222666069 (same paper; spread decline is as cited by later papers)
[49] https://papers.ssrn.com/sol3/papers.cfm?abstract_id=271450
[50] https://bura.brunel.ac.uk/handle/2438/5049 (Alzahrani, Gregoriou and Hudson; JIFMIM 2013)
[51] https://www.sciencedirect.com/science/article/abs/pii/S1566014112000106 (Emerging Markets Review 2012)
[52] https://centaur.reading.ac.uk/95566/1/Accepted-Version.pdf (Li, Sakkas and Urquhart 2022)
[53] https://arxiv.org/pdf/2010.01727 (Knuteson; preprint)
[54] https://www.sciencedirect.com/science/article/abs/pii/S0275531905000334
[55] https://koreascience.kr/article/JAKO202118057815276.page
[56] https://www.emerald.com/imefm/article/11/3/416/177864/Earnings-announcements-stock-price-reaction-and (Syed and Bajwa 2018)
[57] https://www.sciencedirect.com/science/article/abs/pii/S1544612321004426 (Finance Research Letters)
[58] https://www.koreascience.kr/article/JAKO202118057796272.page and https://www.researchgate.net/publication/311558620
[59] https://papers.ssrn.com/sol3/papers.cfm?abstract_id=6814010 (Baig, Chaudhry and Egginton 2026)
[60] https://github.com/Reef-mohammed/Saudi-Stock-Forecasting (README opened, 26 Dec 2026)
[61] https://www.argaam.com/en/article/articledetail/id/1892285
[62] https://www.argaam.com/en/article/articledetail/id/1957651
[63] https://www.argaam.com/en/article/articledetail/id/1861362 (24 Nov, year inferred as 2025)
[64] https://www.marketcalls.in/python/mastering-yfinance-the-ultimate-guide-to-analyzing-stocks-market-data-in-python.html (2026)
[65] https://ericpien.github.io/yfinance/reference/api/yfinance.download.html
