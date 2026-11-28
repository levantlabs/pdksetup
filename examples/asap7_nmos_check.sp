* ASAP7 install check: one nmos_rvt, 3 fins, Vgs = Vds = 0.7 V, tt corner.
*
* Expected: -i(vd)/3 = 3.78e-05 (37.8 uA per fin). The ASAP7 paper
* (Clark et al. 2016) gives 37.85 uA per fin for nmos_rvt.
*
* Run it from a directory that holds ASAP7's ngspice init file:
*   ln -s $PDK_ROOT/asap7/libs.tech/ngspice/.spiceinit .
*   ngspice -b asap7_nmos_check.sp
* The .spiceinit loads the BSIM-CMG plugin and puts the model directory on
* ngspice's search path, which is what lets the .lib line below stay
* path-free. Without it, ngspice stops with "Could not find library file
* asap7.lib". Needs ngspice 44 or newer.

.lib asap7.lib tt
X1 d g 0 0 nmos_rvt l=20n nfin=3
Vd d 0 0.7
Vg g 0 0.7

.control
op
print -i(vd)/3
.endc
.end
