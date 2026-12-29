# Job Search Pilot

Finds recent jobs that match your skills, ranks them on a job board, and finds people who can refer you at a company, plus the recruiters there. It never applies, sends or posts anything for you.

![Flow from setup to your next step](docs/flow.svg)

## Start to finish (Windows)

Do these in order. Each step says who does it.

| # | Who | What to do | Done when |
|---|---|---|---|
| 1 | You | Click the green **Code** button, then **Download ZIP**, and unzip it | You see the folder with `setup.bat` |
| 2 | You | Double-click **setup.bat** | It says "Done" |
| 3 | You | Paste your Monid key when asked (get one at [app.monid.ai/access/api-keys](https://app.monid.ai/access/api-keys)) | It says "Monid key saved" |
| 4 | You | Open `pilot-home\config.json` in Notepad. Set your roles, places, skills and past companies, then save | The file is saved |
| 5 | Tool | Double-click **run.bat** | It searches and opens the job board |
| 6 | You | Read the job board, then pick a company | You have a company name |
| 7 | Tool | Find referrers and recruiters for that company | Results saved in `pilot-home` |
| 8 | You | Review the drafted referral note and email, edit if needed, and send them yourself | Message sent by you |

Need a Monid account first? Sign up at [monid.ai](https://monid.ai). New accounts get $1 of free credit.

## What you get

| Result | What it shows |
|---|---|
| Dashboard | Each job scored against your resume, with its referrals, messages, LinkedIn links and a resume to copy |
| Referrers | People at a company who went to your school or worked at your past companies |
| Recruiters | Talent acquisition staff and hiring managers at a company |
| Messages | A short referral note and email built from your details, for you to review |
| Job packet | One HTML page per job: your resume summary for that job, a message for each contact, and a LinkedIn search link for each person |

## Limits and privacy

- Each search stops at $0.50.
- Searches won't start when your Monid balance is under $0.05.
- Your settings, results and board stay on your computer. None of it is in this repo.

## License

MIT. See [LICENSE](LICENSE).
