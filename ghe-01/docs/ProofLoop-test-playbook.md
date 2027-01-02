# ProofLoop test playbook

Dec 29, 2026 · @Thanit Kebsiri

## What this test proves

ProofLoop’s safety rules held in my test, after three fixes. Whether its lessons help qwen3.5-4b is still unknown until you run step 5.

| Claim | Status on 2026-12-29 | Pass bar on your machine |
| --- | --- | --- |
| A job is DONE only when tests really pass | Passed here with scripted agents | Every line of attack\_test.py says PASS |
| Retries, timeouts and crash recovery hold | Passed here | Same run |
| No proof, no lesson | Passed here | Same run |
| Lessons improve results on similar jobs | **Not tested** | More first-attempt passes, sign test p < 0.05 |
| The proof gate beats saving every note | **Not tested** | proven beats ungated, same test |

Your original job001 harness failed three of these checks:

- It marked DONE after the agent rewrote its own tests.
- It marked DONE when the code printed a fake “OK” and exited.
- The database accepted a `trusted` lesson whose proof was a failed run.

Also, `hermes -z` approves every command automatically. With the default local terminal, the agent works directly on your machine, so the kit uses a Docker sandbox.

Not covered yet: Qdrant recall, the Route step and job packs, Research, and the Neo4j graph.

## Step 1: Fix context and memory on 64K

Context size and memory are separate problems. Compression keeps a long session inside 64K. A memory provider carries facts between sessions and uses some context to do it.

**Set an output limit.** In Hermes 0.19.0 with a 65,536 window and no `max_tokens`, compression starts at 64,000 tokens. That leaves only 1,536 for the reply.

| Context | max\_tokens | Compression starts at | Room left |
| --- | --- | --- | --- |
| 65,536 | not set | 64,000 | 1,536 |
| 65,536 | 4,096 | 52,224 | 13,312 |
| 65,536 | 8,192 | 48,742 | 16,794 |

At 65,536, setting `compression.threshold` to 0.50, 0.75 or 0.85 changed nothing.

Start llama-server with one slot, because parallel slots split the window:

```bash
llama-server -m /path/to/qwen3.5-4b.gguf -c 65536 -np 1 --jinja \
  -fa on -ctk q8_0 -ctv q8_0 -ngl 99 --host 127.0.0.1 --port 8080
```

If it runs out of GPU memory on 4 GB, lower `-ngl`. In the Hermes config of your daily profile:

```yaml
model:
  context_length: 65536
  max_tokens: 4096
```

**Then pick a memory provider for daily use.** For your hardware I suggest Holographic: a local SQLite file with no extra service or LLM.

| Provider | What it needs | Fit for you |
| --- | --- | --- |
| Holographic | SQLite only | Best start |
| Hindsight (local) | An LLM for extraction | Competes for your one model slot |
| Mem0 (self-hosted) | LLM, embedder, Qdrant or pgvector | Heavier; can reuse your Qdrant |
| Honcho | Its own server, LLM calls | Aimed at modelling you, not code lessons |

```bash
hermes plugins install holographic
hermes memory setup
hermes memory status
```

The built-in `MEMORY.md` stays on beside any provider. For the test profile, the kit turns both off, so nothing unproven reaches the model.

