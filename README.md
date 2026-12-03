# Systems with Ski

Code from the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) videos. Each episode
explains one system design idea, and the code here is the working version of what's on screen,
so you can run it, break it, and change it yourself.

| Episode | Concept | Code | Needs |
| --- | --- | --- | --- |
| 1. Two people bought the last concert ticket | Race conditions and the atomic conditional update | [`episode-1-race-conditions/`](episode-1-race-conditions/) | Python 3 |
| 2. Why retrying a payment can charge you twice | Idempotency keys | [`episode-2-idempotency/`](episode-2-idempotency/) | Python 3.11+, PostgreSQL (Docker or local) |

## Quick start

```bash
git clone https://github.com/fegbewunmi/systems-with-ski.git
cd systems-with-ski

# Episode 1: no dependencies
cd episode-1-race-conditions
python3 ticket_race.py
python3 -m unittest -v
```

Episode 2 needs two Postgres databases. Its [README](episode-2-idempotency/README.md) has the
setup, with or without Docker.

Every folder has its own README with how the code works, what to look for when you run it,
and a few exercises.

## Found a bug or have a question?

Open an issue, or leave a comment on the video.

## License

MIT. See [LICENSE](LICENSE).
