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
        start=start,#'2000-01-01',
        #end= '2010-12-30',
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

    return {
        "final_capital": final_capital,
        "annual_return": annual_return,
        "annual_volatility": annual_volatility,
        "max_drawdown": max_drawdown,
        "sharpe": annual_return / annual_volatility
                if annual_volatility > 0
                else np.nan,
        "avg_cash_pct": avg_cash_pct,
        "max_cash_pct": max_cash_pct
    }

# ============================================================
# STATIC CASH
# ============================================================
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

    trim_reference = price_path[0]
    dip_reference = price_path[0]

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

        # ==========================
        # Trim winners
        # ==========================
        dip_reference = np.maximum(dip_reference, price_path[t])
        up_move = price_path[t] / trim_reference - 1
        down_move = price_path[t] / dip_reference - 1

        if up_move >= PROFIT_THRESHOLD:
            sale = stock_path[t] * SELL_PCT
            cash_path[t] += sale
            stock_path[t] -= sale

            trim_reference = price_path[t]
        # ==========================
        # Buy dip
        # ==========================
        elif down_move <= DIP_THRESHOLD:
            deploy = cash_path[t] * DEPLOY_PCT
            cash_path[t] -= deploy
            stock_path[t] += deploy

            dip_reference = price_path[t]

        portfolio_after_move = stock_path[t] + cash_path[t]
        cash_pct = cash_path[t] / portfolio_after_move 

        if cash_pct > p:
            excess_cash = cash_path[t] - portfolio_after_move * p
            cash_path[t] -= excess_cash
            stock_path[t] += excess_cash

        portfolio_path[t] = stock_path[t] + cash_path[t]

    return portfolio_path, return_path, cash_path


def generate_path_two_stage_dry_powder(
    initial_capital,
    dca,
    log_returns,
    p,
    first_dip_threshold,
    second_dip_threshold,
    profit_threshold,
    first_deploy_pct,
    second_deploy_pct,
    sell_pct
):

    # ==============================
    # Strategy parameters
    # ==============================

    FIRST_DIP_THRESHOLD = first_dip_threshold
    SECOND_DIP_THRESHOLD = second_dip_threshold
    PROFIT_THRESHOLD = profit_threshold

    FIRST_DEPLOY_PCT = first_deploy_pct
    SECOND_DEPLOY_PCT = second_deploy_pct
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

    already_deployed = False
    trim_reference = price_path[0]
    dip_reference = price_path[0]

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

        # ==========================
        # Trim winners
        # ==========================
        dip_reference = np.maximum(dip_reference, price_path[t])
        up_move = price_path[t] / trim_reference - 1
        down_move = price_path[t] / dip_reference - 1

        if up_move >= PROFIT_THRESHOLD:
            sale = stock_path[t] * SELL_PCT

            cash_path[t] += sale
            stock_path[t] -= sale

            trim_reference = price_path[t]
        # ==========================
        # Buy dip
        # ==========================            
        if not already_deployed:
            if down_move <= FIRST_DIP_THRESHOLD:
                deploy = cash_path[t] * FIRST_DEPLOY_PCT

                cash_path[t] -= deploy
                stock_path[t] += deploy

                dip_reference = price_path[t]
                already_deployed = True
        else:
            recovery_price = dip_reference / (1+ FIRST_DIP_THRESHOLD)
            if price_path[t] >= recovery_price:
                already_deployed = False
                

            if down_move <= SECOND_DIP_THRESHOLD:
                deploy = cash_path[t] * SECOND_DEPLOY_PCT

                cash_path[t] -= deploy
                stock_path[t] += deploy

                dip_reference = price_path[t]
                already_deployed = False
        
        portfolio_after_move = stock_path[t] + cash_path[t]
        cash_pct = cash_path[t] / portfolio_after_move 

        if cash_pct > p:
            excess_cash = cash_path[t] - portfolio_after_move * p
            cash_path[t] -= excess_cash
            stock_path[t] += excess_cash

        portfolio_path[t] = stock_path[t] + cash_path[t]

    return portfolio_path, return_path, cash_path

from itertools import product

