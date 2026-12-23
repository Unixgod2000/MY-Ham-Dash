// =====================================================================
//  64x32 HUB75 P4 (256 x 128 mm, SMD2121) + Adafruit Matrix Portal M4
//  Parametric enclosure - scaled from "LED Matrix 64x32 w/ ESP32 M4
//  Matrix Portal Housing" (160x80 P2.5 version, by Mathias)
//
//  Coordinates (assembled):  X = right, Y = up, as seen from the FRONT.
//  Z = 0 is the outside of the back plate, Z = D is the front face.
//  Origin X/Y = centre of the LED panel.
//
//  The case is ~280 mm wide, so it is SPLIT to fit a 256 x 256 bed:
//    body (front frame)  -> 2 halves, seam at body_seam_x
//    back plate          -> 2 pieces, seam at back_seam_x (staggered)
//  Halves are aligned with 1.75 mm filament used as dowel pins.
//
//  Select the part to export with PART (or -D PART="..." on the CLI):
//    "assembly", "body_far", "body_portal", "back_far", "back_portal"
//
//  Print: 0.28 mm layer, 2 walls, 15 % infill, no supports.
//  Body halves print FACE-DOWN; back pieces print plate-down.
// =====================================================================

PART = "assembly";

/* ---------------- LED panel (MEASURE) ---------------- */
panel_w       = 255.6;   // face width (measured, front face)
panel_h       = 127.7;   // face height (measured, front face; back is ~1 mm smaller)
panel_t       = 14.5;    // LED face -> back of panel frame (measured)
panel_clr     = 0.3;     // clearance per side around the panel
extra_w       = 1.0;     // v2.1: extra opening width (split 0.5 per side); lip opening unchanged

/* ---------------- Front bezel / lip ---------------- */
lip_t         = 1.0;     // thickness of the retaining lip (0 = flush, like the original)
lip_overlap   = 0.5;     // lip cover on panel face edge (outer LED edge is 1.0 in)
bezel_tb      = 7.4;     // top & bottom bezel (original 7.38)
bezel_far     = 7.1;     // bezel on the side WITHOUT the Portal (original 7.08)
outer_wall    = 5.0;     // wall outboard of the Portal pocket (original 5.0)
corner_r      = 3.3;     // plan-view corner radius (original 3.34)

/* ---------------- Back plate ---------------- */
plate_t       = 2.0;

/* ---------------- Matrix Portal M4 (measured, plugged in) ---------- */
portal_side      = "right"; // seen from the FRONT
portal_overhang  = 11.0;    // board outer edge beyond panel edge
portal_len       = 45.7;    // board edge length (41 mm from panel top & bottom)
portal_y         = 0;       // board centre, +up from panel centre
back_clear       = 15.0;    // panel back -> inside of back cover (power + Portal)
usb_shell_top_d  = 20.0;    // LED face -> top of USB-C shell
usb_shell_t      = 3.2;     // USB-C receptacle shell thickness
usb_from_bottom  = 5.0;     // Portal bottom end -> lower edge of USB-C
usb_from_top     = 31.0;    // Portal top end -> upper edge of USB-C (buttons live here)
pcb_t            = 1.6;
plug_w           = 12.0;    // cable overmold, along the edge
plug_t           = 6.0;     // cable overmold, depth direction
plug_clr         = 0.5;

/* ---------------- Fasteners ---------------- */
pilot_d       = 2.7;     // M3 self-tapping pilot in the body
pilot_depth   = 12;
clear_d       = 3.4;     // M3 clearance in back plate
// case screw columns (X); rows sit in the middle of the top/bottom bezel
screw_cols    = [-(panel_w/2+panel_clr+extra_w/2+3.3), -64, -15, 15, 64, (panel_w/2+panel_clr+extra_w/2+3.3)];

/* ---------------- Panel standoffs (MEASURE the panel's M3 posts) ---- */
use_standoffs = true;
// centred coords from the user's data: (7.9,7.9) (128,7.9) (248.1,7.9) ...
panel_posts   = [[-120.1, 56.1], [0, 56.1], [120.1, 56.1],
                 [-120.1,-56.1], [0,-56.1], [120.1,-56.1]];
standoff_od   = 8;
standoff_gap  = 0.0;     // >0 leaves a gap above the panel posts

