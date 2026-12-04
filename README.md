# mn-view

Open structures and MD trajectories in [Blender](https://www.blender.org) with
[Molecular Nodes](https://github.com/BradyAJohnston/MolecularNodes) from the
shell.

```bash
mn-view topol.gro traj.xtc
mn-view system.psf run1.dcd run2.dcd --style cartoon --select protein
mn-view system.gro traj.xtc --hide "resname SOL"
mn-view 4ozs.cif
```


## Install

```bash
uv tool install git+https://github.com/jpkrowe/mn-view   # or a local path
```

`mn-view` has no dependencies: it needs Blender 5.2+ with the Molecular Nodes
extension installed and enabled.

## Options

| Option | |
| --- | --- |
| `-s/--style` | `spheres` (default), `cartoon`, `ribbon`, `surface`, `sticks`, `ball_and_stick` |
| `--select` | MDAnalysis selection the style is applied to |
| `--hide` | MDAnalysis selection hidden from every style |
| `--blender` | Blender executable; otherwise `$MN_BLENDER`, `blender` on `PATH`, then the usual install locations |
| `--source` | load Molecular Nodes from a repo checkout (with a `uv sync` venv) instead of the extension |
| `-w/--wait` | stay attached to the terminal and show Blender's output |

Without `--wait`, Blender's output goes to `mn-view.log` in the temp directory.
If loading fails, the error is also shown in Blender.

## How it works

The `mn-view` command finds Blender and starts it with this same module as a
`--python` startup script, passing the absolute file paths. Inside Blender the
module calls `Molecule.load` from the installed extension, sets the timeline to
the trajectory's frames and frames the view.
