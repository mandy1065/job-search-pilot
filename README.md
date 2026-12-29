# Job Search Pilot

A small command-line tool that finds recent jobs matching your roles and skills, ranks them, and builds a board you can scan. It never applies, sends or posts anything for you.

It gets job and contact data through [Monid](https://monid.ai). You pay Monid per search with your own key.

## Easy start (Windows)

1. Download this repo: click the green **Code** button, then **Download ZIP**. Unzip it.
2. Double-click **setup.bat**.
3. Paste your Monid key when asked. It stays hidden and stays on your computer.
4. Open `pilot-home\config.json` in Notepad. Change your roles, places and skills, then save.
5. Open a terminal in the folder and run `python pilot.py search`, then `python pilot.py board`.

Get a Monid key at https://app.monid.ai/access/api-keys. New accounts can sign up at https://monid.ai.

## Commands

```powershell
python pilot.py init                          # create your settings file
python pilot.py search                        # find and rank new jobs
python pilot.py board                         # open the job board page
python pilot.py people "Company Name"         # find recruiters at a company
python pilot.py email example.com "Full Name" # look up a work email
```

## Setup

You need Python 3.9+, Node.js and a Monid account.

```powershell
npm install -g @monid-ai/cli@latest
monid keys add -k YOUR_KEY -l main
git clone https://github.com/mandy1065/job-search-pilot
cd job-search-pilot
python pilot.py init
```

`init` creates `~/pilot-home/config.json`. Edit it with your roles, places and skills before you search.

## Limits

- A search stops at $0.50 per run.
- It won't start when your Monid balance is under $0.05.

## Your data

Settings, seen jobs and the board live in `~/pilot-home/`. None of it goes in this repo.

## Tests

```powershell
python -m unittest discover -s tests -v
```

The tests run offline and spend nothing.

## License

MIT. See [LICENSE](LICENSE).
