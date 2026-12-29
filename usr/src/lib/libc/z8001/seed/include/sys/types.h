/*
 * Headers in this directory are used to build cpp for the Z8001 against the
 * MUTOS seed libc (V7 system calls and stdio) until the 2.11BSD libc exists
 * (plan M1.6).  Types as in the V7 header of the seed, plus what cpp needs.
 */
#ifndef _Z8_TYPES
#define _Z8_TYPES
typedef long		daddr_t;
typedef char *		caddr_t;
typedef unsigned int	ino_t;
typedef long		time_t;
typedef int		dev_t;
typedef long		off_t;
typedef unsigned char	u_char;
typedef unsigned short	u_short;
typedef unsigned int	u_int;
typedef unsigned int	size_t;
#endif
#ifndef _Z8_TYPES2
#define _Z8_TYPES2
typedef unsigned long	u_long;
typedef unsigned int	mode_t;
typedef int		uid_t;
typedef int		gid_t;
typedef long		sigset_t;
#endif
