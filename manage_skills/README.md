# manage_skills

`sync_skills.py` installs a folder of Claude skills into `~/.claude/skills`, or packages the same folder as one plugin you can upload.

I wrote the longer story — skill versus plugin, where the Upload button actually lives, and the gotchas — in [Claude skills and plugins: where the Upload button actually lives](https://daehnhardt.com/blog/2026/12/03/claude-skills-vs-plugins-where-the-upload-button-lives/#sync-script). This folder is the script from that post, ready to run.

## What you need

Python 3.10 or newer. Nothing outside the standard library.

Your skills can sit in either shape:

```text
my-skills/
├── commit-message/
│   └── SKILL.md          # a folder, which is what Claude Code expects
└── release-notes.md      # a loose file at the top, with name and description
```

A loose `.md` is only picked up at the top of the source folder, and only when its front matter has a `name`. Everything is written out as `<name>/SKILL.md`. Keep `name` and `description` as plain text or a simple block. The front-matter reader is deliberately small.

`name` must be 1–64 characters of `a-z`, `0-9` or `-`, and it must start with a letter or a digit. `description` must be 1–1024 characters. Duplicate names are rejected. A home-directory path inside a skill (`/Users/…` or `/home/…`) prints a warning, because that path breaks once the skill is installed from a plugin.

## Install locally

Point it at the folder that holds your skills. Dry-run first. The second command writes to `~/.claude/skills` and is safe to re-run.

```bash
python3 sync_skills.py ~/my-skills --dry-run
python3 sync_skills.py ~/my-skills
```

It will not overwrite a skill folder it did not create. Those stay put, and the script prints `skip`. The names it did create are recorded in `~/.claude/skills/.sync_skills.json`.

Another destination is fine:

```bash
python3 sync_skills.py ~/my-skills --dest ~/claude-skills-preview
```

## Package one plugin

This rebuilds `build/plugin/skills` and, with `--zip`, overwrites the archive. Upload that zip at Customize → Plugins → Upload plugins. Raise `--version` when you publish a change.

```bash
python3 sync_skills.py ~/my-skills --plugin build/plugin --zip build/my-skills.zip --name my-skills --version 1.0.0
claude plugin validate build/plugin --strict
claude --plugin-dir build/plugin
```

`build/` is gitignored in this repo, so a trial plugin does not land in the history.

Once the plugin is the copy you want, remove the local installs so you do not have two of everything. This deletes only the folders the script itself created:

```bash
python3 sync_skills.py ~/my-skills --remove-local --dry-run
python3 sync_skills.py ~/my-skills --remove-local
```

## Two limits

Deleting a skill from your source folder does not delete its installed copy. Run `--remove-local`, then install again.

The source folder and the destination must not overlap, and a plugin directory must not sit inside the source.
