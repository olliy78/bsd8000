! c1 refers to fltused in a module with floating-point code, to pull in the floating part of printf. !
! The printf of the seed libc has it anyway: this only satisfies the reference. !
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
