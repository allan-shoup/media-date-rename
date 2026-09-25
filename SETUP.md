I eventually want to execute this as a command in the path like "media-date-rename" or "media-date-reame.py". What is the best way to accomplish that?

Now you have two options in WSL depending on how global you want the command:

Option A — venv-local (activate required each session)


cd /mnt/c/Dev/media-date-rename
source .venv/bin/activate
pip install -e .

# Now works while venv is active:
media-date-rename /src /dest --dry-run
To make it permanent without activating each time, add to ~/.zshrc:


export PATH="/mnt/c/Dev/media-date-rename/.venv/bin:$PATH"
Option B — pipx (globally available, recommended)

pipx manages a dedicated venv automatically and puts the script in ~/.local/bin, which is already in your PATH:


sudo apt install pipx   # if not already installed
pipx install -e /mnt/c/Dev/media-date-rename

# Works from anywhere, no activation needed:
media-date-rename /src /dest --dry-run
After editing the code, run pipx install -e . once and changes are picked up live (editable install).

Either way, python main.py also continues to work unchanged during development. The [project.scripts] in pyproject.toml is what creates the media-date-rename command — it points directly to media_organizer.cli:main.