/* ---------------- Split / alignment ---------------- */
body_seam_x   = 0;       // body split (X)
back_seam_x   = 40;      // back-plate split (X, mirrored to portal side)
pin_d         = 2.0;     // hole for 1.75 mm filament dowel
pin_len       = 10;      // depth each side of the seam
rib_w         = 3;       // back-seam ribs
rib_h         = 5;

/* ---------------- Extras ---------------- */
use_vents     = true;
use_keyholes  = true;
keyhole_y     = 38;
keyhole_x     = [-90, 75];   // 2nd value is on the portal side

$fn = 40;
eps = 0.01;

/* ================= derived ================= */
s   = (portal_side == "right") ? 1 : -1;
wx  = panel_w + 2*panel_clr + extra_w;
wy  = panel_h + 2*panel_clr;
pocket_w      = max(0, portal_overhang + 1.0);
bezel_portal  = max(bezel_far, pocket_w + outer_wall);
x_portal      = s*(wx/2 + bezel_portal);
x_far         = -s*(wx/2 + bezel_far);
x_min = min(x_portal, x_far);
x_max = max(x_portal, x_far);
ow  = x_max - x_min;
oh  = wy + 2*bezel_tb;

cavity = lip_t + panel_t + back_clear;            // front face -> plate inner face
D      = cavity + plate_t;                         // overall depth
usb_c_d = usb_shell_top_d - usb_shell_t/2;         // USB-C centre depth (from LED face)
slot_d0 = lip_t + usb_c_d - plug_t/2 - plug_clr;   // depths from case front face
slot_d1 = lip_t + max(usb_c_d + plug_t/2 + plug_clr, usb_shell_top_d + pcb_t + 1.0);
p_bot   = portal_y - portal_len/2;
p_top   = portal_y + portal_len/2;
usb_y0  = p_bot + usb_from_bottom;
usb_y1  = p_top - usb_from_top;
usb_yc  = (usb_y0 + usb_y1)/2;
slot_y0 = min(usb_yc - plug_w/2 - plug_clr, usb_y0 - 0.5);
slot_y1 = p_top - 1.0;                             // buttons run up to here
body_depth = slot_d1;                              // split so the slot is an open notch
rim_h   = cavity - body_depth;
z_split = D - body_depth;                          // = plate_t + rim_h
rail_y  = wy/2 + bezel_tb/2;
bseam   = s*back_seam_x;

assert(rim_h >= 3, "rim too short: increase back_clear or check USB depth");
assert(slot_y0 > p_bot - 1.5, "USB plug opening runs past the Portal pocket");

echo(str("OUTER  W x H x D = ", ow, " x ", oh, " x ", D));
echo(str("body depth = ", body_depth, "  rim = ", rim_h, "  cavity = ", cavity));
echo(str("standoff length = ", cavity - lip_t - panel_t - standoff_gap));
echo(str("USB/button slot: depth ", slot_d0, "-", slot_d1, " from front, Y ", slot_y0, " to ", slot_y1, "  USB-C centre Y=", usb_yc));

function zd(d) = D - d;    // depth-from-front -> Z

module rrect(x0, x1, y0, y1, r) {
    r2 = min(r, (x1-x0)/2-eps, (y1-y0)/2-eps);
    hull() for (x=[x0+r2, x1-r2], y=[y0+r2, y1-r2]) translate([x,y]) circle(r=r2);
}
module box(x0,x1,y0,y1,z0,z1) {
    translate([min(x0,x1), min(y0,y1), min(z0,z1)])
        cube([abs(x1-x0), abs(y1-y0), abs(z1-z0)]);
}

/* -------- the whole shell before splitting -------- */
module shell() {
    difference() {
        linear_extrude(D) rrect(x_min, x_max, -oh/2, oh/2, corner_r);

        // panel bay: window behind the lip, all the way to the plate
        box(-wx/2, wx/2, -wy/2, wy/2, plate_t, zd(lip_t)+eps);
        // lip opening (LED face)
        box(-(panel_w/2-lip_overlap), panel_w/2-lip_overlap,
            -(panel_h/2-lip_overlap), panel_h/2-lip_overlap, zd(lip_t)-eps, D+1);

        // Portal pocket beyond the panel edge
        translate([0,0,plate_t])
            linear_extrude(zd(slot_d0) - plate_t)
                rrect(min(s*(wx/2-1), s*(wx/2+pocket_w)), max(s*(wx/2-1), s*(wx/2+pocket_w)),
                      portal_y-portal_len/2-1, portal_y+portal_len/2+1, 3);

        // side opening for USB-C + buttons
        box(s*(wx/2 + portal_overhang - panel_clr - 1), x_portal + s*2,
            slot_y0, slot_y1, zd(slot_d1), zd(slot_d0));
    }
}

