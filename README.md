# Can I still apply?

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

## Have a feed that needs checking?

For a custom data-quality check, open an issue with the public feed URL, one example of a stale or misclassified row, and the decision your team needs to make. Keep credentials, private records and customer data out of issues. Scope and delivery terms can be agreed separately.

Built with AI assistance. This project is independent of the services it checks.
