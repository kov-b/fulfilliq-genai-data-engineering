# Publishing this repository to GitHub

This local baseline was built with project-branded commit identity:

- `user.name=fulfilliq`
- `user.email=fulfilliq@users.noreply.github.com`

Intended remote: `kov-b/fulfilliq-genai-data-engineering` (new repo only; do not overwrite another repository).

```bash
gh auth login   # or export GH_TOKEN with repo scope
gh repo create kov-b/fulfilliq-genai-data-engineering --public --source=. --remote=origin --push
```

If the empty repository already exists:

```bash
git remote add origin https://github.com/kov-b/fulfilliq-genai-data-engineering.git
git push -u origin main
```
