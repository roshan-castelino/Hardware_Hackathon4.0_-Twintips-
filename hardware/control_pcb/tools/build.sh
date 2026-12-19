#!/usr/bin/env bash
# Regenerate the schematic and board, run both KiCad checks, export the files for the PCB shop. Run from control_pcb.
set -e
B="/c/Program Files/KiCad/10.0/bin"; N=ps10_control; mkdir -p reports
"$B/python.exe" tools/make_sch.py $N.kicad_sch && "$B/kicad-cli.exe" sch upgrade $N.kicad_sch >/dev/null
"$B/python.exe" tools/make_pcb.py $N.kicad_pcb
"$B/kicad-cli.exe" sch erc --severity-all -o reports/erc.rpt $N.kicad_sch
"$B/kicad-cli.exe" pcb drc --refill-zones --save-board --schematic-parity --severity-all -o reports/drc.rpt $N.kicad_pcb
grep -hoE "^\[[a-z_]+\]" reports/*.rpt | sort | uniq -c || true
rm -rf gerbers; mkdir gerbers
"$B/kicad-cli.exe" pcb export gerbers --layers F.Cu,B.Cu,F.Mask,B.Mask,F.Silkscreen,B.Silkscreen,Edge.Cuts --subtract-soldermask -o gerbers/ $N.kicad_pcb >/dev/null
"$B/kicad-cli.exe" pcb export drill --format excellon --excellon-separate-th -o gerbers/ $N.kicad_pcb >/dev/null
"$B/python.exe" -c "import shutil; shutil.make_archive('${N}_gerbers','zip','gerbers')"
"$B/kicad-cli.exe" sch export pdf -o schematic.pdf $N.kicad_sch >/dev/null
"$B/kicad-cli.exe" pcb render --side top -w 1800 --height 1500 --quality high --background opaque -o board_top.png $N.kicad_pcb >/dev/null
"$B/kicad-cli.exe" pcb render --side bottom -w 1800 --height 1500 --background opaque -o board_bottom.png $N.kicad_pcb >/dev/null
rm -rf tools/__pycache__
