"""Open a structure or MD trajectory in Blender with Molecular Nodes, from the shell.

    mn-view topol.tpr traj.xtc
    mn-view system.gro run1.xtc run2.xtc --style cartoon --select protein
    mn-view system.psf traj.dcd --hide "resname TIP3 or resname SOL"
    mn-view 4ozs.cif

Blender is found from --blender, then $MN_BLENDER, then `blender` on PATH, then
the usual install locations. By default it uses the Molecular Nodes extension
installed in that Blender; --source /path/to/MolecularNodes instead loads MN from
a checkout whose `uv sync` venv provides the dependencies.

This one module is both the launcher (the `mn-view` command, stdlib only) and
the script Blender runs on startup: the launcher passes itself to
`blender --python` with a marker argument after `--`.
"""

import argparse
import glob
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BOOT_MARKER = "--mn-view-boot"
STYLES = ["spheres", "cartoon", "ribbon", "surface", "sticks", "ball_and_stick"]
# single structure files that Molecule.load reads without a trajectory; anything
# else given alone (.gro, ...) is read by MDAnalysis as its own coordinates
STRUCTURE_SUFFIXES = {".pdb", ".cif", ".bcif", ".sdf", ".mol", ".xyz", ".cube"}


# --------------------------------------------------------------------- launcher


def find_blender(explicit: str | None) -> str:
    candidates = [explicit, os.environ.get("MN_BLENDER"), shutil.which("blender")]
    system = platform.system()
    if system == "Darwin":
        candidates += sorted(
            glob.glob("/Applications/Blender*.app/Contents/MacOS/Blender")
        )
        candidates += sorted(
            glob.glob(
                str(Path.home() / "Applications/Blender*.app/Contents/MacOS/Blender")
            )
        )
    elif system == "Windows":
        candidates += sorted(
            glob.glob(r"C:\Program Files\Blender Foundation\Blender*\blender.exe"),
            reverse=True,
        )
    else:
        candidates += ["/snap/bin/blender", "/usr/bin/blender"]
    for c in candidates:
        if c and Path(c).is_file():
            return c
    sys.exit("mn-view: could not find Blender; pass --blender or set $MN_BLENDER")


def main() -> None:
    p = argparse.ArgumentParser(
        prog="mn-view",
        description="Open molecular files in Blender with Molecular Nodes.",
    )
    p.add_argument("topology", help="structure or MD topology file")
    p.add_argument("trajectory", nargs="*", help="trajectory file(s), chained in order")
    p.add_argument("-s", "--style", default="spheres", choices=STYLES)
    p.add_argument("--select", help="MDAnalysis selection the style is applied to")
    p.add_argument("--hide", help="MDAnalysis selection hidden from every style")
    p.add_argument("--blender", help="path to the Blender executable")
    p.add_argument(
        "--source", help="load MN from this repo checkout, not the extension"
    )
    p.add_argument(
        "-w",
        "--wait",
        action="store_true",
        help="stay attached and show Blender's output",
    )
    a = p.parse_args()

    files = [Path(a.topology), *map(Path, a.trajectory)]
    missing = [str(f) for f in files if not f.exists()]
    if missing:
        sys.exit(f"mn-view: no such file: {', '.join(missing)}")

    # Blender's working directory isn't the shell's (e.g. `open -a`), so every
    # path handed over must be absolute
    request = {
        "topology": str(files[0].resolve()),
        "trajectory": [str(f.resolve()) for f in files[1:]],
        "style": a.style,
        "select": a.select,
        "hide": a.hide,
        "source": str(Path(a.source).resolve()) if a.source else None,
    }
    extra_env = {}
    if a.source:
        # an installed MN extension's bundled wheels would otherwise shadow the
        # checkout's venv (see AGENTS.md)
        extra_env["BLENDER_USER_EXTENSIONS"] = tempfile.mkdtemp(prefix="mn-view-ext-")
    env = {**os.environ, **extra_env}

    blender = find_blender(a.blender)
    cmd = [
        blender,
        "--python",
        str(Path(__file__).resolve()),
        "--",
        BOOT_MARKER,
        json.dumps(request),
    ]
    if a.wait:
        sys.exit(subprocess.call(cmd, env=env))

    log = Path(tempfile.gettempdir()) / "mn-view.log"
    app = Path(blender).parents[2]
    if platform.system() == "Darwin" and app.suffix == ".app":
        # started directly, the macOS app is never activated and its window
        # stays behind the terminal; LaunchServices brings it to the front. It
        # doesn't pass on the shell's environment, so set what's needed
        log.write_text("")
        open_cmd = ["open", "-n", "-a", str(app), "--stdout", str(log)]
        open_cmd += ["--stderr", str(log)]
        for key, value in extra_env.items():
            open_cmd += ["--env", f"{key}={value}"]
        subprocess.run([*open_cmd, "--args", *cmd[1:]], check=True)
        print(f"mn-view: opening {files[0].name} in Blender (log: {log})")
        return

    with open(log, "w") as out:
        subprocess.Popen(
            cmd, env=env, stdout=out, stderr=subprocess.STDOUT, start_new_session=True
        )
    print(f"mn-view: opening {files[0].name} in Blender (log: {log})")


