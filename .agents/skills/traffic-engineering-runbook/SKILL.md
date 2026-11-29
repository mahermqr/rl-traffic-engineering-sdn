---
name: traffic-engineering-runbook
description: Automated runbook and CLI reference for running, testing, benchmarking, and packaging the EC499 SDN Traffic Engineering system.
---

# EC499 SDN Traffic Engineering Runbook

This skill provides step-by-step instructions for running and validating the EC499 D3QN adaptive traffic engineering SDN system.

## 1. Starting the Services
- **Web Dashboard & REST Controller**:
  ```bash
  .venv/bin/python controller/web_dashboard.py --port 8080
  ```
  Access via browser at `http://127.0.0.1:8080`.
- **Defense Slides Server**:
  ```bash
  python3 -m http.server 8099 --directory EC499slides
  ```
  Access via browser at `http://127.0.0.1:8099/index.html`.

## 2. Running Test Suites
- **Complete 42-Test Unit & Integration Suite**:
  ```bash
  ./run_tests.sh
  ```
- **3-Controller High-Availability Failover Validation**:
  ```bash
  ./run_ha_test.sh
  ```

## 3. Rebuilding Dissertation Report, Handout & Slides
- **Compile Master PDF Report**:
  ```bash
  python3 report_builder/build_report.py
  ```
- **Generate Committee Defense Handout (PDF, DOCX, MD)**:
  ```bash
  python3 EC499report/build_mahermqr_handout.py
  ```
- **Regenerate Defense Slides Deck**:
  ```bash
  python3 EC499report/generate_defense_deck.py
  ```

## 4. Packaging Final Submission & Delivery Bundles
- **Generate Official Graduation Submission ZIP**:
  ```bash
  python3 EC499report/package_submission.py
  ```
  Creates `Maher_Alqadhi_2210249576_EC499_Final_Graduation_Submission.zip`.
- **Generate Compact Delivery Archive**:
  ```bash
  python3 package_delivery.py
  ```
  Creates `delivery/Maher_Alqadhi_2210249576_EC499_Final_Delivery.zip`.
- **Generate OpenAI Prism Import Package**:
  ```bash
  python3 build_prism_package.py
  ```
  Creates `prism/EC499_Final_Report_Prism.zip`.
