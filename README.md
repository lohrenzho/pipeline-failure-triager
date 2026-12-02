# Pipeline failure triager

A small AI agent that reads a failed CI/CD log and tells you, in a few lines:

- **Failing step:** which job and step broke
- **Likely root cause:** the real error, not the noise after it
- **Suggested fix:** a concrete command, file or setting to change
- **Confidence:** high, medium or low, and why

It only **reads** logs. It never runs commands, edits code or touches Azure, so it can't break anything.

## How it works

```
failed run ──> download log ──> trim + mask secrets ──> Claude ──> triage in the job summary
```

1. `triage.py` reads a log file (or stdin).
2. It strips color codes, keeps the error lines and the end of the log if the log is huge, and masks things that look like passwords or tokens.
3. It sends the log to Claude (`claude-opus-5-5`) with a prompt that asks for the four-part answer above.
4. It prints the answer as Markdown, which GitHub and Azure DevOps both show nicely in a run summary.

## Files

| File | What it is |
|---|---|
| `triage.py` | The triager itself (about 200 lines, mostly comments and error handling) |
| `requirements.txt` | One dependency: the Anthropic Python SDK |
| `samples/` | Three realistic failed logs: Terraform init (Azure DevOps), .NET build and AKS deploy (GitHub Actions) |
| `tests/test_triage.py` | Offline tests; they never call the API |
| `.github/workflows/triage-failed-runs.yml` | GitHub Actions workflow that triages any failed run of a workflow you name |
| `.github/workflows/demo-ci.yml` | A tiny workflow that fails on purpose, to try it out |
| `azure-devops/azure-pipelines-triage.yml` | **Optional:** the same idea for Azure DevOps |

## 1. Get an API key

1. Sign in at [platform.claude.com](https://platform.claude.com) and create an API key.
2. API use is billed separately from a Claude subscription, so add a little credit and set a monthly spend limit in the Console.
3. One triage usually costs a few cents: a typical failed log is a few thousand tokens.

Never commit the key or paste it into a file. The script only reads it from the `ANTHROPIC_API_KEY` environment variable.

## 2. Try it on your machine

```bash
cd pipeline-failure-triager
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# See what would be sent, without calling the API (free)
python triage.py samples/aks-deploy-github-actions.log --dry-run

# Run the tests (free, no API calls)
python -m unittest discover tests

# Real triage
export ANTHROPIC_API_KEY="your-key-here"   # Windows PowerShell: $env:ANTHROPIC_API_KEY="your-key-here"
python triage.py samples/terraform-init-azure-devops.log
python triage.py samples/dotnet-build-github-actions.log
python triage.py samples/aks-deploy-github-actions.log
```

You can also pipe any log in: `cat some-failed.log | python triage.py`.

## 3. Run it automatically on GitHub

The workflows are already in `.github/workflows/`, so GitHub picks them up. The triage workflow only runs from the default branch (`main`).

1. Add your key as a secret: repo **Settings > Secrets and variables > Actions > New repository secret**, name `ANTHROPIC_API_KEY`, paste the key.
2. Go to the **Actions** tab, pick **Demo CI** and press **Run workflow**. It fails on purpose.
3. A moment later a **Triage failed runs** run starts. Open it, and the triage is on its **Summary** page.

If the triage doesn't start by itself, run it by hand: **Actions > Triage failed runs > Run workflow**, leave **run_id** empty and press **Run workflow**. It picks up the newest failed Demo CI run. To triage a different failed run, paste its ID (the number at the end of the run's URL).

To watch your real pipelines, add their names to the `workflows:` list in `.github/workflows/triage-failed-runs.yml`, for example `workflows: ["Demo CI", "Build and deploy"]`. The name is the `name:` line at the top of each workflow file.

### Why the workflow is safe

- It has read-only permissions (`actions: read`, `contents: read`).
- It checks out your default branch, never code from the failed run.
- Values from the failed run are passed through environment variables, not pasted into the script, which avoids script injection.
- Logs go to the Claude API. GitHub masks your secrets in logs, and the script masks other secret-looking values too, but don't use it on logs you aren't allowed to send to an outside service.

## 4. Optional: Azure DevOps

`azure-devops/azure-pipelines-triage.yml` adds a **Triage** job that runs only when the **Build** job fails. It downloads the failed tasks' logs with the pipeline's own token (read-only REST calls) and shows the triage on the run's **Extensions** tab.

1. Copy this repo's files into your Azure Repos repo.
2. Create a pipeline from `azure-devops/azure-pipelines-triage.yml`, or copy its Triage job into your own pipeline and point `dependsOn` at your build job.
3. Add a secret pipeline variable named `ANTHROPIC_API_KEY`.
4. New Azure DevOps organizations need Microsoft to grant free hosted build minutes, or a self-hosted agent.

This one hasn't been run yet, so treat it as a starting point.

## Ideas for next steps

- Post the triage as a comment on the pull request that failed.
- Add a "similar past failures" section by saving each triage to a file.
- Let it run read-only `kubectl describe` or `az` commands as tools, so it can check its own guess. That's where it becomes a real agent, so add the guardrails first.