/* -------- screw holes -------- */
module body_pilots() {
    for (x=screw_cols, y=[-rail_y, rail_y])
        translate([x,y,z_split-eps]) cylinder(d=pilot_d, h=pilot_depth);
}
module back_clearance() {
    for (x=screw_cols, y=[-rail_y, rail_y])
        translate([x,y,-1]) cylinder(d=clear_d, h=z_split+2);
}

/* -------- dowel-pin holes (along X across a seam) -------- */
module xpin(x, y, z) {
    translate([x-pin_len, y, z]) rotate([0,90,0]) cylinder(d=pin_d, h=2*pin_len, $fn=16);
}
module body_pins() {
    for (y=[-rail_y, rail_y], d=[lip_t+5, body_depth-7])
        xpin(body_seam_x, y, zd(d));
}
module back_pins() {
    for (y=[-rail_y, rail_y]) xpin(bseam, y, plate_t + rim_h/2);
    for (y=[-40, 0, 40])      xpin(bseam, y, plate_t + rib_h/2);
}

/* -------- back plate extras -------- */
module standoffs_pos() {
    if (use_standoffs) for (p=panel_posts)
        translate([p[0], p[1], plate_t-eps])
            cylinder(d=standoff_od, h=cavity - lip_t - panel_t - standoff_gap + eps);
}
module standoffs_neg() {
    if (use_standoffs) for (p=panel_posts)
        translate([p[0], p[1], -1]) cylinder(d=clear_d, h=D);
}
module seam_ribs() {
    box(bseam-rib_w, bseam+rib_w, -wy/2+eps, wy/2-eps, plate_t-eps, plate_t+rib_h);
}
module keyhole_pads() {
    if (use_keyholes) for (kx=[keyhole_x[0]*1, s*keyhole_x[1]])
        translate([0,0,plate_t-eps]) linear_extrude(2)
            rrect(kx-8, kx+8, keyhole_y-13, keyhole_y+10, 2);
}
module keyholes() {
    if (use_keyholes) for (kx=[keyhole_x[0]*1, s*keyhole_x[1]]) {
        translate([kx, keyhole_y-5, -1]) cylinder(d=8.5, h=10);
        hull() for (yy=[keyhole_y-5, keyhole_y+5])
            translate([kx, yy, -1]) cylinder(d=4.2, h=10);
    }
}
module vents() {
    if (use_vents) {
        for (x=[-110:8:-14]) box(x-1.5, x+1.5, -22, 22, -1, plate_t+1);
        for (x=[52:8:84])    box(s*x-1.5, s*x+1.5, -22, 22, -1, plate_t+1);
    }
}

/* ================= parts (assembled position) ================= */
module body_all() {
    difference() {
        intersection() { shell(); box(x_min-1, x_max+1, -oh, oh, z_split, D+1); }
        body_pilots();
        body_pins();
    }
}
module back_all() {
    difference() {
        union() {
            intersection() { shell(); box(x_min-1, x_max+1, -oh, oh, -1, z_split); }
            standoffs_pos();
            seam_ribs();
            keyhole_pads();
        }
        back_clearance();
        standoffs_neg();
        back_pins();
        keyholes();
        vents();
    }
}
module half(xa, xb) { intersection() { children(); box(xa, xb, -oh, oh, -5, D+5); } }

module body_far()    { if (s>0) half(x_min-1, body_seam_x) body_all(); else half(body_seam_x, x_max+1) body_all(); }
module body_portal() { if (s>0) half(body_seam_x, x_max+1) body_all(); else half(x_min-1, body_seam_x) body_all(); }
module back_far()    { if (s>0) half(x_min-1, bseam) back_all();      else half(bseam, x_max+1) back_all(); }
module back_portal() { if (s>0) half(bseam, x_max+1) back_all();      else half(x_min-1, bseam) back_all(); }

/* print orientation: body face-down (rotate 180 about Y), back as modelled */
module print_body() { translate([0,0,D]) rotate([0,180,0]) children(); }

if (PART == "assembly") {
    color("dimgray") body_all();
    color("gray") translate([0,0,-15]) back_all();
}
else if (PART == "body_far")    print_body() body_far();
else if (PART == "body_portal") print_body() body_portal();
else if (PART == "back_far")    back_far();
else if (PART == "back_portal") back_portal();
