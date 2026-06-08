import yfinance as yf
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt


initial_capital = 10000
dca = 200
rebalance_freq = 21
TRADING_DAYS = 252

# ============================================================
# DATA
# ============================================================

def get_data(ticker, start="2021-04-01"):
    prices = yf.download(
        ticker,
        start='2000-01-01',
        end= '2010-12-30',
        auto_adjust=True,
        progress=False
    )["Close"]

    log_returns = (
        np.log(prices)
        .diff()
        .dropna()
        .squeeze()
        .to_numpy()
    )

    return prices, log_returns

# ============================================================
# METRICS
# ============================================================

def calculate_metrics(portfolio_path, return_path, cash_path):
    final_capital = portfolio_path[-1]
    annual_return = np.mean(return_path) * TRADING_DAYS
    # risk metrics
    annual_volatility = np.std(return_path) * np.sqrt(TRADING_DAYS)
    running_max = np.maximum.accumulate(portfolio_path)
    drawdowns = (portfolio_path - running_max) / running_max
    max_drawdown = np.min(drawdowns)
    # cash metrics
    cash_proportion = cash_path/portfolio_path
    avg_cash_pct = np.mean(cash_proportion)
    max_cash_pct = np.max(cash_proportion)
    min_cash_pct = np.min(cash_proportion)

    return {
        "final_capital": final_capital,
        "annual_return": annual_return,
        "annual_volatility": annual_volatility,
        "max_drawdown": max_drawdown,
        "sharpe": annual_return / annual_volatility
                if annual_volatility > 0
                else np.nan,
        "avg_cash_pct": avg_cash_pct,
        "max_cash_pct": max_cash_pct, 
        "min_cash_pct": min_cash_pct
    }

# ============================================================
# STATIC CASH
# ============================================================
def generate_path_dry_powder(
    initial_capital,
    dca,
    log_returns,
    p,
    dip_threshold,
    profit_threshold,
    deploy_pct,
    sell_pct
):

    # ==============================
    # Strategy parameters
    # ==============================

    DIP_THRESHOLD = dip_threshold
    PROFIT_THRESHOLD = profit_threshold

    DEPLOY_PCT = deploy_pct
    SELL_PCT = sell_pct

    n_steps = len(log_returns)

    # ==============================
    # Portfolio tracking
    # ==============================

    portfolio_path = np.zeros(n_steps)
    stock_path = np.zeros(n_steps)
    cash_path = np.zeros(n_steps)
    return_path = np.zeros(n_steps)

    # Synthetic market price
    price_path = np.zeros(n_steps)

    portfolio_path[0] = initial_capital
    stock_path[0] = initial_capital * (1 - p)
    cash_path[0] = initial_capital * p

    return_path[0] = 0

    price_path[0] = 100.0
    reference_price = price_path[0]

    # ==============================
    # Simulation loop
    # ==============================

    for t in range(1, n_steps):

        # Market price evolution
        price_path[t] = price_path[t - 1] * np.exp(log_returns[t - 1])

        # Equity position evolution
        stock_path[t] = stock_path[t - 1] * np.exp(log_returns[t - 1])
        cash_path[t] = cash_path[t - 1]

        portfolio_before_actions = stock_path[t] + cash_path[t]
        return_path[t] = np.log(portfolio_before_actions/ portfolio_path[t - 1])

        # Monthly DCA goes entirely to cash
        if (t + 1) % rebalance_freq == 0:
            cash_path[t] += dca

        # Performance since last trigger
        move = price_path[t] / reference_price - 1

        # ==========================
        # Trim winners
        # ==========================
        if move >= PROFIT_THRESHOLD:
            sale = stock_path[t] * SELL_PCT

            stock_path[t] -= sale
            cash_path[t] += sale

            reference_price = price_path[t]
        
        # ==========================
        # Buy dip
        # ==========================
        elif move <= DIP_THRESHOLD:
            deploy = cash_path[t] * DEPLOY_PCT

            cash_path[t] -= deploy
            stock_path[t] += deploy

            reference_price = price_path[t]

        cash_pct = cash_path[t] / (stock_path[t] + cash_path[t])

        if cash_pct > p:
            excess_cash = cash_path[t] - portfolio_path[t] * p

            cash_path[t] -= excess_cash
            stock_path[t] += excess_cash

        portfolio_path[t] = stock_path[t] + cash_path[t]


    return portfolio_path, return_path, cash_path


