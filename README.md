# Systems with Ski

Code from the [Systems with Ski](https://www.youtube.com/@SystemsWithSki) videos. Each video
explains one system design or AI idea, and the code here is the working version of what's on
screen, so you can run it, break it, and change it yourself.

The topics stand on their own. Start with whichever one you need.

## System design

| Topic | What it covers | Code | Needs |
| --- | --- | --- | --- |
| Race conditions | Two buyers, one ticket, and the atomic conditional update that fixes it | [`system-design/race-conditions/`](system-design/race-conditions/) | Python 3 |
| Idempotency | Why retrying a payment can charge you twice, and idempotency keys | [`system-design/idempotency/`](system-design/idempotency/) | Python 3.11+, PostgreSQL (Docker or local) |

## Quick start

```bash
git clone https://github.com/fegbewunmi/systems-with-ski.git
cd systems-with-ski/system-design/race-conditions
python3 ticket_race.py
python3 -m unittest -v
```

Every folder has its own README with how the code works, what to look for when you run it,
and a few exercises.

## Found a bug or have a question?

Open an issue, or leave a comment on the video.

## License

MIT. See [LICENSE](LICENSE).
