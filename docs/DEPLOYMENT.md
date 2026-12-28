# Deployment

How a merged change gets to the live site, what is in Azure, and what to do when something goes wrong.

- [The short version](#the-short-version)
- [What happens after a merge](#what-happens-after-a-merge)
- [How GitHub signs in to Azure](#how-github-signs-in-to-azure)
- [Settings in GitHub](#settings-in-github)
- [What is in Azure](#what-is-in-azure)
- [Set it up from nothing](#set-it-up-from-nothing)
- [Day to day](#day-to-day)
- [When a deployment fails](#when-a-deployment-fails)
- [Go back to an earlier version](#go-back-to-an-earlier-version)
- [What is not automatic](#what-is-not-automatic)

## The short version

Merge into `main`. Two workflows start by themselves, and nobody has to press anything:

| Workflow | Runs when | Does | Takes about |
|---|---|---|---|
| [`pages.yml`](../.github/workflows/pages.yml) | A merge changes something in `frontend/` | Publishes the site on GitHub Pages | Half a minute |
| [`evals.yml`](../.github/workflows/evals.yml) | Every push and every pull request | Tests everything. On `main`, it then deploys the API and the agents to Azure | 3 to 4 minutes |

**They don't wait for each other.** For a few minutes the new page can talk to the old back end. So a new page has to cope with an API that doesn't know the newest thing yet, and it is best not to demo in the middle of a deployment.

**A browser may show the old site for up to ten minutes,** because GitHub Pages lets it keep files that long. Ctrl+F5 gets the new one at once. Page and scripts always belong together: `pages.yml` puts the commit in the address of every script with [`frontend/version.sh`](../frontend/version.sh).

**The site isn't held back by a failed test.** Only the back end is. That is why a pull request should be green before it is merged.

## What happens after a merge

```mermaid
flowchart TD
  M[Merge into main] --> P{Did frontend/ change?}
  P -- yes --> G[pages.yml publishes the site]
  M --> R[Rules job: npm run evals]
  M --> B[Backend job: API evals, tests, a trial build]
  R --> D[Deploy job]
  B --> D
  D --> L[Sign in to Azure without a password]
  L --> I[Build the image, tagged with the commit]
  I --> Q[Push it to the container registry]
  Q --> A[Apply infra/app.bicep: the API and the agents]
  A --> O{Were the agents off before?}
  O -- yes --> S[Switch them off again]
  O -- no --> W[Wait until the new API answers /readyz]
  S --> W
  W --> F[Done]
```

1. **Tests.** Two jobs run side by side. If either fails, nothing is deployed.
2. **One image for everything.** The API and all eight agents are the same image, started with a different command. Its tag is the commit, so you can always tell what is running.
3. **`infra/app.bicep`** is applied each time. It describes the API and the agents, so adding an agent to its list creates a container for it, which costs money while it is on.
4. **The agents stay as they were.** The job looks if `dragnet-intake` is running before it starts, and switches the agents off afterwards if they were off.
5. **It waits up to about five minutes** for the new API to answer. If it never does, the job fails, and Azure keeps the old version running. The job only looks at the API, not at the agents.

Deployments run one at a time. Tips are safe during one: an agent that is told to stop gives its tip back, and what it was working on waits in Cosmos DB.

## How GitHub signs in to Azure

There is no password or key for this, anywhere.

1. The deploy job asks GitHub for a short-lived token that says "I am the `main` branch of this repository".
2. Azure trusts exactly that sentence, for one identity: `dragnet-github`. A pull request, another branch, or a fork can't use it.
3. That identity may change things in this one resource group, and push images to the registry. Nothing outside it.

The containers use another identity, `dragnet-app`. It can read and write the data, call the models, read the passcode, pull images, and read the logs. Access by key is switched off for Cosmos DB, storage, and the models.

## Settings in GitHub

In the repository, under **Settings > Secrets and variables > Actions**. `infra/setup.sh` prints the values.

| Kind | Name | What it is |
|---|---|---|
| Secret | `AZURE_CLIENT_ID` | Which identity GitHub uses |
| Secret | `AZURE_TENANT_ID` | Which directory it is in |
| Secret | `AZURE_SUBSCRIPTION_ID` | Which subscription |
| Variable | `AZURE_RESOURCE_GROUP` | `dragnet`. **This switches deployment on.** Without it the deploy job is skipped |
| Variable | `VOICE` | `true` takes recordings and runs the Transcriber. Leave it out to keep them off |

Under **Settings > Pages**, the source has to be **GitHub Actions**.

The page finds the API through its address in [`frontend/config.js`](../frontend/config.js). The API only answers pages from the GitHub Pages site of this account and from `http://localhost:8000`.

## What is in Azure

Everything is in one resource group, `dragnet`, in East US 2. Three files describe it:

| File | Holds | Applied |
|---|---|---|
| [`infra/models.bicep`](../infra/models.bicep) | The AI models | By `infra/setup.sh`, or by hand |
| [`infra/main.bicep`](../infra/main.bicep) | Everything that stays: data, registry, vault, logs, identities, rights | By `infra/setup.sh` |
| [`infra/app.bicep`](../infra/app.bicep) | The API and the agents | On every deployment |

| Resource | Job | Cost |
|---|---|---|
| Container app `dragnet-api` | The API. One copy is always awake, up to three | About 6 to 20 dollars a month |
| Container apps `dragnet-classify`, `-intake`, `-case`, `-skeptic`, `-liaison`, `-contact`, and with voice `-transcriber` | One for each agent. They have no address: they find their work in Cosmos DB | Only while they are on |
| Cosmos DB | Tips, messages, releases, cases | Free tier, and limited to it |
| AI resource `dragnet-ai-…` | Six models, paid by the token. An idle one costs nothing | By use. `DAILY_ITEMS` limits it to 200 tips a day |
| Container registry | The images | About 5 dollars a month |
| Storage | Recordings, for 90 days, and drawn faces | Very little |
| Key Vault | One secret, `officer-passcode`. Only for a reset, setting everyone loose, and deleting everything | Very little |
| Log Analytics and Application Insights | Logs and traces, for 30 days | Limited to 1 GB a day |

**With everything left on, expect about 30 to 100 dollars a month**, and the models on top. These are estimates from when it was set up. Look at Cost Management for the real numbers, and set a budget alert.

## Set it up from nothing

You need an Azure subscription in which you are the owner, and this repository on GitHub. In Azure Cloud Shell (Bash), from the top folder of the repository:

```bash
bash infra/setup.sh
```

1. It shows what it will create and what that costs, and waits for you to type `yes`.
2. It asks for a passcode of at least 20 characters. It is only needed to reset, to set everyone loose, and to delete everything.
3. It prints the values for GitHub. Add them as above, and **`AZURE_RESOURCE_GROUP` last**.
4. The next push to `main` deploys. The job's summary shows the address of the API.
5. Put that address in `frontend/config.js`, and merge it.

For another repository: `REPO=owner/name bash infra/setup.sh`. It is safe to run again. The free tier of Cosmos DB works once for each subscription.

## Day to day

```bash
bash infra/demo.sh on      # before a demo. Off again afterwards: bash infra/demo.sh off
az containerapp list -g dragnet -o table                              # what is running
az containerapp logs show -g dragnet -n dragnet-intake --follow       # what one agent writes
az containerapp show -g dragnet -n dragnet-api --query "properties.template.containers[0].image" -o tsv   # which commit is live
```

The **System logs** page shows the same logs in the browser. It needs a right that is described in [backend/README.md](../backend/README.md#azure).

**To change a setting of the API or an agent,** change `infra/app.bicep` and merge. A change in the Azure portal is lost with the next deployment.

## When a deployment fails

Open the run on GitHub, under **Actions**, and look at which part is red.

| What is red | What it means | What to do |
|---|---|---|
| `rules` or `backend` | A test or an eval failed. Nothing was deployed | Read the last lines, fix it, and merge again |
| Sign-in to Azure | A secret is missing or wrong, or the repository was renamed or moved | Run `infra/setup.sh` again, and compare the values |
| `Build and push the image` | The registry can't be reached, or it is full | Try again. Old images are never deleted by themselves. The registry holds 10 GB |
| `Deploy` | Azure refused something in `infra/app.bicep` | The message names the resource. In the portal, it is under **Deployments** in the resource group |
| `Wait until the new version answers` | The new API didn't start in time. The old one is still running | `az containerapp logs show -g dragnet -n dragnet-api --tail 100` |
| Everything is green, but tips don't move | The agents are off, or one of them keeps failing | `bash infra/demo.sh on`, then its log |
| `deploy` is skipped | It wasn't a push to `main`, or `AZURE_RESOURCE_GROUP` is missing | Nothing, for a pull request |

If a run failed for no clear reason, press **Re-run failed jobs** once before looking further.

## Go back to an earlier version

**The best way: revert.** Open the merged pull request on GitHub, press **Revert**, and merge the new pull request. The code and what is live stay the same, and it is live again in 3 to 4 minutes.

**Without changing the code:** under **Actions**, open the last good run of `evals` on `main`, and press **Re-run all jobs**. It deploys that commit again. For the site, do the same with `pages`. The next merge puts the newest version back.

**The data doesn't go back.** Neither way changes Cosmos DB. It has a backup every 24 hours, kept for two days, which Microsoft support restores on request.

## What is not automatic

- **`infra/main.bicep` and `infra/models.bicep`.** A new model, a new container in the database, or a new right needs `infra/setup.sh` again, or the one command at the top of `models.bicep`. Do that before you merge code that needs it.
- **Switching the agents on and off.** They never switch themselves off, so remember to after a demo.
- **Removing an agent.** Taking it out of `infra/app.bicep` leaves its container running. Delete it: `az containerapp delete -g dragnet -n dragnet-NAME`.
- **Clearing out old images** in the registry.
- **A test environment.** There is only one, and it is live.

To remove everything, for good: `az group delete --name dragnet`.
