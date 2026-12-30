# arXiv Reading List

A personalised reading list for `math.NA`, `math.OC`, `stat.CO`, `stat.ME`
`stat.AP`, and `stat.ML`, inspired by
[Stat arXiv](https://github.com/emanuelealiverti/arxiv_rss).
The [GitHub Pages reading list](https://infamoussoap.github.io/arxiv_rss_feed/)
shows the last seven calendar days, grouped by announcement date, with a
longer archive, one-sentence paper summaries, and expandable original
abstracts. Subscribe by adding
[feed.xml](https://infamoussoap.github.io/arxiv_rss_feed/feed.xml) to your RSS
reader. The [All papers page](https://infamoussoap.github.io/arxiv_rss_feed/papers.html)
lists every unique eligible paper fetched over the last week. Filter by arXiv
category, search titles, authors, and summaries, and hide papers you've read.
Category selections, sort order, and read status are stored in your browser.
Papers saved for later stay there after they leave the weekly list. Open
browsing tabs share saved-paper updates. In browsers without Web Locks, avoid
simultaneous edits across tabs. Clearing this site's browser data also clears
your saved papers and preferences.

The [Applications page](https://infamoussoap.github.io/arxiv_rss_feed/applications.html)
collects the week's tagged papers. The **Applications** filter on both
browsing pages narrows the list to a domain such as weather, finance, or
imaging. Claude assigns these tags from each title and abstract in the same
request that generates the summary. Add or edit the labels and their
definitions under `applications` in `config/settings.json`.

## How it works

1. GitHub Actions retrieves official arXiv RSS on weekdays at 02:17
   US Eastern time, after the overnight feed refresh.
2. Claude Haiku 5.5 scores every distinct new paper and cross-list with its
   full title and abstract. One low-effort request scores a batch of up to 12
   papers. The pipeline validates the scores and requires exactly one score
   record for every paper in the batch.
3. All categories compete for up to 12 regular recommendations and four
   discovery picks per announcement day. Claude writes a one-sentence
   summary for each paper on the site. The pipeline caches those summaries
   and preserves the original metadata, abstract, and arXiv link.
4. A single job saves validated scores to `feed-state` after each request and
   deploys the reading list, archive, and RSS to GitHub Pages. A failed or
   interrupted evaluation leaves the last deployment serving. A rerun
   resumes from the most recent validated score checkpoint.

The website homepage keeps seven days. The RSS and public archive include
shortlisted papers and default to 45 days. The profile, checkpoint data,
archives and published feed are public.

## Connect Claude Pro

The workflow uses Claude Haiku 5.5 through Claude Code subscription OAuth.
Anthropic lists it as its lowest-cost Claude model. GitHub runs use your
Claude Code subscription allowance, so they share your plan limits. Keep
Claude usage credits disabled if you want the workflow to stay within your
subscription allowance. The workflow stops on a quota or authentication
error. GitHub's standard runners and Pages are free for this public repository.

1. Run `claude setup-token` in a terminal and authorize it using your Claude
   Pro account. Save the resulting token as
   [the repository's `CLAUDE_CODE_OAUTH_TOKEN` Actions secret](https://github.com/infamoussoap/arxiv_rss_feed/settings/secrets/actions).
2. In **Settings → Pages → Source**, select **GitHub Actions**. The pipeline
   calls Claude Code directly, so its worker needs only the subscription
   token. Anthropic's separate `/install-github-app` flow sets up the Claude
   GitHub App for workflows using `anthropics/claude-code-action`.
3. Enable **Update personalised arXiv feed** in the Actions tab and run it
   manually on the default branch to verify the first update. Successful
   runs publish the URL above. The enabled workflow then runs on schedule.

[Claude subscription authentication](https://code.claude.com/docs/en/authentication#generate-a-long-lived-token)
· [Claude Haiku 5.5](https://platform.claude.com/docs/en/models/haiku-5-5/overview)
· [Claude GitHub App setup](https://code.claude.com/docs/en/github-actions)

## Tune the shortlist

Edit [the research profile](config/research_profile.md) to describe your
interests and [settings.json](config/settings.json) to change category
coverage, ranking settings, model, batch size and retention.

Regular recommendations require a direct relevance score of at least 7.
The weights are 50% relevance, 15% novelty, 15% transferability, 10% depth
and 10% research potential. Discovery blends a separate weighted score
with the model's suitability for each slot. Mathematical insight weights
depth more heavily. The wildcard weights originality and intentionally
looks beyond highly relevant papers. The discovery assignment favours
distinct papers and topics, and leaves a slot empty if no paper qualifies.

## Local run and recovery

Use Python 3.11+ and Claude Code. The pipeline also works on a saved official
arXiv XML snapshot, which can be supplied as `capture --source path.xml`.

```sh
python3 -m unittest discover -s tests -v
node --test tests/test_reading.cjs  # Optional browser-state regression tests (Node 18+)
python3 -m src.main capture
python3 -m src.main publish
```

For the publish command, inject `CLAUDE_CODE_OAUTH_TOKEN` into the environment
through your secret manager. The output is in `site/`.

To deploy a layout change from completed batches, run **Rebuild arXiv
website from saved results** from the Actions tab. Locally, run
`python3 -m src.main render --state path/to/state.db` against an existing
checkpoint. This mode uses saved scores and summaries and skips arXiv
retrieval and Claude inference.
Select `tag_applications` on that manual workflow to fill missing tags for
the current week using Claude. It reuses existing summaries and rankings.

arXiv's RSS endpoint serves the current snapshot. If a run misses a date,
check the official announcement schedule and replay a saved XML snapshot
from `recovery/` if available. The next successful run will resume incomplete
batches from the public state branch. A manually disabled workflow can be
re-enabled in the Actions tab. [arXiv RSS behaviour](https://info.arxiv.org/help/rss.html)

[Historical local Qwen benchmark](BENCHMARK.md)
