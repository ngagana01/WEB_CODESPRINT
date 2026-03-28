# No-due Clearance System

## Run

```powershell
cd c:\Users\USER\no-due1
python app.py
```

Open: http://localhost:8000

## Modules Included

- Landing page with:
  - Login as Student
  - Login as Faculty
  - Department Incharge login
- Student login validation:
  - USN format + password rules
- Faculty login validation:
  - Teacher ID format + password rules
- Faculty setup:
  - Branch and subject selection limits
  - Assignment/IA sheet with automatic CIE calculations and eligibility
  - Attendance sheet with eligibility
- Student setup:
  - Branch + exactly 6 subjects
  - Subject status check with IA, assignment, CIE, attendance, final eligibility
  - Dummy QR payment flow for attendance between 75 and 85
  - No-due clearance request
  - Hall ticket download after incharge approval
- Department Incharge:
  - View and approve no-due requests

## Default Department Incharge

- ID: `DIC01`
- Password: `Dic@123`
