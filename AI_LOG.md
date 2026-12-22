# AI log

| Date | Task | AI tool | What AI did | How I checked | What broke | How I fixed it (commit) | Where I chose not to use AI and why |
|---|---|---|---|---|---|---|---|
| 21 Dec | P0 project setup | Claude Code | Made the folders, README, requirements.txt, .gitignore | Checked the file list against CLAUDE.md, ran pip install, ran git status to confirm no .venv or .zip | Clone failed because the folder already existed | Ran git init and added the remote by hand (0df25d8) | Made the repo and wrote the first commit message myself |
| 21 Dec | P1 raw profile and suspects list | Claude Code | Wrote sql/00_load.sql, pipeline/profile.py, suspects.md | Compared profile.txt with expected counts: 340,249 rows, 102,224 UTC, 3,702 dupes, 917 test, all matched | Nothing failed, but profile.py has the same name as a Python standard module, which risks a name clash | Always run it with python -m pipeline.profile (171f173) | Made the 3 data cleaning calls in DECISIONS.md (1 to 3) myself |
