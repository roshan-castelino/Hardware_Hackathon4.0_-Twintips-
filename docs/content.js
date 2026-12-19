// All the words and pictures on the page live in this file. Edit, save, reload: nothing to build.
//
//  title     shown in the navbar, the browser tab and as the page heading ('' leaves it empty)
//  subtitle, byline   the lines under the page heading
//  text      paragraphs; leave a blank line between two paragraphs ('' leaves the section empty)
//  image     a file in docs/assets/
//  items     one per part: name, detail (optional) and box
//  shape     optional outline drawing shown over the photo while the part is picked (used for clear acrylic)
//  box       where the part is in the image, in pixels of the image file: [left, top, width, height]
//            Open the page with ?boxes at the end of the address to see every box drawn on its image.
//  sheet     a drawing shown full width (click it to open full size), with an optional caption
//  models    3D viewers side by side: src (a .glb in docs/assets/), orbit (starting view), name, detail
//  video     a YouTube video id (the part after youtu.be/)
//  photo     a picture shown at reading width (used for the team photo)
//  people    team members: [name, GitHub address]
//  links     a line of links under a section: [label, address]; linksLabel names the line (default 'Files')
//
// A new section is one more { ... } in the list. Sections without an image are plain text.

window.SITE = {
  title: 'TwinTips',
  subtitle: 'A flying-probe tester for bare PCBs, built from hobby steppers, laser-cut acrylic and an RP2040.',
  byline: 'Team Zenith RTOS: Lucky Belel, Roshan Castelino, Sunit Dighe, Soham Aney · Hardware Hackathon 4.0 · December 2026',

  sections: [
    {
      id: 'overview',
      nav: 'Overview',
      title: 'Overview',
      text: `When a PCB comes back from the fab, the usual way to check it is a multimeter and a lot of patience. Factories use flying-probe testers for this, but those cost lakhs. We wanted to see how much of that job a turntable, a swinging arm and two pogo pins could do.

The board sits on a geared turntable. An arm above it swings ±25° and carries two probe tips on separate racks, so the table angle, the arm angle and the two rack positions together put both tips on any two pads within reach. A servo lowers the arm, the RP2040 measures the resistance between the tips, and a small neural network decides whether the touch was connected, open, resistive or a bad contact, and retries when it isn't sure.

The control side is a web page. You drop in the board's Gerbers and netlist; it shows every pad, plans the tests and runs one pair or the whole board over USB.`,
    },

    {
      id: 'electronics',
      nav: 'Electronics',
      title: 'Electronic components',
      image: 'assets/electronics.jpg',
      alt: 'The electronic parts and tools laid out on a table',
      items: [
        { name: 'Glyph RP2040', detail: 'The microcontroller board. Runs the firmware, talks to the PC over USB.', box: [1702, 978, 87, 166] },
        { name: '28BYJ-48 stepper motors', detail: 'Four: turntable, arm swing and the two probe racks.', box: [1138, 1130, 488, 317] },
        { name: 'ULN2003 driver boards', detail: 'One per stepper, still in their bags.', box: [1056, 800, 450, 259] },
        { name: 'MG995 servo', detail: 'Lifts and lowers the arm.', box: [859, 1068, 275, 356] },
        { name: 'Limit switches', detail: 'Home positions for the turntable and the arm.', box: [1972, 925, 120, 56] },
        { name: 'Screw terminals', detail: '5 V input and the probe wires.', box: [2116, 925, 84, 56] },
        { name: '220 µF capacitors', detail: '', box: [2057, 784, 81, 81] },
        { name: 'USB-A plug', detail: '', box: [1975, 804, 59, 56] },
        { name: 'Resistors', detail: '', box: [1977, 494, 363, 177] },
        { name: 'Pin headers', detail: 'Sockets for the Glyph, headers for the motor and switch cables.', box: [1713, 481, 208, 239] },
        { name: 'Jumper wires', detail: '', box: [1767, 758, 177, 573] },
        { name: 'Hookup wire', detail: '', box: [2267, 885, 363, 189] },
        { name: 'Probe wire', detail: '', box: [2202, 1068, 413, 233] },
        { name: 'Perfboard', detail: '', box: [1472, 435, 112, 109] },
        { name: 'Breadboard', detail: '', box: [820, 447, 208, 394] },
        { name: 'Ball bearings', detail: 'Bought for the old design; the current one has none.', box: [1065, 696, 335, 76] },
        { name: 'Screws', detail: '', box: [1096, 444, 168, 224] },
        { name: 'Nuts', detail: '', box: [1262, 439, 169, 224] },
        { name: 'Multimeter', detail: '', box: [413, 587, 258, 317] },
        { name: 'G-Seal epoxy putty', detail: '', box: [595, 475, 193, 118] },
        { name: 'Screwdriver', detail: '', box: [354, 905, 547, 99] },
        { name: 'Wire stripper', detail: '', box: [342, 1006, 205, 363] },
        { name: 'Insulation tape', detail: '', box: [537, 1025, 152, 135] },
        { name: 'Soldering iron and stand', detail: '', box: [2722, 408, 775, 752] },
        { name: 'Solder and soldering spares', detail: '', box: [3090, 683, 228, 298] },
      ],
    },

    {
      id: 'mechanical',
      nav: 'Mechanical',
      title: 'Mechanical components',
      image: 'assets/mechanical.jpg',
      alt: 'The printed and laser-cut parts and fasteners laid out on a table',
      items: [
        { name: 'Base plate', detail: 'Everything else bolts to it.', shape: 'assets/shapes/base-plate.svg', box: [2481, 750, 1109, 806] },
        { name: 'Turntable', detail: 'Geared disc carrying the board under test; the four slots hold the clamps.', shape: 'assets/shapes/turntable.svg', box: [2707, 207, 503, 433] },
        { name: 'Racks and arm strips', detail: 'Acrylic layers of the two probe racks and the arm.', shape: 'assets/shapes/racks-and-strips.svg', box: [2047, 106, 604, 604] },
        { name: 'Swing gear plate', detail: 'The toothed edge is the swing sector the arm turns on.', shape: 'assets/shapes/swing-gear-plate.svg', box: [1938, 797, 379, 317] },
        { name: 'Motor plate', detail: 'Plate with the motor holes.', shape: 'assets/shapes/motor-plate.svg', box: [1907, 1177, 410, 356] },
        { name: 'Small acrylic parts', detail: 'Spacers and small plates.', shape: 'assets/shapes/small-parts.svg', box: [1682, 331, 293, 356] },
        { name: 'Printed gears', detail: 'Motor gears for the turntable, the swing and the two racks, plus the lift gear.', box: [618, 1208, 728, 146] },
        { name: 'PCB clamps', detail: 'Four printed clamps for the board under test.', box: [1068, 1079, 283, 81] },
        { name: 'Table hub', detail: 'The turntable turns on an M4 bolt through it.', box: [641, 1407, 157, 165] },
        { name: 'Lift column', detail: 'Printed rack the servo gear drives up and down.', box: [1185, 1391, 126, 157] },
        { name: 'Lift tower', detail: 'Guides the lift column and holds the MG995 servo.', box: [773, 1402, 391, 182] },
        { name: 'Screws and bolts', detail: 'M3 and M4, several lengths.', box: [587, 626, 783, 418] },
        { name: 'Nuts and washers', detail: '', box: [533, 952, 488, 208] },
        { name: 'Screwdriver', detail: '', box: [828, 398, 433, 68] },
      ],
    },

    {
      id: 'schematic',
      nav: 'Schematic',
      title: 'Control board',
      text: `The control board is our own two-layer design, 84 × 66 mm. The Glyph RP2040 plugs into the middle, and around it are headers for the four ULN2003 stepper drivers, the lift servo, two limit switches and the probes.

The probe circuit is only a 2.35 kΩ pull-up into ADC0: the voltage at the tip tells us the resistance between the two probes. A TVS diode and two 220 µF capacitors sit on the 5 V motor supply.`,
      sheet: 'assets/schematic.svg',
      alt: 'Schematic of the control board',
      caption: 'Schematic, drawn in KiCad. Click to open it full size.',
      links: [
        ['schematic PDF', 'https://github.com/roshan-castelino/Hardware_Hackathon4.0_-Twintips-/blob/main/hardware/control_pcb/schematic.pdf'],
        ['KiCad project', 'https://github.com/roshan-castelino/Hardware_Hackathon4.0_-Twintips-/tree/main/hardware/control_pcb'],
        ['Gerbers and netlist', 'https://github.com/roshan-castelino/Hardware_Hackathon4.0_-Twintips-/blob/main/hardware/control_pcb/ps10_control_gerbers.zip'],
      ],
    },

    {
      id: 'models',
      nav: '3D models',
      title: 'In 3D',
      text: `The board is KiCad's 3D export. The machine is generated from the same part definitions we used to build the Onshape model, with the arm halfway up. Drag to turn them, scroll to zoom.`,
      models: [
        { src: 'assets/pcb.glb', orbit: '25deg 55deg auto', name: 'Control board', detail: 'All parts fitted' },
        { src: 'assets/twintips.glb', orbit: '-35deg 60deg auto', name: 'The machine', detail: 'Acrylic plates in blue, grey and red, printed parts in orange and yellow' },
      ],
      linksLabel: 'CAD',
      links: [
        ['Onshape', 'https://cad.onshape.com/documents/8d044b2278354db3db060a51/w/5ee12ab7153106cd81131b3d/e/d1b36864c8f16dac78d5330d'],
        ['STEP files', 'https://github.com/roshan-castelino/Hardware_Hackathon4.0_-Twintips-/tree/main/hardware/cad/step'],
        ['laser-cut and print files', 'https://github.com/roshan-castelino/Hardware_Hackathon4.0_-Twintips-/tree/main/hardware/cad'],
      ],
    },

    {
      id: 'scalability',
      nav: 'Scalability',
      title: 'Scaling it up',
      text: `Nothing about the machine is specific to one board. A bed-of-nails tester needs a custom fixture for each design; this one needs the Gerbers and an IPC-D-356 netlist, which KiCad, Altium and EasyEDA all export. The web page builds the test plan from those and retrains the classifier for the new board in about 15 seconds.

Making it bigger is mostly mechanical. The table and arm work in polar coordinates, so the area the probes can reach grows with the square of the arm length, and a longer arm with longer racks covers much larger boards. The lengths are constants in the firmware.

Accuracy is where our version is weakest. 28BYJ-48 motors and printed gears give us about a millimetre, which is fine for through-hole and header pads but not for fine-pitch SMD. The same layout with NEMA 17 motors, microstepping drivers and the limit switches fitted should close most of that gap, and the auto-align step already corrects board placement in software.

Speed scales the same way. The planner already orders the tests to keep travel short; faster motors, or a second pair of probes under the board for the bottom side, would shorten a run without changing the software.

Everything in it is cheap hobby hardware, so a lab could build a few instead of sharing one.`,
    },

    {
      id: 'demo',
      nav: 'Demo',
      title: 'Demo',
      text: `About a minute: the first motion test, calibration, then picking two pads in the web app and measuring them.`,
      video: 'uctgtsE0-f4',
    },
    {
      id: 'team',
      nav: 'Team',
      title: 'Team Zenith RTOS',
      photo: 'assets/team.jpg',
      alt: 'The four of us',
      people: [
        ['Lucky Belel', 'https://github.com/belellucky-15'],
        ['Roshan Castelino', 'https://github.com/roshan-castelino'],
        ['Sunit Dighe', 'https://github.com/ssdunit'],
        ['Soham Aney', 'https://github.com/sohshri796-cell'],
      ],
    },
  ],
};
