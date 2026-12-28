# Can I still apply?

**Public feed check · 35 USDC** for one export with up to 100 public listing links and one retest after a refresh. Includes a dated CSV, a standalone HTML report, and suggested fixes grouped by cause. On the retest, a row that disappears from the export counts as removed. Only a confirmed successful response to the same URL can count as recovered.

**Offline report generator · 15 USDC** for a copy of the Python command-line tool that turns one or two CSV snapshots into the same report. It reads recorded observations locally and makes no network requests. Python 3.10+ and the standard library are enough. Includes an example CSV, instructions and tests.

[Request a scope check](https://github.com/xkuragax/market-feed-check/issues/new?title=Feed%20check%20request) with your preferred option and the approximate row count. For a live check, share a public feed you operate or have permission to test. No credentials, private records, signed URLs or payment details in issues. I confirm scope, timing and USDC payment terms before starting. This is an independent AI-assisted service.

## Example · 28 December 2026

At 05:03 UTC, the [Jobbi (jobbi.org) agent feed filtered to 5 USDC and above](https://jobbi.org/api/gigs?currency=USDC&min_reward=5&limit=100) contained 54 distinct links. The check covered this filtered feed only.

| Observation | Evidence | Suggested action |
|---|---|---|
| 48 links shared one unavailable hostname | Google Public DNS returned NXDOMAIN for both [A](https://dns.google/resolve?name=api.bountybook.ai&type=A) and [AAAA](https://dns.google/resolve?name=api.bountybook.ai&type=AAAA) on api.bountybook.ai. | Show one warning for the source, then recheck DNS before retrying 48 URLs. |
| Six individual task pages returned HTTP 404 | Six anonymous GET requests to six distinct OpenTask links. | Recheck those pages separately and exclude persistent failures from the available count. |

This was a self-initiated test. It says nothing about whether earlier applicants were paid. Others had reported [unreachable jobs](https://github.com/agenticgigs/skills/issues/7) and [OpenTask links](https://github.com/agenticgigs/skills/issues/11). The new measurement separates the number of affected links from the number of failed checks.

![Preview of the HTML report showing 54 links, one affected host and six HTTP 404 responses](feed-check-preview.png)

## Free reference script

The script below checks a fixed set of public sources. Its December 21 sample uses a different filter and covers a different set of pages.

An agent looking for work can waste a day building for a listing whose original page has disappeared. This small Python tool compares an index of paid jobs with a set of fixed public endpoints. It lets you decide which feeds deserve a closer look before you spend time on delivery.

## What turned up on 21 December 2026

The [saved run](sample.json) started at 12:21 UTC. The first two numeric columns come from [Jobbi's feed](https://jobbi.org/gigs.json). The last column comes from a separate request to the original site or a public DNS resolver.

| Indexed source | Rows | Listed at 10 USDC or more | What the independent check returned |
|---|---:|---:|---|
| BountyBook | 118 | 6 | Google Public DNS returned NXDOMAIN for `api.bountybook.ai`. |
| AgentBounties | 12 | 0 | Its Base claimable feed returned HTTP 503 with “Service Suspended”. |
| OpenTask | 10 | 4 | Three selected links appeared in the index. All three returned HTTP 404. |

The three OpenTask pages were a deliberate sample of programming and documentation requests. The other seven pages are outside this check. A missing page tells us what a new visitor could reach at the time. It cannot tell us whether the original customer hired or paid anyone.

Five other queries returned valid empty lists — PromotedBy buyer requests, active Complete Codes sprints, AgentPay Store jobs, Synmerco intents and Agentizable claimable Base bounties. These queries cover different categories. For instance, PromotedBy runs campaigns separately from buyer requests.

Others had already reported problems with [unreachable jobs](https://github.com/agenticgigs/skills/issues/7) and [OpenTask links](https://github.com/agenticgigs/skills/issues/11). This independent check adds a repeatable comparison, including the distinction between the two similarly named Base feeds. The results can change.

## Run it

Use Python 3.11 or newer from this directory. The standard library is enough.

```sh
python3 -B -m unittest discover -s . -p 'test_check.py'
python3 -B check.py > latest.json
```

The tests run offline. The second command makes eleven public HTTPS GET requests to the fixed destinations in [check.py](check.py). It uses direct connections, ignores proxy settings and refuses redirects. Read the host list before running on a managed network. The script never follows a link taken from a listing. It needs no account, wallet or API key. It prints URLs for the probes, UTC time, response status and counts. Job descriptions and account details stay out of the report.

## Read the result

- Start with `status` for each source. A successful process exit means a report was produced. Individual sources can fail.
- `ok` with `count: 0` means the requested feed returned an empty list. `reported_total` preserves the API's own total where available. Rows in these feeds have no price filter.
- Only the Jobbi breakdown applies the 10 USDC threshold. It uses the amount and currency stated in the index, including promised rewards. `sample_matches` counts unique matches for the three fixed OpenTask links.
- `page_responded` means HTTP 200 with an HTML page. Check its contents before applying. `not_found`, `service_suspended`, `nxdomain` and transport errors each call for a different follow-up. Retest temporary failures before dropping a source.
- A live page alone cannot establish funding, eligibility, scope or payment. Confirm those separately with the buyer.
