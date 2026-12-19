"""MuJoCo model of the PS10 tester, built from the CAD (hardware/cad/model.py), carrying the board you upload.

Joints (MuJoCo units: m, rad):
  table   hinge  turntable                 swing   hinge  arm, +-25 deg
  lift    slide  lift column 0..10 mm      probe1/probe2  slide  tip distance from the pivot
  pin1/2  slide  pogo plunger: spring + preload, the only free joint
Steppers are exact, so a move sets those joints to the commanded half-step (plus homing error and backlash).
The lift and the pogo springs are simulated in time: that is where contact force, ringing and a bowed board come from.
Only the two tips and the test board collide.
"""
import math, os, sys
import numpy as np
import mujoco
import fw

CAD = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'hardware', 'cad'))
sys.path.insert(0, CAD)
import model as cad                                       # noqa: E402
sys.path.pop(0)
STL = os.path.join(CAD, 'stl')

MM = 1e-3
POGO_TRAVEL_MM, POGO_PRELOAD_N, POGO_K_N_PER_MM = 6.35, 0.30, 0.21     # P75 pogo pin
PLUNGER_KG = 0.005            # heavier than real so the soft contact stays stiff at a 0.5 ms step (gravity compensated)
TIP_R_MM = 0.4
PCB_TOP_Z_MM = cad.TZ + 8 + 1.6                                         # board on the clamp ledges, 1.6 mm thick
SERVO_MM_PER_S = 60.0 / 0.20 * fw.C['LIFT_MM_PER_DEG']                  # MG995: 0.2 s per 60 deg
DT = 0.0005
SETTLE_S = 0.08               # after the slew, by then the lift and the springs have stopped ringing


def _box(name, x0, y0, z0, x1, y1, z1, rgba, extra='contype="0" conaffinity="0"'):
    c = [(x0 + x1) / 2 * MM, (y0 + y1) / 2 * MM, (z0 + z1) / 2 * MM]
    h = [abs(x1 - x0) / 2 * MM, abs(y1 - y0) / 2 * MM, abs(z1 - z0) / 2 * MM]
    return f'<geom name="{name}" type="box" pos="{c[0]:.6f} {c[1]:.6f} {c[2]:.6f}" size="{h[0]:.6f} {h[1]:.6f} {h[2]:.6f}" rgba="{rgba}" {extra}/>'


def _cyl(name, x, y, z0, z1, r, rgba):
    return f'<geom name="{name}" type="cylinder" pos="{x * MM:.6f} {y * MM:.6f} {(z0 + z1) / 2 * MM:.6f}" size="{r * MM:.6f} {abs(z1 - z0) / 2 * MM:.6f}" rgba="{rgba}"/>'


def _mesh(name, x, y, z):
    return f'<body pos="{x * MM:.6f} {y * MM:.6f} {z * MM:.6f}"><geom type="mesh" mesh="{name}" rgba="0.95 0.55 0.15 1"/></body>'


