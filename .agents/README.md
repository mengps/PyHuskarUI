# Agent Skills

This directory contains four agent skills.

- `huskarui`: Query HuskarUI component documentation, properties, and examples from repository metadata via Python.
- `qmlpreviewer`: Preview QML with Qt 6's `qml` on Linux and Windows. Save a PNG and copy it to the clipboard when available.
- `huskarui-release` helps maintainers prepare and publish HuskarUI releases.
- `sync-huskarui` helps maintainers sync PyHuskarUI with the upstream HuskarUI project.

## Prerequisites

### huskarui

- `.agents/skills/huskarui/query_metainfo.py`
- `.agents/skills/huskarui/guide.metainfo.json`
- Python available on your system (`python`)

### qmlpreviewer

- Qt 6 kit with `qml` (`qml.exe` on Windows). PNG capture also uses Python 3 and the `QtTest` QML module.

## Installation

With Node.js and npm installed, run the following from your project's root directory to install both development skills.

```sh
npx skills add mengps/PyHuskarUI --skill huskarui --skill qmlpreviewer
```

Use `--skill <name>` to install a specific skill, or run `npx skills add mengps/PyHuskarUI --list` to list the available skills.

## Usage

Once installed, you can ask the AI questions. Beyond basic component lookups, you can ask the AI to help with more complex tasks.

### huskarui examples

Users only need to describe what they want to build or learn. They do not need to explicitly mention the `HuskarUI` skill.

* "How do I use the avatar component on a profile page?"
* "What properties does the HusButton support?"
* "Create a dashboard page with a sidebar and top header."
* "Build a user profile form with avatar, username input, and a save button."
* "Implement a delete action with a confirmation dialog and provide the full code."

When the request is about HuskarUI components, properties, examples, or page generation, the AI should proactively invoke the `HuskarUI` skill. It should use `.agents/skills/huskarui/query_metainfo.py` to retrieve accurate information from `.agents/skills/huskarui/guide.metainfo.json` and then generate code that follows the project's standards.

### qmlpreviewer examples

Users only need to ask for a preview or visual check. They do not need to explicitly mention the `QmlPreviewer` skill.

*   "Preview the current page."
*   "Check whether the current QML layout looks correct."
*   "Visually verify the QML changes I just made."

When the request involves previewing the current QML file, taking a screenshot, or visually checking a QML UI, the AI should proactively invoke the `QmlPreviewer` skill.
