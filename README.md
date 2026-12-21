# Zippto Night Owl

Zippto runs night delivery (00:00 to 03:59 IST) from 16 night-enabled stores.
Are those late-night orders making money or losing it, once goods margin, rider, packaging and night store costs are counted?

## How to run

```
pip install -r requirements.txt
python -m pipeline.build
streamlit run app/streamlit_app.py
```

`python -m pipeline.build` runs the SQL files in `sql/` in order. It writes the cleaned data to `data/clean/` and the results to `outputs/`.

## Where each deliverable lives

| Deliverable | Location |
|---|---|
| Raw data | `data/raw/` |
| Cleaning steps (one SQL file each) | `sql/00_load.sql`, `sql/10_*.sql` to `sql/15_*.sql` |
| Cleaned data | `data/clean/` (parquet) |
| Data quality log (M1) | `outputs/dq_log.csv` |
| Margin per order (M2) | `sql/20_margin.sql` |
| Answers to the 12 questions (M3) | `sql/30_q01.sql` to `sql/30_q12.sql`, results in `outputs/answers.csv` |
| Experiment readout (M4) | `pipeline/stats.py` |
| CFO memo (M6) | `report/cfo_memo.md` |
| Full report (M1 to M7) | `report/report.pdf` |
| Live dashboard | `app/streamlit_app.py`, link: to be added |
| AI use log (M7) | `AI_LOG.md` |
| Judgment calls | `DECISIONS.md` |
| Tests | `tests/` (run `pytest`) |
