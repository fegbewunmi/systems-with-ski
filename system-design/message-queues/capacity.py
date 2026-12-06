"""Back-of-the-envelope queue maths. No broker needed."""
import math


def capacity(workers, per_worker_rate):
    """Messages per second the workers can finish."""
    return workers * per_worker_rate


def backlog_growth(arrival_rate, workers, per_worker_rate):
    """Messages per second the queue grows by (0 if workers keep up)."""
    return max(0, arrival_rate - capacity(workers, per_worker_rate))


def backlog_after(seconds, arrival_rate, workers, per_worker_rate):
    return backlog_growth(arrival_rate, workers, per_worker_rate) * seconds


def workers_needed(arrival_rate, per_worker_rate):
    return math.ceil(arrival_rate / per_worker_rate)


def drain_time(backlog, arrival_rate, workers, per_worker_rate):
    """Seconds to clear a backlog while new work keeps arriving. None if never."""
    spare = capacity(workers, per_worker_rate) - arrival_rate
    return backlog / spare if spare > 0 else None


if __name__ == "__main__":
    print("100 orders/s arriving, 3 cooks, 20 orders/s each")
    print("  capacity          :", capacity(3, 20), "/s")
    print("  backlog growth    :", backlog_growth(100, 3, 20), "/s")
    print("  backlog after 60 s:", backlog_after(60, 100, 3, 20))
    print("  cooks needed      :", workers_needed(100, 20))
    print("  with 6 cooks, 2,400 waiting clears in", drain_time(2400, 100, 6, 20), "s")