# ------------------------------------------------------------- inside Blender


def boot(request: dict) -> None:
    import traceback
    import bpy

    # there's no command-line flag to skip the splash; Blender checks this
    # preference after --python scripts have run. It's restored once the window
    # is up, so auto-saved preferences keep the user's own setting
    view_prefs = bpy.context.preferences.view
    show_splash = view_prefs.show_splash
    view_prefs.show_splash = False

    def restore_splash():
        view_prefs.show_splash = show_splash

    bpy.app.timers.register(restore_splash, first_interval=1.0)

    def show_error(message: str) -> None:
        def draw(self, context):
            for line in message.splitlines()[-12:]:
                self.layout.label(text=line)

        def popup():
            wm = bpy.context.window_manager
            with bpy.context.temp_override(window=wm.windows[0]):
                wm.popup_menu(draw, title="mn-view: could not load", icon="ERROR")

        bpy.app.timers.register(popup, first_interval=0.1)

    def find_mn():
        if request["source"]:
            source = request["source"]
            sys.path.insert(0, source)
            # appended, so Blender's own numpy etc. still win
            sys.path += glob.glob(f"{source}/.venv/lib/python3*/site-packages")
            sys.path += glob.glob(f"{source}/.venv/Lib/site-packages")
            import molecularnodes

            molecularnodes.register()
            return molecularnodes
        for name, module in list(sys.modules.items()):
            if name.startswith("bl_ext.") and name.endswith(".molecularnodes"):
                return module
        raise RuntimeError(
            "The Molecular Nodes extension is not installed and enabled in this "
            "Blender. Install it, or pass --source /path/to/MolecularNodes."
        )

    try:
        mn = find_mn()

        # an unsaved file still holding the startup default cube: clear it away
        cube = bpy.data.objects.get("Cube")
        if not bpy.data.filepath and cube is not None and cube.type == "MESH":
            bpy.data.objects.remove(cube)

        top = request["topology"]
        trajs = request["trajectory"]
        if trajs:
            coordinates = trajs[0] if len(trajs) == 1 else trajs
        elif Path(top).suffix.lower() in STRUCTURE_SUFFIXES:
            coordinates = None
        else:
            coordinates = top
        mol = mn.Molecule.load(
            top,
            coordinates,
            style=request["style"],
            selection=request["select"],
            hide=request["hide"],
        )
    except Exception:
        message = traceback.format_exc()
        print(message)
        show_error(message)
        return

    # match what the import operator does with the timeline
    scene = bpy.context.scene
    n_frames = int(mol.props.n_frames)
    if n_frames > 1:
        scene.frame_start = 0
        scene.frame_end = n_frames
    for obj in bpy.context.view_layer.objects:
        obj.select_set(False)
    mol.object.select_set(True)
    bpy.context.view_layer.objects.active = mol.object
    print(f"mn-view: loaded {mol.object.name}: {n_frames} frames")

    def frame_view():
        # needs a 3D viewport, which only exists once the window is up
        wm = bpy.context.window_manager
        for window in wm.windows:
            for area in window.screen.areas:
                if area.type != "VIEW_3D":
                    continue
                region = next(r for r in area.regions if r.type == "WINDOW")
                with bpy.context.temp_override(window=window, area=area, region=region):
                    bpy.ops.view3d.view_selected()
                return None
        return None

    bpy.app.timers.register(frame_view, first_interval=0.0)


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    if argv[:1] == [BOOT_MARKER]:
        boot(json.loads(argv[1]))
    else:
        main()
