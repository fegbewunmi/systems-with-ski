"""A back-of-envelope value estimate for the customer conversation. Every input is an assumption to agree with the customer.

    python3 roi.py
"""


def estimate(quotes_per_week=25, minutes_now=20, minutes_assisted=5, hourly_value=40.0, tokens_per_quote=2700, dollars_per_million_tokens=5.0):
    hours_week = quotes_per_week * (minutes_now - minutes_assisted) / 60
    model_month = quotes_per_week * 52 / 12 * tokens_per_quote / 1_000_000 * dollars_per_million_tokens
    return {"hours_saved_per_week": round(hours_week, 2), "hours_saved_per_year": round(hours_week * 52),
            "value_of_time_per_month": round(hours_week * 52 / 12 * hourly_value), "reduction_in_preparation_time": f"{(1 - minutes_assisted / minutes_now):.0%}",
            "model_cost_per_month_at_assumed_price": round(model_month, 2)}


if __name__ == "__main__":
    for key, value in estimate().items():
        print(f"{key:<40}{value}")
    print("\nIllustrative. Excludes building, hosting, maintenance and training. Time saved is not the same as cash saved.")
