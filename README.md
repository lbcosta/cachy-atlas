# Cachy Atlas

Shows everything installed on CachyOS: what each program is, whether you installed it or it came with the system, which installer it came from and how much space it takes.

It only reads your system. It never changes anything and never sends anything over the network.

## Usage

| Command | What it does |
|---|---|
| `atlas` | Lists what you installed, newest first |
| `atlas firefox` | Explains a package or command: who installed it, when, from where and with which command |
| `atlas --map` | Builds the map and opens it in your browser. The "Cachy Atlas" menu entry does the same |

On the map, the size of each block is the space the program takes, its position shows who installed it, and its color shows which repository it came from. You can also group the blocks by repository. Dependencies start hidden: check the box to include them. The map is rebuilt every time you open it, so it is always up to date.

## Installation

```sh
./install.sh
```

This creates a link at `~/.local/bin/atlas`, a menu entry and an icon. The command runs straight from this folder: if you move it, delete the old link and run the installer again.

To undo it: `./install.sh --remove`

Requires Python 3.11 or newer, pacman and a browser. No other libraries.

## How it knows who installed what

- **You or the system:** the pacman log (`/var/log/pacman.log`) has the date and command of every installation. Whatever was installed before the first pause after your home folder was created counts as coming from the CachyOS installer.
- **Dependencies:** packages that pacman itself marks as installed for another package.
- **Replacements during updates:** a package that replaced another one during `pacman -Syu` counts as coming from the system.
- **Repository:** pacman records it for most packages. When it is missing, the packager tells whether the package came from CachyOS or Arch.
- **Location:** pacman spreads the files of a package over the system, so the map shows its command and the folder with the rest of the program. Libraries, fonts and the like show the folder with most of their files.
- **Outside pacman:** npm (in `~/.local`), Go, Cargo, uv, Flatpak and loose files in `~/.local/bin` and `/usr/local/bin`.

## Development

`atlas` is the whole command and `map.html` is the page it fills in to build the map. Both have to stay in the same folder. To run the tests: `python3 -m unittest`

## Limitations

- Dates refer to the last installation. If you remove a package that came with the system and install it again, it counts as yours.
- Packages brought in by a metapackage may show up as yours. The command line tells you where they came from.
- Browser and editor extensions are not listed.

## License

[MIT](LICENSE)
