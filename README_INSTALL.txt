============================================================
  MediReserve Pro — Windows Installation Guide
  Version 2.0  |  support@medireserve.pk
============================================================

CONTENTS
--------
  A. System Requirements
  B. Installing from the Setup.exe (Recommended)
  C. First Launch & API Key Setup
  D. Logging In — Default Accounts
  E. Building the Installer Yourself (IT Staff)
  F. Troubleshooting
  G. Uninstalling


------------------------------------------------------------
A. SYSTEM REQUIREMENTS
------------------------------------------------------------

  Operating System : Windows 10 or Windows 11 (64-bit)
  RAM              : 4 GB minimum, 8 GB recommended
  Disk Space       : 500 MB for installation
  Internet         : Required for AI features (Anthropic API)
                     Optional for local-only booking mode
  Browser          : Any modern browser (Chrome, Edge, Firefox)
                     The app opens automatically in your browser.


------------------------------------------------------------
B. INSTALLING FROM THE SETUP.EXE (RECOMMENDED)
------------------------------------------------------------

  1. Double-click "MediReserve Pro Setup.exe"

  2. If Windows shows a SmartScreen warning:
       Click "More info" → "Run anyway"
       (This appears because the .exe is not yet code-signed.
        A code-signing certificate can be purchased for
        production deployment.)

  3. Click "Next" through the installer wizard.
     - Accept the license agreement
     - Choose installation folder (default is fine)
     - Tick "Desktop Shortcut" if you want one

  4. Click "Install" — takes about 30 seconds.

  5. On the final screen, tick "Launch MediReserve Pro"
     and click "Finish".

  The application will open in your default browser at:
  http://127.0.0.1:8501  (or the next free port)


------------------------------------------------------------
C. FIRST LAUNCH & API KEY SETUP
------------------------------------------------------------

  On first launch you will see a setup screen asking for
  your Anthropic API key. This key powers the AI booking
  assistant and prescription scanner.

  HOW TO GET YOUR API KEY:
  1. Go to https://console.anthropic.com
  2. Sign up or log in
  3. Click "API Keys" → "Create Key"
  4. Copy the key (starts with "sk-ant-...")
  5. Paste it into the setup screen and click "Save & Launch"

  Your API key is stored encrypted on this machine only.
  It is never sent to MediReserve servers.

  COST: The Anthropic API charges per use. A typical clinic
  booking session costs approximately $0.001–$0.003 USD.
  New accounts receive free credits to get started.

  WORKING WITHOUT AN API KEY:
  The app will still function for manual form entry and
  records management. Only the AI chat, prescription
  scanner, and AI briefings require the API key.


------------------------------------------------------------
D. LOGGING IN — DEFAULT ACCOUNTS
------------------------------------------------------------

  The following accounts are pre-loaded. Change passwords
  immediately in the Admin Panel before going live.

  ADMINISTRATOR
    Email:    admin@medireserve.pk
    Password: Admin1234
    Access:   Full access including user management

  RECEPTIONIST (Account 1)
    Email:    zara@medireserve.pk
    Password: Recept1234
    Access:   Chat, Scanner, Timeline, Records

  RECEPTIONIST (Account 2)
    Email:    kamran@medireserve.pk
    Password: Recept5678
    Access:   Chat, Scanner, Timeline, Records

  DOCTOR (Cardiology)
    Email:    farhan@medireserve.pk
    Password: Doctor1234
    Access:   Timeline and Records (read-only)

  VIEWER (Management)
    Email:    mgmt@medireserve.pk
    Password: Viewer1234
    Access:   Records only (read-only)

  TO ADD NEW STAFF ACCOUNTS:
  Log in as admin → click Admin Panel in the sidebar →
  click the "Create Account" tab.

  TO CHANGE A PASSWORD:
  Log in → Admin Panel → Staff Accounts → Edit →
  enter new password → "Set password"


------------------------------------------------------------
E. BUILDING THE INSTALLER YOURSELF (IT STAFF)
------------------------------------------------------------

  If you received the source package (medireserve_installer/)
  instead of the pre-built Setup.exe, follow these steps:

  PREREQUISITES:
  1. Install Python 3.10 or newer:
       https://www.python.org/downloads/
       Tick "Add Python to PATH" during install.

  2. Install NSIS (for creating the Setup.exe):
       https://nsis.sourceforge.io/Download
       (Optional — skip if you only need the portable .exe)

  BUILD STEPS:
  1. Open Command Prompt as Administrator
  2. Navigate to the medireserve_installer folder:
       cd C:\path\to\medireserve_installer
  3. Run the build script:
       BUILD.bat
  4. Wait 3–5 minutes for the build to complete.
  5. Find the output at:
       dist\MediReserve Pro Setup.exe

  The build script will:
  - Install all Python dependencies automatically
  - Run PyInstaller to create the .exe bundle
  - Run NSIS to wrap it in a proper installer

  COMMON BUILD ERRORS:
  - "Python not found"        → Reinstall Python, tick "Add to PATH"
  - "pip install failed"      → Check internet connection
  - "PyInstaller failed"      → Run "pip install pyinstaller" manually
  - "makensis not found"      → Install NSIS or skip (portable .exe still works)


------------------------------------------------------------
F. TROUBLESHOOTING
------------------------------------------------------------

  APP WON'T START
  - Check that port 8501 is not blocked by your firewall.
    Windows Firewall may ask for permission on first launch
    — click "Allow".
  - Try right-clicking the shortcut → "Run as administrator"
  - Reinstall the application.

  BLANK BROWSER PAGE
  - Wait 10-15 seconds after launching — startup takes time.
  - Try pressing F5 to refresh the browser.
  - Check the URL is: http://127.0.0.1:8501

  AI FEATURES NOT WORKING
  - Verify your API key is correct in the setup screen.
  - Check your internet connection.
  - Your Anthropic account may have run out of credits.
    Top up at https://console.anthropic.com

  LOGIN NOT WORKING
  - Use the exact email and password from Section D above.
  - Passwords are case-sensitive.
  - Contact your administrator to reset your password.

  LOST ALL DATA AFTER REINSTALL
  - Data from the current session is stored in memory only
    unless you have configured Supabase (cloud database).
  - To persist data across sessions, configure Supabase:
    Admin Panel → (contact IT for Supabase setup).

  APP RUNS SLOW
  - Close other browser tabs.
  - Restart the application from the Start Menu.
  - Ensure your machine has at least 4 GB RAM available.

  MULTIPLE INSTANCES
  - Only one instance should run at a time.
  - If the tray icon shows the app is running but the
    browser won't open, click the tray icon → Open.


------------------------------------------------------------
G. UNINSTALLING
------------------------------------------------------------

  1. Open Windows Settings → Apps → Installed Apps
  2. Search for "MediReserve Pro"
  3. Click the three dots → Uninstall
  4. Follow the uninstall wizard.

  NOTE: Uninstalling removes the application files but
  preserves your encrypted configuration at:
    %APPDATA%\MediReserve Pro\
  Delete this folder manually if you want a clean removal.

  Your booking data (if using Supabase) remains in your
  database and is not affected by uninstalling.


------------------------------------------------------------
  MediReserve Pro v2.0
  support@medireserve.pk  |  https://medireserve.pk
------------------------------------------------------------
