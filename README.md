# Job Search Pilot

Finds recent jobs that match your skills, ranks them, and shows them on a simple job board. It also finds people who can refer you at a company, and the recruiters there. It never applies, sends or posts anything for you.

## How it works

```mermaid
flowchart LR
    A[Your settings<br/>roles, places, skills] --> B[Find new jobs]
    B --> C[Rank by your skills]
    C --> D[Job board]
    D --> E[Pick a company]
    E --> F[Referrers from<br/>your school and past jobs]
    E --> G[Recruiters and<br/>hiring managers]
    F --> H[Referral note and email<br/>you review and send]
    G --> H
```

## Start in 5 steps (Windows)

1. **Download** this repo: click the green **Code** button, then **Download ZIP**. Unzip it.
2. **Set up:** double-click `setup.bat`.
3. **Add your key:** paste your Monid key when asked. It stays hidden on your computer.
4. **Add your details:** open `pilot-home\config.json` in Notepad. Add your roles, places, skills and past companies, then save.
5. **Run:** double-click `run.bat`. It searches for jobs and opens your job board.

Get a Monid key at [app.monid.ai/access/api-keys](https://app.monid.ai/access/api-keys). New accounts can sign up at [monid.ai](https://monid.ai).

## What you get

| Result | What it shows |
|---|---|
| Job board | New jobs that fit you, ranked by how many of your skills they mention |
| Referrers | People at a company who went to your school or worked at your past companies |
| Recruiters | Talent acquisition staff and hiring managers at a company |
| Messages | A short referral note and email built from your details, for you to review and send |

## Limits and privacy

- Each search stops at $0.50.
- Searches won't start when your Monid balance is under $0.05.
- Your settings, results and board stay on your computer. None of it is in this repo.

## License

MIT. See [LICENSE](LICENSE).