def build_xml(w, h, pads=()):
    """The whole machine as MJCF. w x h: the test board (mm). pads: (x, y, half_w, half_h) drawn on it (look only)."""
    acr, blk = '0.75 0.85 0.95 0.55', '0.15 0.15 0.18 1'
    mesh = lambda n, f: f'<mesh name="{n}" file="{os.path.join(STL, f)}" scale="{MM} {MM} {MM}"/>'
    assets = ''.join([mesh('tower', 'Lift_tower.stl'), mesh('hub', 'Table_hub.stl'), mesh('mgear', 'Motor_gear_PRINT_4.stl'),
                      mesh('clamp', 'PCB_clamp_PRINT_4.stl')])
    tip_z = (PCB_TOP_Z_MM - fw.SET['lift_touch_mm']) - cad.ARZ        # tip bottom in the arm frame: touches at lift_touch_mm
    k = POGO_K_N_PER_MM / MM

    def carriage(n, s):
        y_lo, y_hi = sorted((s * (cad.A_Y - 7.0), s * (cad.A_Y + 1.0)))
        top = cad.CAPZ + 3
        return f'''
      <body name="carriage{n}">
        <joint name="probe{n}" type="slide" axis="-1 0 0" range="{cad.RMIN * MM} {cad.RMAX * MM}" damping="2"/>
        <inertial pos="0.05 0 0.01" mass="0.02" diaginertia="2e-5 2e-5 2e-5"/>
        {_box(f"rack{n}", -4.2, y_lo, cad.RZ0, cad.RL, y_hi, cad.RZ0 + 9, acr)}
        {_box(f"cap{n}", -4.2, -3.6, cad.CAPZ, 4.2, 3.6, top, '0.9 0.2 0.2 1' if n == 1 else '0.2 0.2 0.9 1')}
        <body name="plunger{n}" pos="0 0 {(tip_z + TIP_R_MM) * MM:.6f}" gravcomp="1">
          <joint name="pin{n}" type="slide" axis="0 0 1" range="0 {POGO_TRAVEL_MM * MM}" stiffness="{k:.3f}"
                 springref="{-POGO_PRELOAD_N / k:.6f}" damping="0.6" limited="true" solreflimit="0.001 1" solimplimit="0.95 0.99 0.0001"/>
          <inertial pos="0 0 0" mass="{PLUNGER_KG}" diaginertia="1e-8 1e-8 1e-8"/>
          <geom name="tip{n}" type="sphere" size="{TIP_R_MM * MM}" rgba="0.95 0.8 0.2 1" contype="1" conaffinity="0"
                friction="0.3 0.005 0.0001" solref="0.001 1" solimp="0.95 0.99 0.0001"/>
          <geom type="cylinder" pos="0 0 {(top - tip_z - 2) / 2 * MM:.6f}" size="{0.6 * MM} {(top - tip_z - 2) / 2 * MM:.6f}" rgba="0.95 0.8 0.2 1"/>
        </body>
      </body>'''

    # clamps sit against the board edges (on a long board the end ones stand loose, as the README says)
    clamps = ''.join(f'<body pos="{d * math.cos(math.radians(a)) * MM:.6f} {d * math.sin(math.radians(a)) * MM:.6f} {3 * MM}" '
                     f'euler="0 0 {math.radians(a):.6f}"><body pos="{-7 * MM} {-5 * MM} 0"><geom type="mesh" mesh="clamp" '
                     f'rgba="0.95 0.55 0.15 1"/></body></body>'
                     for a, d in ((0, w / 2 + 4.1), (90, h / 2 + 4.1), (180, w / 2 + 4.1), (270, h / 2 + 4.1)))
    z = 1.6 * MM + 0.00002
    board_pads = ''.join(f'<geom type="box" size="{hx * MM:.6f} {hy * MM:.6f} 0.00002" pos="{x * MM:.6f} {y * MM:.6f} {z:.6f}" '
                         f'rgba="0.82 0.67 0.33 1"/>' for x, y, hx, hy in pads)
    pair = ''.join(f'<geom name="pair{i}" type="box" size="0.0005 0.0005 0.00003" pos="0 0 {z + 0.00002:.6f}" rgba="0.2 1 0.75 1"/>'
                   for i in range(2))
    return f'''<mujoco model="ps10_tester">
  <compiler angle="radian" autolimits="true"/>
  <option timestep="{DT}" integrator="implicitfast"/>
  <visual><global offwidth="1280" offheight="800"/><quality shadowsize="4096"/></visual>
  <default><geom contype="0" conaffinity="0" density="1200"/></default>
  <asset>{assets}
    <texture type="skybox" builtin="gradient" rgb1="0.96 0.96 0.95" rgb2="0.85 0.86 0.85" width="64" height="64"/>
    <texture name="grid" type="2d" builtin="checker" rgb1=".95 .95 .94" rgb2=".9 .9 .89" width="256" height="256"/>
    <material name="grid" texture="grid" texrepeat="8 8"/></asset>
  <worldbody>
    <light pos="0.05 -0.2 0.4" dir="0 0.4 -1" diffuse="0.9 0.9 0.9"/>
    <geom name="floor" type="plane" size="0.4 0.4 0.01" pos="0.04 0 -0.004" material="grid"/>
    {_box("base", -68, -90, -3, 150, 90, 0, acr)}
    {_mesh("hub", -15.8, -15.8, 0)}
    <body name="table_motor" pos="0 {cad.TY * MM:.6f} {cad.TM * MM:.6f}">
      {_cyl("table_motor_body", 0, -8, -19, 0, 14, '0.3 0.4 0.8 1')}
      {_mesh("mgear", -15.0, -14.84, 1.6)}
    </body>
    <body name="turntable" pos="0 0 {cad.TZ * MM:.6f}">
      <joint name="table" type="hinge" axis="0 0 1" damping="0.05" armature="1e-4"/>
      <inertial pos="0 0 0.002" mass="0.05" diaginertia="5e-5 5e-5 1e-4"/>
      {_cyl("turntable_disc", 0, 0, 0, 3, cad.TABR, acr)}
      {clamps}
      <body name="pcb" pos="0 0 {8 * MM}">
        <geom name="pcb" type="box" size="{w / 2 * MM:.6f} {h / 2 * MM:.6f} {0.8 * MM}" pos="0 0 {0.8 * MM}" rgba="0.11 0.36 0.27 1"
              contype="0" conaffinity="1" friction="0.3 0.005 0.0001" solref="0.001 1" solimp="0.95 0.99 0.0001"/>
        {board_pads}{pair}
      </body>
    </body>
    {_mesh("tower", cad.S, 0, 0)}
    {_box("servo", cad.S + cad.SVX, cad.LY - 30.5, cad.LZ - 10, cad.S + cad.SVX + 30, cad.LY + 10.2, cad.LZ + 10, blk)}
    <body name="column" pos="{cad.S * MM} 0 {0.5 * MM}">
      <joint name="lift" type="slide" axis="0 0 1" range="0 {fw.C['LIFT_MAX_MM'] * MM}" damping="5"/>
      <inertial pos="0 0 0.03" mass="0.03" diaginertia="1e-5 1e-5 1e-5"/>
      {_box("column_body", -9, -9, 0, 9, 9, cad.COLH, '0.95 0.55 0.15 1')}
      {_box("swing_motor_plate", -10, -cad.SM - 22, cad.COLH, 10, 10, cad.COLH + 3, acr)}
      {_cyl("swing_motor", 0, -cad.SM - 8, cad.COLH + 3, cad.COLH + 22, 14, '0.3 0.4 0.8 1')}
      <body name="arm" pos="0 0 {(cad.ARZ - 0.5) * MM:.6f}">
        <joint name="swing" type="hinge" axis="0 0 1" range="{-math.radians(fw.C['SWING_MAX_DEG']):.6f} {math.radians(fw.C['SWING_MAX_DEG']):.6f}" damping="0.02"/>
        <inertial pos="-0.01 0 0.008" mass="0.12" diaginertia="1e-4 1e-4 2e-4"/>
        {_box("arm_plate", -55.5, -34.5, 0, 34.5, 34.5, 3, acr)}
        {_box("arm_cover", -56, -40, cad.COVZ, 36, 40, cad.COVZ + 3, acr)}
        {_cyl("rack_motor1", cad.PIN_X, cad.PINY, cad.COVZ + 3, cad.COVZ + 22, 14, '0.3 0.4 0.8 1')}
        {_cyl("rack_motor2", cad.PIN_X, -cad.PINY, cad.COVZ + 3, cad.COVZ + 22, 14, '0.3 0.4 0.8 1')}
        {carriage(1, 1)}
        {carriage(2, -1)}
      </body>
    </body>
  </worldbody>
  <actuator>
    <position name="lift_servo" joint="lift" kp="1e5" kv="250" forcerange="-60 60" ctrlrange="0 {fw.C['LIFT_MAX_MM'] * MM}"/>
    <position name="table_motor" joint="table" kp="50" kv="0.5"/>
    <position name="swing_motor" joint="swing" kp="20" kv="0.2"/>
    <position name="probe1_motor" joint="probe1" kp="5000" kv="20"/>
    <position name="probe2_motor" joint="probe2" kp="5000" kv="20"/>
  </actuator>
</mujoco>'''


