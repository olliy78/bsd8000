/*
 * BSD 8000: routines of sys/pdp/mch_xxx.s in C: scanc, locc, copystr and vattr_null, with the
 * values of the PDP-11.
 */

#include "param.h"
#include "time.h"
#include "inode.h"
#include "errno.h"

/*
 * Scan through str up to (but not including str[size]) stopping when a character whose entry in
 * table has mask bits set.  Return the number of characters left in str.
 */
scanc(size, str, table, mask)
	register u_int size;
	register u_char *str;
	u_char *table;
	int mask;
{

	for (; size != 0; size--)
		if (table[*str++] & mask)
			break;
	return (size);
}

/*
 * Scan through str up to (but not including str[size]) stopping when a character equals mask.
 * Return the number of characters left in str.
 */
locc(mask, size, str)
	int mask;
	register u_int size;
	register u_char *str;
{

	for (; size != 0; size--)
		if (*str++ == (u_char)mask)
			break;
	return (size);
}

/*
 * Copy a null terminated string from one point to another in the kernel address space.  Returns
 * zero on success, ENOENT if maxlength is exceeded.  If lencopied is not zero, *lencopied gets
 * the length of the copy (including the null byte).
 */
copystr(from, to, maxlength, lencopied)
	register caddr_t from;
	caddr_t to;
	register u_int maxlength;
	u_int *lencopied;
{
	register caddr_t p;
	int error;

	error = ENOENT;
	for (p = to; maxlength != 0; maxlength--)
		if ((*p++ = *from++) == 0) {
			error = 0;
			break;
		}
	if (lencopied)
		*lencopied = p - to;
	return (error);
}

/* initialize a inode attribute structure (h/inode.h) */
vattr_null(vp)
	register struct vattr *vp;
{

	vp->va_mode = VNOVAL;
	vp->va_uid = VNOVAL;
	vp->va_gid = VNOVAL;
	vp->va_size = VNOVAL;
	vp->va_atime = VNOVAL;
	vp->va_mtime = VNOVAL;
	vp->va_flags = VNOVAL;
	vp->va_vaflags = 0;
}
