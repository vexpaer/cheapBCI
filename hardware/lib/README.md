# Project footprints

The two KiCad 10 projects resolve `cheapBCI` via their project-local `fp-lib-table`. Keep this directory beside both project folders. The four files in `cheapBCI.pretty` are adapted from the [KiCad footprint libraries](https://gitlab.com/kicad/libraries/kicad-footprints) by the KiCad library contributors, under [CC BY-SA 4.0 with the KiCad library exception](https://www.kicad.org/libraries/license/). File names match the upstream footprints.

| Upstream library | Instance | Modification |
|---|---|---|
| Connector_PinHeader_2.54mm | Base8 J5, AFE8 J1 | Move overhanging front legend strokes to Dwgs.User |
| Connector_USB | Base8 J1 | Move board-edge legend strokes to Dwgs.User |
| RF_Module | Base8 U8 | Move antenna legend strokes to Dwgs.User. Pad 41 uses twelve 0.30 mm plated drills on 0.60 mm lands. |
| Connector_JST | Base8 J2 | Label isolated retention tabs MP1 and MP2 so each has its own explicit no-connect. No pad movement. |

The router loads the finished footprints directly. The build checks the library copies, schematic parity and unconnected pads with KiCad CLI. Confirm stencil coverage and thermal-hole treatment with the assembler before releasing the module to production.