def generate_path_rebalance(
    initial_capital,
    dca,
    log_returns,
    p
):
    n_steps = len(log_returns)
    
    # Portfolio values
    portfolio_path = np.zeros(n_steps)
    stock_path = np.zeros(n_steps)
    cash_path = np.zeros(n_steps)
    return_path = np.zeros(n_steps)

    portfolio_path[0] = initial_capital
    stock_path[0] = initial_capital * (1 - p)
    cash_path[0] = initial_capital * p
    return_path[0] = 0

    for t in range(1, n_steps):
        # Apply stock return
        stock_path[t] = stock_path[t-1] * np.exp(log_returns[t-1])
        cash_path[t] = cash_path[t-1]  # cash has 0 return for simplicity

        portfolio_path[t] = stock_path[t] + cash_path[t]
        return_path[t] = np.log(portfolio_path[t]/portfolio_path[t-1])

        if (t + 1) % rebalance_freq == 0:
            portfolio_path[t] = portfolio_path[t] + dca
            stock_path[t] = portfolio_path[t] * (1-p)
            cash_path[t] = portfolio_path[t] * p
        
    return portfolio_path, return_path, cash_path


def generate_path_two_stage_dry_powder(
    initial_capital,
    dca,
    log_returns,
    p,
    stage1_threshold,
    stage2_threshold,
    stage1_deploy,
    stage2_deploy,
    profit_threshold,
    sell_pct
):

    n_steps = len(log_returns)

    portfolio_path = np.zeros(n_steps)
    stock_path = np.zeros(n_steps)
    cash_path = np.zeros(n_steps)
    return_path = np.zeros(n_steps)

    price_path = np.zeros(n_steps)

    portfolio_path[0] = initial_capital
    stock_path[0] = initial_capital * (1 - p)
    cash_path[0] = initial_capital * p

    price_path[0] = 100.0

    return_path[0] = 0

    cycle_start_price = price_path[0]
    reference_price = price_path[0]

    deployed_once = False

    for t in range(1, n_steps):

        # ==========================
        # Market move
        # ==========================

        price_path[t] = price_path[t - 1] * np.exp(log_returns[t - 1])
        stock_path[t] = stock_path[t - 1] * np.exp(log_returns[t - 1])
        cash_path[t] = cash_path[t - 1]

        portfolio_before_actions = stock_path[t] + cash_path[t]
        return_path[t] = np.log(portfolio_before_actions / portfolio_path[t - 1])

        # ==========================
        # DCA
        # ==========================

        if (t + 1) % rebalance_freq == 0:
            cash_path[t] += dca

        # ==========================
        # Trim winners
        # ==========================

        cycle_gain = price_path[t] / cycle_start_price - 1

        if cycle_gain >= profit_threshold:

            sale = stock_path[t] * sell_pct

            stock_path[t] -= sale
            cash_path[t] += sale

        # ==========================
        # Stage 1 deployment
        # ==========================

        move = (
            price_path[t]
            / reference_price
            - 1
        )

        if (
            not deployed_once
            and move <= stage1_threshold
        ):

            deploy = (
                cash_path[t]
                * stage1_deploy
            )

            cash_path[t] -= deploy
            stock_path[t] += deploy

            deployed_once = True

            reference_price = price_path[t]

        # ==========================
        # Stage 2 deployment
        # ==========================

        elif (
            deployed_once
            and move <= stage2_threshold
        ):

            deploy = (
                cash_path[t]
                * stage2_deploy
            )

            cash_path[t] -= deploy
            stock_path[t] += deploy

            reference_price = price_path[t]

        # ==========================
        # Reset cycle
        # ==========================

        if (
            deployed_once
            and price_path[t]
            >= cycle_start_price
        ):

            deployed_once = False

            cycle_start_price = (
                price_path[t]
            )

            reference_price = (
                price_path[t]
            )

        portfolio_path[t] = (
            stock_path[t]
            + cash_path[t]
        )

    return (
        portfolio_path,
        return_path,
        cash_path
    )

