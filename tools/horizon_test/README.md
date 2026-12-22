# Timing horizon: a test to repeat

Files: `horizon_time.py` (check and time), `input.txt` (the input), `configure.sh` (both builds),
`strip_launcher.py` (scaffold without a launcher), and one `.csv` per case with every run.

1. Scaffold the title with `tools/new_project/setup_project.sh` (Super Mario World or Mega Man X), or
   check out rages4calm/BreathOfFireSNESRecomp at 7588564. For a scaffold run
   `python strip_launcher.py PROJECT/CMakeLists.txt`.
2. `T=<toolchain> bash configure.sh PROJECT ENGINE [cmake args]`, then `ninja -C PROJECT/build-off` and `build-on`.
3. `python horizon_time.py check NAME OFF_EXE ON_EXE ROM input.txt 9000`
4. `PIN=0xC03C3 python horizon_time.py time NAME OFF_EXE ON_EXE ROM input.txt 9000 6`
   (PIN is the performance cores of this CPU; choose your own, or leave it out.)

On main, which has no `--unpaced`, set `OLD_HOST=1` and put `DisableFrameDelay = 1` in `runs/NAME/config/config.ini`.
Windows only: thread times come from Windows.
