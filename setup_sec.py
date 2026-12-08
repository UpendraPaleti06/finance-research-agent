# setup_sec.py - saves your name and email into .env so SEC lets us download.
# Run:  .venv/bin/python setup_sec.py   then type your answers and press Enter.

name = input("Type your full name, then press Enter: ").strip()
email = input("Type your email, then press Enter: ").strip()

if not name or "@" not in email:
    print("That didn't look right. Please run it again.")
else:
    with open(".env", "w") as f:
        f.write("# Private settings. Git never uploads this file.\n")
        f.write(f"SEC_USER_AGENT={name} {email}\n")
    print("Saved. Now run:  .venv/bin/python download_filings.py")