# ============================================================
# RUN ANALYSIS
# ============================================================
def run_analysis(
    ticker,
    plot_results=True,
    export_excel=True
):

    _, log_returns = get_data(ticker)

    cash_levels = [0, 0.10, 0.20, 0.30]

    # Future parameter sweep support
    dip_thresholds = [-0.05, -0.10, -0.15, -0.20, -0.25, -0.30, -0.35, -0.40]
    profit_thresholds = [0.10, 0.15, 0.20, 0.25]

    deploy_pcts = [0.15, 0.20, 0.25, 0.30, 0.40, 0.50, 0.60, 0.80, 1.00]
    sell_pcts = [0.00, 0.05, 0.10, 0.15]

    results = []

    if plot_results:
        plt.figure(figsize=(14, 8))

    # =====================================================
    # REBALANCE STRATEGIES
    # =====================================================
    for p in cash_levels:

        portfolio_path, return_path, cash_path = generate_path_rebalance(
            initial_capital,
            dca,
            log_returns,
            p
        )

        metrics = calculate_metrics(
            portfolio_path,
            return_path,
            cash_path
        )

        metrics["Strategy"] = f"Rebalance {int(p*100)}%"

        results.append(metrics)

        if plot_results:
            plt.plot(
                portfolio_path,
                label=f"Rebalance {int(p*100)}%"
            )

    # =====================================================
    # DRY POWDER STRATEGIES
    # =====================================================
    for p in [0.10, 0.15, 0.20, 0.30]:
        for dip_threshold in dip_thresholds:
            for profit_threshold in profit_thresholds:
                for deploy_pct in deploy_pcts:
                    for sell_pct in sell_pcts:
                        portfolio_path, return_path, cash_path = generate_path_dry_powder(
                            initial_capital=initial_capital,
                            dca=dca,
                            log_returns=log_returns,
                            p=p,
                            dip_threshold=dip_threshold,
                            profit_threshold=profit_threshold,
                            deploy_pct=deploy_pct,
                            sell_pct=sell_pct
                        )

                        metrics = calculate_metrics(
                            portfolio_path,
                            return_path,
                            cash_path
                        )

                        metrics["Strategy"] = (
                            f"DryPowder "
                            f"p={int(p*100)}% "
                            f"dip={int(abs(dip_threshold)*100)} "
                            f"profit={int(profit_threshold*100)} "
                            f"deploy={int(deploy_pct*100)} "
                            f"sell={int(sell_pct*100)}"
                        )

                        results.append(metrics)

                        if plot_results:
                            plt.plot(
                                portfolio_path,
                                linestyle="--",
                                alpha=0.7,
                                label=f"DryPowder {int(p*100)}%"
                            )

    # =====================================================
    # PLOT
    # =====================================================
    if plot_results:
        plt.title(f"{ticker} Portfolio Paths")
        plt.ylabel("Portfolio Value")
        plt.legend()
        plt.grid(True)
        plt.show()

    # =====================================================
    # SUMMARY TABLE
    # =====================================================
    summary = pd.DataFrame(results)

    summary = summary[
        [
            "Strategy",
            "final_capital",
            "annual_return",
            "annual_volatility",
            "sharpe",
            "max_drawdown",
            "avg_cash_pct",
            "max_cash_pct", 
            "min_cash_pct"
        ]
    ]

    summary = summary.sort_values(
        "sharpe",
        ascending=False
    )

    print(summary)

    if export_excel:
        summary.to_excel("summary.xlsx", index=False)

    return summary

run_analysis('QQQ', False, True)