// All the words and pictures on the page live in this file. Edit, save, reload: nothing to build.
//
//  title     shown in the navbar and the browser tab ('' leaves it empty)
//  text      paragraphs; leave a blank line between two paragraphs ('' leaves the section empty)
//  image     a file in docs/assets/
//  items     one per part: name, detail (optional) and box
//  box       where the part is in the image, in pixels of the image file: [left, top, width, height]
//            Open the page with ?boxes at the end of the address to see every box drawn on its image.
//
// A new section is one more { ... } in the list. Sections without an image are plain text.

window.SITE = {
  title: 'TwinTips',

  sections: [
    {
      id: 'overview',
      nav: 'Overview',
      title: 'Overview',
      text: `TwinTips is a low-cost flying-probe tester for bare PCBs, built by team Zenith RTOS for Hardware Hackathon 4.0. A turntable turns the board, an arm swings over it, and two spring-loaded probe tips on rack-driven slides touch a pair of pads to check continuity and isolation.

A Glyph RP2040 runs four 28BYJ-48 steppers and an MG995 lift servo through our own control PCB. A small neural network on the RP2040 classifies every touch as connected, open, resistive or bad contact, and a browser app reads the board's Gerber files and netlist, plans the tests and runs a single pad pair or the whole board.

Below are the parts we built it from. Hover a name to see where it is in the photo.`,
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
        { name: 'Base plate', detail: 'Everything else bolts to it.', box: [2481, 750, 1109, 806] },
        { name: 'Turntable', detail: 'Geared disc carrying the board under test; the four slots hold the clamps.', box: [2707, 207, 503, 433] },
        { name: 'Racks and arm strips', detail: 'Acrylic layers of the two probe racks and the arm.', box: [2047, 106, 604, 604] },
        { name: 'Swing gear plate', detail: 'The toothed edge is the swing sector the arm turns on.', box: [1938, 797, 379, 317] },
        { name: 'Motor plate', detail: 'Plate with the motor holes.', box: [1907, 1177, 410, 356] },
        { name: 'Small acrylic parts', detail: 'Spacers and small plates.', box: [1682, 331, 293, 356] },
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
  ],
};
