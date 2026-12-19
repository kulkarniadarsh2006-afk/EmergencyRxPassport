# Trained ML Models & Datasets Folder

Place your trained ML model artifacts (e.g., `.pkl`, `.joblib`, `.onnx`, `.json`) and evaluation datasets in this directory (`ml_engine/models/`).

`ClinicalCrossCheckEngine` in `ml_engine/crosscheck_engine.py` automatically detects artifacts placed here and exposes their status via `GET /api/emergency/ml-status`.

> Remember: Per EmergencyRx Passport clinical safety rules, ML outputs must strictly surface informational risk/allergy cross-check alerts with source metadata — never autonomous diagnoses or prescriptions.
