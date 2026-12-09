# Search component

Eligibility search lives in eligibility.py.

It limits sections to the requested term, excludes courses the student has passed, and requires every listed prerequisite to be passed. It returns eligible course IDs or eligible sections. Timetable conflicts are handled by optimization.
