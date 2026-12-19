# Synthetic Intake Review Desk

A local portfolio demo for document intake: an exact retry is ignored; a changed document with the same intake ID is held for human review instead of replacing the original.

## Run it locally

Requires Python 3.10+ and Node.js 22.12+ (or a newer supported LTS).

```sh
npm ci --prefix review-ui
npm run build --prefix review-ui
python3 -m unittest discover -s tests
python3 -m ops_pack.review_queue --db ./review-desk-demo.sqlite
```

Open <http://127.0.0.1:8765>.

1. Click **Replay sample intake**. No additional review item is created.
2. Click **Send sample correction**. The card for `email:m8` shows the original **EUR 3,100** next to **EUR 3,500**, with **Approval blocked**.
3. Restart the server with the same SQLite file. The two versions and the block are still visible. Use a fresh database filename to reset the demo.

## What to inspect

- [React/TypeScript review screen](review-ui/src/main.tsx) displays the queue and conflicts.
- [Python HTTP API](ops_pack/review_queue.py) serves the UI and accepts the built-in scenarios.
- [SQLite intake and approval logic](ops_pack/core.py) handles retries, conflicts and the approval guard.
- [Tests](tests/test_review_queue.py) assert that both amounts survive, the original is unchanged, and the backend refuses approval while the conflict is unresolved.

All inputs are fictional; no model calls, credentials, or external services are used at runtime. The server binds to loopback. This is not a production deployment and the demo has no conflict-resolution UI.

MIT license. This standalone edition packages the synthetic review-desk project for portfolio review.

