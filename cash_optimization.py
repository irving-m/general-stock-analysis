import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.stats import norm



mu_annual=0.15
sigma_annual=0.40
years=3

trading_days = 365
log_mu_daily = mu_annual / trading_days
log_sigma_daily = sigma_annual / np.sqrt(trading_days)
total_days = years * trading_days

start_capital=10000
dca_monthly = 200
rebalance_freq = 30  # days


cash_targets=[0.0, 0.10, 0.20, 0.30]


def rebalance_portfolio(stock, cash, dca, p):
    portfolio = stock + cash + dca
    target_stock = portfolio * (1-p)
    target_cash = portfolio * p

    return target_stock, target_cash


def generate_path(mu, sigma, start_capital, dca, n_steps, p):
    log_returns = np.random.standard_t(df=4, size=n_steps) / np.sqrt(2)
    log_returns = mu + sigma * log_returns

    # Portfolio values
    portfolio_path = np.zeros(n_steps)
    stock_path = np.zeros(n_steps)
    cash_path = np.zeros(n_steps)
    return_path = np.zeros(n_steps)

    portfolio_path[0] = start_capital
    stock_path[0] = start_capital * (1 - p)
    cash_path[0] = start_capital * p
    return_path[0] = 0

    for t in range(1, n_steps):
        # Apply stock return
        stock_path[t] = stock_path[t-1] * np.exp(log_returns[t-1])
        cash_path[t] = cash_path[t-1]  # cash has 0 return for simplicity
        
        return_path[t] = (stock_path[t] + cash_path[t])/portfolio_path[t-1] - 1

        # DCA every 30 days
        if (t + 1) % rebalance_freq == 0:
            stock_path[t], cash_path[t] = rebalance_portfolio(stock_path[t], cash_path[t], dca, p)
        
        portfolio_path[t] = stock_path[t] + cash_path[t]
        
    return portfolio_path, return_path
    

def run_montecarlo(mu, sigma, start_capital, dca, n_steps, p, n=500):
    portfolio_paths = []
    return_paths = []
    for sim in range(n):       
        portfolio_path, return_path = generate_path(mu, sigma, start_capital, dca, n_steps, p)
        portfolio_paths.append(portfolio_path)
        return_paths.append(return_path)

    return portfolio_paths, return_paths    


def summarize_montecarlo(portfolio_paths, return_paths):
    final_capitals = []
    cagrs = []
    annual_returns = []
    annual_volatilities = []
    max_drawdowns = []

    for portfolio, returns in zip(portfolio_paths, return_paths):

        final_capitals.append(portfolio[-1])
        cagr = (portfolio[-1] / portfolio[0]) ** (1 / years) - 1
        annual_return = np.mean(returns) * trading_days
        annual_volatility = np.std(returns) * np.sqrt(trading_days)

        cagrs.append(cagr)
        annual_returns.append(annual_return)
        annual_volatilities.append(annual_volatility)

        running_max = np.maximum.accumulate(portfolio)
        drawdowns = (portfolio - running_max) / running_max

        max_drawdowns.append(np.min(drawdowns))

    return {
        "median_path": np.median(portfolio_paths, axis=0),
        # main metrics
        "final_capital": np.median(final_capitals),
        "cagr": np.median(cagrs),
        "annual_return": np.median(annual_returns),
        "annual_volatility": np.median(annual_volatilities),
        "max_drawdown": np.median(max_drawdowns),
        "sharpe": np.median(annual_returns)/np.median(annual_volatilities),
        # optional diagnostics
        "final_capital_p5": np.percentile(final_capitals, 5),
        "final_capital_p95": np.percentile(final_capitals, 95),
    }


def run_simulation():
    summary_rows = []

    plt.figure(figsize=(12, 6))

    for p in cash_targets:
        np.random.seed(301)

        portfolio_paths, return_paths = run_montecarlo(
            log_mu_daily,
            log_sigma_daily,
            start_capital,
            dca_monthly,
            total_days,
            p,
            n=500
        )

        stats = summarize_montecarlo(
            portfolio_paths,
            return_paths
        )

        # Plot median path
        plt.plot(
            stats["median_path"],
            label=f"Cash {p:.0%}"
        )

        # Store summary metrics
        summary_rows.append({
            "Cash %": f"{p:.0%}",
            "Final Capital": round(stats["final_capital"], 0),
            "CAGR": round(stats["cagr"] * 100, 2),
            "Return": round(stats["annual_return"] * 100, 2),
            "Volatility": round(stats["annual_volatility"] * 100, 2),
            "Max Drawdown": round(stats["max_drawdown"] * 100, 2),
            "Sharpe": round(stats["sharpe"], 2),
            "P5 Final": round(stats["final_capital_p5"], 0),
            "P95 Final": round(stats["final_capital_p95"], 0)
        })

    # Plot formatting
    plt.title("Median Portfolio Path by Cash Allocation")
    plt.xlabel("Trading Days")
    plt.ylabel("Portfolio Value ($)")
    plt.legend()
    plt.grid(alpha=0.3)
    plt.tight_layout()
    plt.show()

    # Summary table
    summary_df = pd.DataFrame(summary_rows)

    summary_df = summary_df.sort_values(
        by="Final Capital",
        ascending=False
    )

    print("\nMonte Carlo Summary\n")
    print(summary_df.to_string(index=False))

    return summary_df

run_simulation()