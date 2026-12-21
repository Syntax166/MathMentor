# MathMentor: Primary School Math Tutoring Expert System (ISP543)

**Live App:** https://syntax166.pythonanywhere.com/

Group: KCS2594B (UiTM Kedah Branch)  
Lecturer: Shaifizat binti Murad @ Mansor

MathMentor is a rule-based arithmetic tutoring web app for primary school students. Students work out addition, subtraction, multiplication, and division column by column with manual carry/borrow boxes, step-by-step worked solutions, and Base-10 blocks, while teachers monitor class accuracy, misconception charts, inference traces, and unknown error logs.

## Architecture

| File | KBS Role | Description |
| :--- | :--- | :--- |
| `knowledge_base.py` | Knowledge Base | 14 IF-THEN diagnostic rules (`Z1-Z3`, `C1`, `A1-A3`, `S1-S3`, `M1`, `D1`, `P1`, `G1`) with carry, borrow, and column-alignment checks. |
| `inference_engine.py` | Inference Engine & Explanation Facility | Forward-chaining evaluator that tests rules in order, builds the Inference Trace, generates step-by-step worked solutions, and computes Base-10 blocks. |
| `database.py` + `mathmentor.db` | Database (SQLite) | Stores student and teacher accounts (hashed passwords), attempt history, recent attempts, stars/streaks, CSV exports, and unknown mistakes for teacher review. |
| `app.py` | Web Server (Flask) | Connects the HTML frontend to Python via REST endpoints (`/api/login`, `/api/register`, `/api/check`, `/api/teacher/dashboard`, `/api/teacher/database`, `/api/teacher/export.csv`). |
| `templates/index.html` | User Interface | Light/dark theme toggle, interactive column board with demo presets, step-by-step & rule-trace drawers, Base-10 regrouping mat, recent attempts strip, and Teacher Dashboard with Chart.js charts & Database Viewer. |
| `test_rules.py` | Automated Tests | Verifies all 14 rules, step-by-step solver, login/register, SQLite persistence, teacher review, Database Viewer access control, and CSV export. |

## How to Run in VS Code

1. Open `c:\Users\irfan\Desktop\Projects\MathMentor` in VS Code.
2. Open the integrated terminal (`Ctrl + ~`).
3. Start the server using the project virtual environment:
   ```powershell
   .\.venv\Scripts\python.exe app.py
   ```
   You can also double-click `run.bat` on Windows.
4. Open `http://localhost:5000` in Chrome.

## Demo Login Accounts

- Demo Student (0 stars): `demo` / `student123`
- Sample Students: `aisyah`, `daniel`, `hakim`, `meiling`, `siti` (password: `student123`)
- Teacher Dashboard: `cikgu` / `teacher123`

To reset `mathmentor.db` back to clean demo data before presenting, stop `app.py` and double-click `reset_demo.bat`.

## Run Automated Tests

```powershell
.\.venv\Scripts\python.exe test_rules.py
```