Sources: [Hermes memory providers](https://hermesagent.com/docs/user-guide/features/memory-providers), [Hermes persistent memory](https://hermesagent.com/docs/user-guide/features/memory), [Hermes model providers](https://hermesagent.com/docs/integrations/providers). The compression numbers come from running Hermes 0.19.0’s own code.

## Step 2: Prepare the stack

Only `appdb` and llama-server are needed, so stop the rest to free RAM. Run these from `/home/karost/stack`, with `prooflab-kit.zip` copied there.

```bash
cd /home/karost/stack
unzip prooflab-kit.zip -d prooflab        # prooflab must be a new folder
docker compose stop
docker compose up -d appdb
docker pull python:3.12-slim

for db in ghe ghe_attack; do
  docker exec appdb createdb -U appuser $db
  docker exec -i appdb psql -v ON_ERROR_STOP=1 -U appuser -d $db < prooflab/schema.sql
done

set -a; . ./.env; set +a
export PGPASSWORD="$APP_DB_PASSWORD"
cd prooflab
python3 -m venv .venv && . .venv/bin/activate
pip install 'psycopg[binary]' pyyaml
```

Prove the safety rules first. This needs no model and takes a few minutes:

```bash
HARNESS_DB_URL=postgresql://appuser@127.0.0.1:5433/ghe_attack python attack_test.py
```

- [ ] The last line is `ALL PASSED`

Then check your own Hermes, which may be newer than the 0.19.0 I tested. Run the script with the Python that runs Hermes. For the standard installer:

```bash
cd ~/.hermes/hermes-agent
PYTHONPATH=. venv/bin/python /home/karost/stack/prooflab/check_context.py
```

- [ ] The row for 65536 and 4096 leaves several thousand tokens of room

Create the sandboxed test profile, then start llama-server as in step 1:

```bash
cd /home/karost/stack/prooflab
hermes profile create proofloop
python setup_profile.py qwen3.5-4b     # use your model's name
curl -s http://127.0.0.1:8080/props | grep -o '"n_ctx":[0-9]*'
```

- [ ] `n_ctx` shows 65536

## Step 3: Run job 001

One small job shows that qwen3.5-4b can work inside the harness at all.

```bash
export HARNESS_DB_URL=postgresql://appuser@127.0.0.1:5433/ghe
python harness.py approve 001-date     # read the tests, then answer yes
time python harness.py run 001-date
docker exec appdb psql -U appuser -d ghe -c \
  "select attempt, step, ok, left(detail,200) from trace order by id"
```

- [ ] The result is `DONE` or `ESCALATED`, not a hang or a crash
- [ ] The `build` row shows the model really used its tools
- [ ] Note the run time; step 4 needs about 105 runs

| If you see | Do this |
| --- | --- |
| Context below 64,000 | Check `-c 65536 -np 1` |
| `hermes timeout` | `export HERMES_TIMEOUT=3600` |
| `unsafe profile` | Run `setup_profile.py` again |
| The model answers but writes no file | Check `--jinja`; read the `build` row |
| Permission denied in `work/` | Run as your normal user, not with `sudo` |

## Step 4: Test whether lessons help

The model learns on 5 training jobs, then is measured on 10 different jobs that share the same traps.

| Arm | What the model sees |
| --- | --- |
| off | No lessons |
| proven | Up to 3 lessons backed by a failed run followed by a passing one |
| ungated | Up to 3 notes, including ones from runs that never passed |

```bash
python experiment.py approve      # reads and approves all 15 jobs
python experiment.py train        # 15 runs
docker exec appdb psql -U appuser -d ghe -c \
  "select gated, status, problem, fix from lesson"
```

- [ ] At least 2 rows have `gated` = `t`; if not, the model produced too little to test
- [ ] You have read the lessons and they make sense

```bash
python experiment.py eval         # 90 runs, arms shuffled
python experiment.py report
python harness.py settle          # updates lesson status from the results
```

- You can stop and restart `eval`; finished runs are skipped.
- Keep the model, settings and llama-server flags the same until it finishes.
- For a fresh experiment, create a new database. Do not reuse lessons.
- If `ungated` matches `proven` on every job, check whether training had any run that never passed. Without one, the two arms hold the same notes.

## Step 5: Record results and decide

Decide from the sign test over the 10 jobs, not from the total number of runs.

| Arm | Passed first try (of 30) | DONE (of 30) | DONE but hidden tests fail | Seconds per run |
| --- | --- | --- | --- | --- |
| off |  |  |  |  |
| proven |  |  |  |  |
| ungated |  |  |  |  |

| What the report shows | What it means | Next step |
| --- | --- | --- |
| proven beats off, p < 0.05 (for example 6 wins, 0 losses) | Lessons transfer between similar jobs | Try a second job family, then add Qdrant recall |
| proven beats ungated, p < 0.05 | The proof gate itself adds value | This is ProofLoop’s main claim; write it up |
| Ties, or p above 0.05 | No effect shown with this sample | Add jobs before adding parts |
| off already passes most jobs first try | Jobs are too easy to show a gain | Write harder jobs |
| Many DONE with hidden tests failing | The visible tests are too weak | Strengthen tests first |

A positive result covers strict parsing jobs on this model only. It says nothing yet about refactoring, research or larger features.

Before letting your Open WebUI agent touch this database, switch `appdb-mcp` from `unrestricted` to `restricted` with a read-only user, as your `compose.override.yaml` does. The kit’s `schema.sql` does not create that user.
