# Scope: Job Search Pilot

## Who it is for
A job seeker who wants a short, ranked list of relevant jobs, and for each job a
few real people to reach out to, with a draft message they review and send themselves.

## The job to be done
1. See jobs that fit my resume, best match first.
2. For a job I pick, see who I can reach: people from my school or past companies,
   and the recruiter or hiring manager, with an email when one is verified.
3. Get a draft note and a tailored resume summary I can copy.

## In scope
- Job search: LinkedIn (via Monid `crawl4ai`), company Greenhouse boards (via `litescrape`).
- Ranking by skill keywords from the resume (transparent: shows matched and missing skills).
- Contacts per company: recruiters and hiring managers with email (`jobspipe`).
- Referrer search by school and past companies (`jobspipe /enrich/people`), labelled unverified.
- Draft messages from settings only. The tool never sends anything.
- One local HTML dashboard: flow bar, job cards, contacts, copy buttons.

## Out of scope (for now)
- Sending messages, submitting applications, logging into any site.
- Verifying a school or past-company link. The search cannot confirm it.
- Lever, Ashby, Hacker News (not built; see roadmap).
- Scoring based on meaning. Ranking counts skill keywords only.
- Multi-user accounts, hosting, or any service for other people's data.

## How Monid is used (cost per call, checked in code)
| Purpose | Provider / endpoint | Cost | Notes |
|---|---|---|---|
| LinkedIn jobs | crawl4ai /linkedin/jobs | ~$0.0001 | Per role x location. Results capped by `per_search_limit`. |
| Greenhouse boards | litescrape /greenhouse/jobs | ~$0.00015 | Per board x keyword. `include_content` gives the job text. |
| People at a company | jobspipe /enrich/people | ~$0.09 per person | Used for referrers and recruiters. |
| Work email | jobspipe /enrich/email | ~$0.05 per found email | Needs the company domain. |

Spending guards in code: a per-run cap of $0.50, a worst-case check before each paid call,
and a refusal to start below $0.05 balance.

## Quality gates (what "solid" means)
A result is shown only if it passes its gate.
- **Job**: has a title, company, location in Canada, a URL, and not seen before.
  Score is shown only if the job text was fetched; otherwise it reads "text not fetched".
- **Referrer**: name or title mentions a past company or the school. Otherwise hidden.
- **Hiring contact**: title is a recruiting or talent role.
- **Email**: shown only when the lookup returns a value. Marked verified only if the lookup says so.
- **Message**: built from settings only; no shared-school claim unless a school is set.

## Known gaps (honest status)
1. Range job still scores 0 with no description in the saved list. The fix is in code; the
   saved list has not been rebuilt by a finished search yet.
2. Referrers for Range: none pass the gate today. Earlier runs produced people with no
   visible link to past companies.
3. Recruiter email: Maya Ferede and Nadia F. have no email found.
4. Only Greenhouse is searched on company boards. Lever and Ashby are not built.
5. Hacker News is not built.
6. Search runs are slow: each Monid call takes about 10-25 seconds, calls run one by one
   for LinkedIn, and company boards run in parallel.
7. Keyword scoring misses meaning; a job that says "quality engineer" may not match "QA Lead".

## Acceptance test (run before calling a result solid)
1. `python pilot.py search --max 1` finishes and the saved job has a description and a score above 0.
2. The dashboard shows that job with its matched skills, and no unverified referrers.
3. A referrer shows only if the gate passes; otherwise the card says none found.
4. A hiring contact shows only with a recruiting title; an email appears only if found.
5. Spend for the run is printed and is under $0.50.

## Roadmap, in order
1. Finish the 1-job test and fix any failure found by the acceptance test.
2. Add Lever and Ashby board lists the same way as Greenhouse.
3. Add a referrer check that reads the person's school or employer history when Monid offers it.
4. Turn the job board into a single clickable page with a Run button.
