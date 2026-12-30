! c1 refers to fltused in a module with floating-point code.  The libc defines it in pfcom.o (merged with ld -r), so !
! that such a program gets __pfcom of stdio/pfcom.c, and others that of stdio/fpfcom.c. !
fltused_ module
$NONSEGMENTED
constant
	G	:= global
	E	:= entry
	PR	:= procedure
G	fltused	PR
E
fltused:
	ret
end fltused
end fltused_
