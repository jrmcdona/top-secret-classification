# Back end

The API in [contracts/API.md](../contracts/API.md), in Python with FastAPI. Records are in Postgres, which is Supabase in production.

## Run it

```bash
docker compose up --build      # from the top folder
curl -X POST localhost:8080/api/items -H 'content-type: application/json' -d '{"channel":"web","text":"I saw Ray Colter at the truck stop."}'
curl -N localhost:8080/api/events
curl localhost:8080/api/releases -H 'authorization: Bearer local-officer'
```

## What's here

| File | Job |
|---|---|
| `dragnet/app.py` | The routes |
| `dragnet/models.py` | What a sender may send |
| `dragnet/store.py` | Everything that touches the database |
| `dragnet/worker.py` | Marks and routes each item. Runs inside the API for now |
| `dragnet/exchange.py` | Decides who may be told, and queues it for an officer |
| `dragnet/auth.py` | Checks Supabase sign-in |
| `dragnet/rules/` | The rules from `frontend/rules/`, in Python |

## What's missing

- Nothing calls the Exchange yet. An agent has to say who needs to know and draft the tear line, so `/api/releases` stays empty outside the tests.
- Files and audio. Only text can be sent.
- A limit on how often one sender may post.
- The website and the operations room still run on their own.

## Settings

| Variable | |
|---|---|
| `DATABASE_URL` | Needed. A secret |
| `SUPABASE_URL` | `https://….supabase.co`. Turns on real sign-in |
| `DEV_OFFICER_TOKEN` | A stand-in for signing in, on your own machine only. The API won't start with this and `SUPABASE_URL` together |
| `CORS_ORIGINS` | Websites that may call the API, with commas between |
| `RUN_WORKER` | `false` to run the API without the worker |

## Supabase

1. Create a project, then apply `supabase/migrations/`, with `supabase db push` or in the SQL editor.
2. Copy the connection string for the **pooler**. The direct one may need IPv6.
3. Use asymmetric signing keys for Auth. Older projects that share one secret for all tokens have to switch.
4. Make someone a release officer by setting `app_metadata.role` to `release_officer`, in SQL or with the admin API. Signing up is not enough.

## Azure Container Apps

Everything is in [`infra/`](../infra/), and the region is East US 2. No password or key is stored in GitHub.

1. Set up Supabase first, as above.
2. Open Azure Cloud Shell and choose Bash. You need to be an owner of the subscription, because the script gives out access.

   ```bash
   git clone https://github.com/jrmcdona/top-secret-classification && cd top-secret-classification
   bash infra/setup.sh
   ```

3. It shows what it will create and what that costs, and asks before it starts. Then it lists the models you already have, and gives the app access to the resource you choose. It creates no models.
4. Copy the values it prints into the repo's settings on GitHub.

From then on, every push to `main` that passes the tests is deployed. The job waits until the new version answers `/readyz`, and until then the old one keeps running.

- One copy always runs, or nothing works through the queue. More than one is safe.
- Changes to the tables aren't applied by the deployment. Apply a new migration first.
- After a new database password, run `setup.sh` again.
- A deleted key vault keeps its name for 90 days. To set up again after deleting everything, run `az keyvault purge --name <name>` first.
