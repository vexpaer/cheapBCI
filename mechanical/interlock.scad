// Print one base and one slider. Coordinates follow PCB top view (+Y down).
// Final reflection preserves handedness in the right-handed STL frame.
part="slider"; count=2; service=false;
travel=18; pitch=13.6; floor_t=2.4; base_t=3;
clearance=.35;
z0=floor_t+clearance+base_t+12+1.6;
zt=z0+(count-1)*pitch;
$fn=40;
assert(count>=1 && count<=8);
module bore(x,y,z,r,h) { translate([x,y,z]) cylinder(r=r,h=h); }
module base(){
    difference(){
        translate([-.5,-.5,0]) cube([51,50,base_t]);
        for(x=[3,47],y=[3,46]){
            bore(x,y,-.1,1.15,4);
            // M2 flat-head fasteners recessed in fixed plate
            translate([x,y,-.01]) cylinder(h=1.35,r1=2.45,r2=1.1);
        }
        for(x=[11,39],y=[12,37])bore(x,y,-.1,1.15,4);
    }
}
module opening(left,y,z,w,h){
    translate([left?-4:50,y-w/2,z-h/2])cube([4, w,h]);
}
module slider(){
    difference(){
        union(){
            translate([-3.2,-19,0])cube([56.4,69,floor_t]);
            for(x=[-3.2,51.4])translate([x,-19,0])cube([1.8,69,zt+10]);
        }
        // Four retained M2 screws with OD 3.0 mm shoulder sleeves.
        for(x=[11,39],y=[12,37])
            hull()for(s=[0,travel])bore(x,y-s,-1,1.68,5);
        // Only the top USB port is accessible in SERVICE.
        opening(false,26.8-travel,zt+1.63,13,8.4);
        for(j=[0:count-1])
            opening(j%2==0,j%2==0?20.35:49-20.35,zt-j*pitch+1.45,14.2,6.8);
    }
}
mirror([0,1,0]){
    // Thread over the flat wire bundle before terminating J1. Bond rigidly
    // against the cable end of the plug so wires alone cannot slip in the slot.
    if(part=="sleeve")difference(){
        cube([12.6,4.8,6]);
        translate([.8,.8,-.1])cube([11,3.2,6.2]);
    }
    if(part=="slider") slider();
    if(part=="base") base();
    if(part=="assembly"){
        color("LightSlateGray")translate([0,service?travel:0,0])slider();
        color("Silver")translate([0,0,floor_t+clearance])base();
        for(j=[0:count-1]){
            z=zt-j*pitch;
            color("DarkGreen")translate([0,0,z-1.6])cube([50,49,1.6]);
            for(x=[3,47],y=[3,46])color("Wheat")bore(x,y,z-pitch,2,12);
            translate([25,24.5,z])rotate([0,0,j%2*180])translate([-25,-24.5,0]){
                color("White")translate([.775,14.35,0])cube([4.25,12,2.9]);
                color("Silver")translate([43.55,22.33,0])cube([7.3,8.94,3.21]);
            }
        }
    }
}
