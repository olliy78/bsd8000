#
#	BSD 8000: the boot program, in the place of sys/pdpstand (doc/kernel_build.md).
#	M8KBOOT loads it from the CP/A disk to physical 0.  It is built in a configured tree
#	(config makes the link ../machine).  boot.o must be first: M8KBOOT and the reset vector.
#
CPP=	/lib/cpp -P -I..
AS=	/bin/as -u
CC=	/bin/cc
CRT=	../../lib/libc/z8001/crt

all: boot

boot: boot.o load.o csv.o ldiv.o
	ld -X -o boot boot.o load.o csv.o ldiv.o

boot.o: boot.s ../z8001/bootcon.h ../z8001/memmap.h
	${CPP} boot.s | ${AS} -o boot.o

load.o: load.c ../z8001/bootcon.h ../z8001/memmap.h ../z8001/mbx.h ../z8001/md.h
	${CC} -O -DSTANDALONE -I.. -c load.c

csv.o: ${CRT}/csv.s
	${CPP} ${CRT}/csv.s | ${AS} -o csv.o

ldiv.o: ${CRT}/ldiv.s
	${CPP} ${CRT}/ldiv.s | ${AS} -o ldiv.o

clean:
	rm -f boot *.o
