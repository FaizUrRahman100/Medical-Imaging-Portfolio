# How to Publish This Portfolio — Step by Step

Follow these steps exactly. Estimated time: 15 minutes.

---

## Step 1 — Create Your GitHub Account (if not done yet)

1. Go to **github.com**
2. Click **Sign up**
3. Use a professional username — examples:
   - `FaizMayoImaging`
   - `FaizRadiologyResearch`
   - `FMedicalImaging`
4. Verify your email
5. Choose the **Free** plan

Your portfolio URL will be: `https://github.com/YOUR-USERNAME/medical-imaging-portfolio`

---

## Step 2 — Create the GitHub Repository

1. Once logged in, click the **+** icon (top right) → **New repository**
2. Repository name: `medical-imaging-portfolio`
3. Set to **Public** (required for free GitHub Pages)
4. Do NOT check "Add a README" (we already have one)
5. Click **Create repository**
6. Copy the URL shown — it looks like:
   `https://github.com/YOUR-USERNAME/medical-imaging-portfolio.git`

---

## Step 3 — Install Git (if not installed)

Open PowerShell and check:
```powershell
git --version
```

If not found, download from: **git-scm.com/download/win** → install with defaults.

---

## Step 4 — Push the Portfolio

Open PowerShell and run these commands one by one.
Replace `YOUR-USERNAME` with your actual GitHub username.

```powershell
cd C:\Users\sak25\medical-imaging-portfolio

git init
git add .
git commit -m "Initial portfolio commit — brain tumor, cardiac, multi-organ CT pipelines"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/medical-imaging-portfolio.git
git push -u origin main
```

When prompted, enter your GitHub username and password.
(If password fails, use a Personal Access Token — see Step 4b below.)

### Step 4b — If GitHub asks for a token instead of password

1. GitHub.com → click your profile picture → **Settings**
2. Left sidebar → **Developer settings** → **Personal access tokens** → **Tokens (classic)**
3. Click **Generate new token (classic)**
4. Check: `repo` scope → click **Generate token**
5. Copy the token — use it as your password in the git push step

---

## Step 5 — Enable GitHub Pages

1. Go to your repo: `github.com/YOUR-USERNAME/medical-imaging-portfolio`
2. Click **Settings** tab
3. Left sidebar → **Pages**
4. Under **Source** → select **Deploy from a branch**
5. Branch: **main** · Folder: **/docs**
6. Click **Save**

Wait 2–3 minutes. Your portfolio site will be live at:
`https://YOUR-USERNAME.github.io/medical-imaging-portfolio`

---

## Step 6 — Update the Links in Your HTML

Once you know your GitHub username, open the HTML file and update two lines:

File: `docs/index.html`
- Find: `href="https://github.com"` (appears 3 times)
- Replace with: `href="https://github.com/YOUR-USERNAME/medical-imaging-portfolio"`

Then push the update:
```powershell
git add docs/index.html
git commit -m "Update GitHub links in portfolio site"
git push
```

---

## Step 7 — What to Submit in the Form

In the **"portfolio link"** field, paste either:

**Option A (GitHub repo — preferred for technical screeners):**
```
https://github.com/YOUR-USERNAME/medical-imaging-portfolio
```

**Option B (Live website — preferred for general screeners):**
```
https://YOUR-USERNAME.github.io/medical-imaging-portfolio
```

Both work. The live site looks more polished; the GitHub repo shows the actual code.

---

## Optional — Create OSF Profile (adds credibility as a researcher)

1. Go to **osf.io** → Sign Up
2. Create a project: "Medical Imaging Research Portfolio"
3. Add description (copy from the main README.md)
4. Upload the three project READMEs as files
5. Your OSF URL: `https://osf.io/profile/USERNAME`

This takes 10 minutes and adds significant credibility for a Research Scientist profile.

---

## Need Help?

If any step fails, share the error message and I will fix it immediately.
