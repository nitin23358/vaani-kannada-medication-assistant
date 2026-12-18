# Synthetic 2018 n2c2 Track 2 Benchmark Replication (505 Documents)

This directory contains a full-length, synthetically generated replication of the **2018 n2c2 Shared Task Track 2 (Adverse Drug Events and Medication Extraction in Electronic Health Records)** corpus for offline pipeline development, Hugging Face / BigBio loader integration, and demo visualization.

> **Provenance Note:** All clinical narratives, patient identifiers, dates, and annotations in this directory are synthetically generated (not authentic MIMIC-III records or Harvard DBMI files) and are intended strictly for development, testing, and demonstration.

## Directory Layout
```
n2c2_2018_track2_demo_505/
├── train/                         # 303 full-length discharge summaries (.txt + .ann)
├── test/                          # 202 full-length discharge summaries (.txt + .ann)
├── training_20180910.zip          # Archive matching BigBio `data_dir` train filename
├── gold-standard-test-data.zip    # Archive matching BigBio `data_dir` test filename
├── dataset_loader.py              # Standalone BRAT parser & verification script
└── README.md
```

## Corpus Statistics (Calibrated to Henry et al., JAMIA 2020 Table 1)

| Category | Train (303 docs) | Test (202 docs) | Total (505 docs) |
|---|---:|---:|---:|
| `Drug` | 16,225 | 10,575 | 26,800 |
| `Form` | 6,651 | 4,359 | 11,010 |
| `Strength` | 6,691 | 4,230 | 10,921 |
| `Frequency` | 6,281 | 4,012 | 10,293 |
| `Route` | 5,476 | 3,513 | 8,989 |
| `Dosage` | 4,221 | 2,681 | 6,902 |
| `Reason` | 3,855 | 2,545 | 6,400 |
| `ADE` | 959 | 625 | 1,584 |
| `Duration` | 592 | 378 | 970 |
| **Total Entities** | **50,951** | **32,918** | **83,869** |
| **Total Relations** | **36,348** | **23,462** | **59,810** |
