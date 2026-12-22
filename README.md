# Zippto Night Owl

Zippto runs night delivery (00:00 to 03:59 IST) from 16 night-enabled stores.
Are those late-night orders making money or losing it, once goods margin, rider, packaging and night store costs are counted?

Live dashboard: https://zippto-night-owl-ifwktrnom4tlhgswjddbso.streamlit.app/

## How to run

Use Python 3.12. The pinned packages do not install on 3.11.

```
pip install -r requirements.txt
python -m pipeline.build
python -m pytest
```

To open the dashboard on your computer, run `streamlit run app/streamlit_app.py`. It reads the saved files in `data/clean/` and `outputs/`, so it also works without running the build first.

`python -m pipeline.build` runs the SQL files in `sql/` in order. It writes the cleaned data to `data/clean/`, the results to `outputs/`, and the answer table and experiment readout to `report/`.

## Where each deliverable lives

| Deliverable | Location |
|---|---|
| Raw data | `data/raw/` |
| Cleaning steps (one SQL file each) | `sql/00_load.sql`, `sql/10_*.sql` to `sql/15_*.sql` |
| Cleaned data | `data/clean/` (parquet) |
| Data quality log (M1) | `outputs/dq_log.csv` |
| Margin per order, store cost and break-even (M2) | `sql/20_*.sql` to `sql/25_*.sql`, results in `outputs/` |
| Answers to the 12 questions (M3) | `sql/30_q01.sql` to `sql/30_q12.sql`, results in `outputs/answers.csv` and `report/answer_table.md` |
| Experiment readout (M4) | `sql/40_experiment_users.sql`, `pipeline/stats.py`, results in `report/experiment_readout.md` |
| CFO memo (M6) | `report/cfo_memo.md` (in progress) |
| Full report (M1 to M7) | `report/report.pdf` (in progress) |
| Live dashboard (M5) | `app/streamlit_app.py` (the page), `app/queries.py` (its SQL), `.streamlit/config.toml` (its theme), link: https://zippto-night-owl-ifwktrnom4tlhgswjddbso.streamlit.app/ |
| AI use log (M7) | `AI_LOG.md` |
| Judgment calls | `DECISIONS.md` |
| Tests | `tests/` (run `pytest`) |