# ============================================================
# RUN ANALYSIS
# ============================================================

import random

def random_search(
    ticker,
    trials=5000,
    export_excel=True
):

    _, log_returns = get_data(ticker)

    results = []

    # =====================================================
    # SEARCH SPACE
    # =====================================================

    cash_levels = np.arange(0.00, 0.31, 0.10)
    dip_thresholds = -np.arange(0.05, 0.80, 0.05)
    profit_thresholds = np.arange(0.00, 0.80, 0.05)
    deploy_pcts = np.arange(0.00, 1.05, 0.10)
    sell_pcts = np.arange(0.00, 0.20, 0.05)

    # =====================================================
    # REBALANCE
    # =====================================================

    for p in cash_levels:
        portfolio_path, return_path, cash_path = (
            generate_path_rebalance(
                initial_capital,
                dca,
                log_returns,
                p
            )
        )

        metrics = calculate_metrics(
            portfolio_path,
            return_path,
            cash_path
        )

        metrics["Strategy"] = (
            f"Rebalance p={int(p*100)}"
        )

        results.append(metrics)

    # =====================================================
    # RANDOM SEARCH - DRY POWDER
    # =====================================================

    for _ in range(trials):

        p = random.choice(cash_levels)
        dip_threshold = random.choice(dip_thresholds)
        profit_threshold = random.choice(profit_thresholds)
        deploy_pct = random.choice(deploy_pcts)
        sell_pct = random.choice(sell_pcts)

        portfolio_path, return_path, cash_path = (
            generate_path_dry_powder(
                initial_capital=initial_capital,
                dca=dca,
                log_returns=log_returns,
                p=p,
                dip_threshold=dip_threshold,
                profit_threshold=profit_threshold,
                deploy_pct=deploy_pct,
                sell_pct=sell_pct
            )
        )

        metrics = calculate_metrics(
            portfolio_path,
            return_path,
            cash_path
        )

        metrics["Strategy"] = (
            f"DryPowder "
            f"p={int(p*100)} "
            f"dip={int(abs(dip_threshold)*100)} "
            f"profit={int(profit_threshold*100)} "
            f"deploy={int(deploy_pct*100)} "
            f"sell={int(sell_pct*100)}"
        )

        results.append(metrics)

    # =====================================================
    # RANDOM SEARCH - TWO STAGE
    # =====================================================

    for _ in range(trials):

        p = random.choice(cash_levels)
        first_dip = random.choice(dip_thresholds)
        second_dip = random.choice(dip_thresholds)
        profit_threshold = random.choice(profit_thresholds)
        first_deploy = random.choice(deploy_pcts)
        second_deploy = random.choice(deploy_pcts)
        sell_pct = random.choice(sell_pcts)

        portfolio_path, return_path, cash_path = (
            generate_path_two_stage_dry_powder(
                initial_capital=initial_capital,
                dca=dca,
                log_returns=log_returns,
                p=p,
                first_dip_threshold=first_dip,
                second_dip_threshold=second_dip,
                profit_threshold=profit_threshold,
                first_deploy_pct=first_deploy,
                second_deploy_pct=second_deploy,
                sell_pct=sell_pct
            )
        )

        metrics = calculate_metrics(
            portfolio_path,
            return_path,
            cash_path
        )

        metrics["Strategy"] = (
            f"TwoStage "
            f"p={int(p*100)} "
            f"dip1={int(abs(first_dip)*100)} "
            f"dip2={int(abs(second_dip)*100)} "
            f"profit={int(profit_threshold*100)} "
            f"d1={int(first_deploy*100)} "
            f"d2={int(second_deploy*100)} "
            f"sell={int(sell_pct*100)}"
        )

        results.append(metrics)

    # =====================================================
    # SUMMARY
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
            "max_cash_pct"
        ]
    ]

    summary = summary.sort_values(
        "sharpe",
        ascending=False
    )

    if export_excel:
        summary.to_excel(
            "random_search_results.xlsx",
            index=False
        )

    return summary


