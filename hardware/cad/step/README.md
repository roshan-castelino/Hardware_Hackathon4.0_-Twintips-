# STEP files

| File | Part | Source |
|---|---|---|
| `Lift_tower.step` | Lift tower | `../stl/Lift_tower.stl` |
| `Lift_column.step` | Lift column with rack | `../stl/Lift_column.stl` |
| `Lift_gear.step` | 20-tooth lift gear | `../stl/Lift_gear.stl` |
| `Table_hub.step` | Turntable hub | `../stl/Table_hub.stl` |
| `Motor_gear.step` | 18-tooth motor gear (print 4) | `../stl/Motor_gear_PRINT_4.stl` |
| `PCB_clamp.step` | PCB clamp (print 4) | `../stl/PCB_clamp_PRINT_4.stl` |
| `control_pcb_assembled.step` | Control PCB with parts | KiCad 10: `kicad-cli pcb export step` on `../../control_pcb/ps10_control.kicad_pcb` |

The printed parts were converted from the print STLs with [`../stl_to_step.py`](../stl_to_step.py), so each is a
closed solid made of flat faces (one per mesh triangle), in millimetres. All seven files load in OpenCascade.
The laser-cut acrylic parts are flat 3 mm plates: their outlines are the DXFs in [`../laser_dxf/`](../laser_dxf/).
