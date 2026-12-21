# AI log

| Date | Task | AI tool | What AI did | How I checked | What broke | How I fixed it (commit) | Where I chose not to use AI and why |
|---|---|---|---|---|---|---|---|
P0 setup: 21 Dec | project setup | Claude Code | made the folders, README, requirements.txt, .gitignore | checked the file list against CLAUDE.md, ran pip install, ran git status to confirm no .venv or .zip | clone failed because the folder already existed, so I ran git init and added the remote by hand | made the repo and wrote the first commit message myself
P1 profile: | 21 Dec | P1 profile | Claude Code | Wrote sql/00_load.sql, pipeline/profile.py, suspects.md | Compared profile.txt with expected counts: 340,249 rows, 102,224 UTC, 3,702 dupes, 917 test, all matched | profile.py has the same name as a Python standard module, so python pipeline/profile.py would break | Always run it with python -m pipeline.profile ("raw profile and suspects list") | Made the 3 DECISIONS.md calls myself |
