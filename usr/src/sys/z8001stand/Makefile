#
#	BSD 8000: the boot program, in the place of sys/pdpstand (doc/kernel_build.md).
#	M8KBOOT loads it from the CP/A disk to physical 0.
#
CPP=	/lib/cpp -P -I..
AS=	/bin/as -u

all: boot

boot: boot.s ../z8001/bootcon.h ../z8001/memmap.h
	${CPP} boot.s | ${AS} -o boot.o
	ld -X -o boot boot.o

clean:
	rm -f boot boot.o
