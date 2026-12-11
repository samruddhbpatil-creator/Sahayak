# Upload the complete project to GitHub (Windows PowerShell)

Keep the repository **private** unless every team member has agreed to public release of the source and trained model. Do not upload private recordings, health logs, API keys, Wi-Fi credentials, or MQTT/MongoDB passwords. No license for third-party/source assets has been assumed.

1. Install Git for Windows, restart VS Code, and open a terminal inside the extracted `SahAyak` folder (the folder containing `main.py`).
2. Verify Git with `git --version`.
3. Set your own Git identity. If you want to keep your personal email private, use the no-reply address shown in your GitHub email settings.

```powershell
git config --global user.name "Your Name"
git config --global user.email "YOUR_GITHUB_NOREPLY_EMAIL"
```

4. Open https://github.com/new. Create a **private** repository named `SahAyak`. Do not initialize it with a README, .gitignore, or license, because this project already contains files.
5. Initialize and stage locally:

```powershell
git init
git branch -M main
git add .
git status --short
git diff --cached --name-only
```

**Stop and check the staged list before committing.** `.env`, real `firmware/*/secrets.h`, `.venv`, and private recordings must not appear. `.env.example` and `secrets.example.h` are safe templates. If you copied sensitive files into a different name, remove them from staging and add their path to `.gitignore`. If secrets were ever committed or shared, rotate them; removing a later commit does not remove them from history.

6. Commit and push. Replace `YOUR_GITHUB_USERNAME` with your account or team organization name. Use the actual repository HTTPS URL shown on GitHub.

```powershell
git commit -m "Initial integrated SahAyak project"
git remote add origin https://github.com/YOUR_GITHUB_USERNAME/SahAyak.git
git push -u origin main
```

Follow Git Credential Manager's browser sign-in prompt. Do not paste tokens or passwords into the command line. If `origin` already exists, use `git remote -v` to inspect it and `git remote set-url origin <actual-repository-url>` only if needed. If a non-empty remote rejects the push, do not force-push; inspect the remote history first.

7. For subsequent changes:

```powershell
git add .
git status --short
git commit -m "Describe the change"
git push
```

8. On a teammate's computer, clone the private repository after granting them access. Run `setup.ps1` on that computer. Each computer needs its own `.venv`, `.env`, and firmware `secrets.h` files. Never copy virtual environments between computers.

Reference: https://docs.github.com/en/migrations/importing-source-code/using-the-command-line-to-import-source-code/adding-locally-hosted-code-to-github