class Machine:
    """The simulated tester, in the firmware's units (degrees, mm)."""
    JITTER = dict(table=0.03, swing=0.04, probe1=0.04, probe2=0.04)   # backlash per move (deg / mm, 1 sigma)

    def __init__(self, w, h, pads=()):
        self.w, self.h = w, h
        self.m = mujoco.MjModel.from_xml_string(build_xml(w, h, pads))
        self.d = mujoco.MjData(self.m)
        self.q = {n: self.m.joint(n).qposadr[0] for n in ('table', 'lift', 'swing', 'probe1', 'probe2', 'pin1', 'pin2')}
        self.v = {n: self.m.joint(n).dofadr[0] for n in self.q}
        self.tip = [self.m.geom('tip1').id, self.m.geom('tip2').id]
        self.pcb_geom, self.pcb_body = self.m.geom('pcb').id, self.m.body('pcb').id
        self.pair_geom = [self.m.geom('pair0').id, self.m.geom('pair1').id]
        self.pcb_pos0 = self.m.body_pos[self.pcb_body].copy()
        self.rng = np.random.default_rng()
        self.place = dict(ex=0.0, ey=0.0, yaw=0.0, z0=0.0, bow=0.0)
        self.err = dict(table=0.0, swing=0.0, probe1=0.0, probe2=0.0)
        mujoco.mj_resetData(self.m, self.d)
        self.lift_cmd = fw.SET['lift_clear_mm']
        self.d.qpos[self.q['lift']] = self.d.ctrl[0] = self.lift_cmd * MM
        mujoco.mj_forward(self.m, self.d)

    def new_board(self, rng):
        """A board clamped again and the machine re-homed: where the board really sits, its bow, the homing errors.
        Board offset calibrated by eye to about +-0.25 mm, switches repeat to 0.05 deg, probe stall-homing to 0.1 mm."""
        self.rng = rng
        self.place = dict(ex=rng.normal(0, 0.25), ey=rng.normal(0, 0.25), yaw=rng.normal(0, 0.2), z0=rng.normal(0, 0.2),
                          bow=rng.uniform(-0.3, 0.3))
        for n, sd in zip(self.err, (0.05, 0.05, 0.10, 0.10)):
            self.err[n] = rng.normal(0, sd)

    def surface_z(self, p):
        u = (p[0] / (self.w / 2)) ** 2 + (p[1] / (self.h / 2)) ** 2
        return self.place['z0'] + self.place['bow'] * (1 - min(u, 1.5))

    def set_pair(self, a, b):
        """Show the two pads under test, and tilt the board to the plane through the true heights at those pads."""
        for g, pad in zip(self.pair_geom, (a, b)):
            self.m.geom_pos[g][:2] = np.array(pad.xy) * MM
            self.m.geom_size[g][:2] = np.array(pad.half) * MM
        ha, hb = self.surface_z(a.xy), self.surface_z(b.xy)
        v = np.array(b.xy) - np.array(a.xy)
        g = (hb - ha) / max(v @ v, 1e-9) * v
        n = np.array([-g[0], -g[1], 1.0]); n /= np.linalg.norm(n)
        axis = np.cross([0, 0, 1], n); sa = np.linalg.norm(axis)
        q_tilt = [1.0, 0, 0, 0] if sa < 1e-12 else [math.cos(math.asin(sa) / 2), *(axis / sa * math.sin(math.asin(sa) / 2))]
        yaw = math.radians(self.place['yaw'])
        q = np.zeros(4)
        mujoco.mju_mulQuat(q, np.array(q_tilt, float), np.array([math.cos(yaw / 2), 0, 0, math.sin(yaw / 2)]))
        z0 = ha - g @ np.array(a.xy)
        self.m.body_pos[self.pcb_body] = self.pcb_pos0 + np.array([self.place['ex'], self.place['ey'], z0]) * MM
        self.m.body_quat[self.pcb_body] = q

    def goto(self, pose):
        """motion_goto(): lift to travel height, then the steppers to the pose (rounded to half-steps, plus errors)."""
        if self.lift_cmd < fw.SET['lift_clear_mm'] - 0.01:
            self.lift(fw.SET['lift_clear_mm'])
        for i, (n, spu) in enumerate(zip(('table', 'swing', 'probe1', 'probe2'), fw.steps_per_unit())):
            val = round(pose[i] * spu) / spu + self.err[n] + self.rng.normal(0, self.JITTER[n])
            self.d.qpos[self.q[n]] = self.d.ctrl[i + 1] = math.radians(val) if n in ('table', 'swing') else val * MM
            self.d.qvel[self.v[n]] = 0
        mujoco.mj_forward(self.m, self.d)

    def lift(self, mm):
        """lift_set(mm): the servo slews at MG995 speed; simulate the slew and the settling."""
        mm = min(max(mm, 0.0), fw.C['LIFT_MAX_MM'])
        start = self.d.ctrl[0] / MM
        for i in range(int((abs(mm - start) / SERVO_MM_PER_S + SETTLE_S) / DT)):
            step = SERVO_MM_PER_S * (i + 1) * DT
            self.d.ctrl[0] = (start + max(-step, min(step, mm - start))) * MM
            mujoco.mj_step(self.m, self.d)
        self.lift_cmd = mm

    def contacts(self):
        """For each tip: (force N, contact point in board mm or None)."""
        out = [[0.0, None], [0.0, None]]
        f6 = np.zeros(6)
        R, o = self.d.xmat[self.pcb_body].reshape(3, 3), self.d.xpos[self.pcb_body]
        for i in range(self.d.ncon):
            c = self.d.contact[i]
            for k, g in enumerate(self.tip):
                if g in (c.geom1, c.geom2) and self.pcb_geom in (c.geom1, c.geom2):
                    mujoco.mj_contactForce(self.m, self.d, i, f6)
                    p = R.T @ (c.pos - o) / MM
                    out[k][0] += abs(f6[0]); out[k][1] = (float(p[0]), float(p[1]))
        return out

    def window(self):
        """The 64-sample ADC window (about 1.4 ms): each tip's force over it, and where each tip touches."""
        n, dt = fw.MEAS_SAMPLES, (fw.C['MEAS_SAMPLE_US'] + 2) * 1e-6
        c0 = self.contacts()
        ts, fs = [0.0], [[c0[0][0], c0[1][0]]]
        for i in range(int(math.ceil(n * dt / DT))):
            mujoco.mj_step(self.m, self.d)
            c = self.contacts()
            ts.append((i + 1) * DT); fs.append([c[0][0], c[1][0]])
        fs, t = np.array(fs), np.arange(n) * dt
        return np.stack([np.interp(t, ts, fs[:, 0]), np.interp(t, ts, fs[:, 1])]), [c0[0][1], c0[1][1]]

    def snapshot(self, path, w=960, h=600):
        """A picture of the machine as it is now (PNG, standard library only)."""
        import struct, zlib
        r = mujoco.Renderer(self.m, height=h, width=w)
        cam = mujoco.MjvCamera()
        cam.lookat[:] = [0.03, 0.0, 0.03]
        cam.distance, cam.azimuth, cam.elevation = 0.23, 15, -42
        r.update_scene(self.d, cam)
        img = r.render()
        r.close()
        raw = b''.join(b'\x00' + img[y].tobytes() for y in range(h))
        chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
        with open(path, 'wb') as f:
            f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
                    + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))
