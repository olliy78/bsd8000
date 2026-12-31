/*
 * BSD 8000: every function of the machine dependent part that later work packages write, so that the
 * kernel links.  Each one calls panic() with its name.  design/stubs.txt says which package replaces
 * which (tests/test_stubs.py keeps the two equal).
 */

#include "param.h"


/* M3.5 */
disklabelalloc() { panic("disklabelalloc"); }
mdopen() { panic("mdopen"); }
mdclose() { panic("mdclose"); }
mdstrategy() { panic("mdstrategy"); }
mdroot() { panic("mdroot"); }
mdioctl() { panic("mdioctl"); }
mdsize() { panic("mdsize"); }

/* M5.3 */
dumpsys() { panic("dumpsys"); }
dumpcore() { panic("dump"); }