def run_analysis(
    ticker,
    export_excel=True
):

    _, log_returns = get_data(ticker)

    results = []

    # =====================================================
    # PARAMETER GRIDS
    # =====================================================

    cash_levels = np.arange(0.00, 0.31, 0.10)
    dip_thresholds = -np.arange(0.05, 0.55, 0.05)
    profit_thresholds = np.arange(0.00, 0.55, 0.05)
    deploy_pcts = np.arange(0.00, 1.05, 0.10)
    sell_pcts = np.arange(0.00, 0.20, 0.05)

    # =====================================================
    # REBALANCE
    # =====================================================

    for p in cash_levels:

        portfolio_path, return_path, cash_path = (
            generate_path_rebalance(
                initial_capital,
                dca,
                log_returns,
                p
            )
        )

        metrics = calculate_metrics(
            portfolio_path,
            return_path,
            cash_path
        )

        metrics["Strategy"] = (
            f"Rebalance p={int(p*100)}"
        )

        results.append(metrics)

    # =====================================================
    # DRY POWDER
    # =====================================================

    drypowder_grid = product(
        cash_levels[1:],      # skip 0% cash
        dip_thresholds,
        profit_thresholds,
        deploy_pcts,
        sell_pcts
    )

    for (
        p,
        dip_threshold,
        profit_threshold,
        deploy_pct,
        sell_pct
    ) in drypowder_grid:

        portfolio_path, return_path, cash_path = (
            generate_path_dry_powder(
                initial_capital=initial_capital,
                dca=dca,
                log_returns=log_returns,
                p=p,
                dip_threshold=dip_threshold,
                profit_threshold=profit_threshold,
                deploy_pct=deploy_pct,
                sell_pct=sell_pct
            )
        )

        metrics = calculate_metrics(
            portfolio_path,
            return_path,
            cash_path
        )

        metrics["Strategy"] = (
            f"DryPowder "
            f"p={int(p*100)} "
            f"dip={int(abs(dip_threshold)*100)} "
            f"profit={int(profit_threshold*100)} "
            f"deploy={int(deploy_pct*100)} "
            f"sell={int(sell_pct*100)}"
        )

        results.append(metrics)

    # =====================================================
    # TWO STAGE DRY POWDER
    # =====================================================

    two_stage_grid = product(
        cash_levels[1:],
        dip_thresholds,
        dip_thresholds,
        profit_thresholds,
        deploy_pcts,
        deploy_pcts,
        sell_pcts
    )

    for (
        p,
        first_dip_threshold,
        second_dip_threshold,
        profit_threshold,
        first_deploy_pct,
        second_deploy_pct,
        sell_pct
    ) in two_stage_grid:

        '''        
        # Stage 2 must be deeper than stage 1
        if abs(second_dip_threshold) <= abs(first_dip_threshold):
            continue
        '''
        portfolio_path, return_path, cash_path = (
            generate_path_two_stage_dry_powder(
                initial_capital=initial_capital,
                dca=dca,
                log_returns=log_returns,
                p=p,
                first_dip_threshold=first_dip_threshold,
                second_dip_threshold=second_dip_threshold,
                profit_threshold=profit_threshold,
                first_deploy_pct=first_deploy_pct,
                second_deploy_pct=second_deploy_pct,
                sell_pct=sell_pct
            )
        )

        metrics = calculate_metrics(
            portfolio_path,
            return_path,
            cash_path
        )

        metrics["Strategy"] = (
            f"TwoStage "
            f"p={int(p*100)} "
            f"dip1={int(abs(first_dip_threshold)*100)} "
            f"dip2={int(abs(second_dip_threshold)*100)} "
            f"profit={int(profit_threshold*100)} "
            f"d1={int(first_deploy_pct*100)} "
            f"d2={int(second_deploy_pct*100)} "
            f"sell={int(sell_pct*100)}"
        )

        results.append(metrics)

    # =====================================================
    # SUMMARY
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
            "max_cash_pct"
        ]
    ]

    summary = summary.sort_values(
        "sharpe",
        ascending=False
    )

    print(summary)

    if export_excel:
        summary.to_excel(
            f"{ticker}_summary.xlsx",
            index=False
        )

    return summary

random_search('QQQ', 1000)