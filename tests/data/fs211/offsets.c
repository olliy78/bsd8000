/*
 * Prints the size of every on-disk structure and the offset of every member, as our compiler lays them out, and a few
 * constants of the file system.  tests/test_fs211_offsets.py compares the output with the tables of tools/fs211.py.
 */
#include <sys/param.h>
#include <sys/inode.h>
#include <sys/fs.h>
#include <sys/dir.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <stdio.h>

#define	OFF(s, m)	((int)&(((struct s *)0)->m))
#define	P(s, m, n)	printf("%s %d %d\n", n, OFF(s, m), (int)sizeof(((struct s *)0)->m))
#define	S(s, n)		printf("sizeof %s %d\n", n, (int)sizeof(struct s))
#define	C(c, n)		printf("const %s %ld\n", n, (long)(c))

union {
	long l;
	char c[4];
} order;

main()
{
	S(fs, "fs");
	S(fblk, "fblk");
	S(dinode, "dinode");
	S(direct, "direct");
	S(icommon1, "icommon1");
	S(icommon2, "icommon2");
	S(dirtemplate, "dirtemplate");

	P(fs, fs_isize, "fs.fs_isize");
	P(fs, fs_fsize, "fs.fs_fsize");
	P(fs, fs_nfree, "fs.fs_nfree");
	P(fs, fs_free, "fs.fs_free");
	P(fs, fs_ninode, "fs.fs_ninode");
	P(fs, fs_inode, "fs.fs_inode");
	P(fs, fs_flock, "fs.fs_flock");
	P(fs, fs_fmod, "fs.fs_fmod");
	P(fs, fs_ilock, "fs.fs_ilock");
	P(fs, fs_ronly, "fs.fs_ronly");
	P(fs, fs_time, "fs.fs_time");
	P(fs, fs_tfree, "fs.fs_tfree");
	P(fs, fs_tinode, "fs.fs_tinode");
	P(fs, fs_step, "fs.fs_step");
	P(fs, fs_cyl, "fs.fs_cyl");
	P(fs, fs_fsmnt, "fs.fs_fsmnt");
	P(fs, fs_lasti, "fs.fs_lasti");
	P(fs, fs_nbehind, "fs.fs_nbehind");
	P(fs, fs_flags, "fs.fs_flags");
	P(fblk, df_nfree, "fblk.df_nfree");
	P(fblk, df_free, "fblk.df_free");
	P(dinode, di_icom1.ic_mode, "dinode.ic_mode");
	P(dinode, di_icom1.ic_nlink, "dinode.ic_nlink");
	P(dinode, di_icom1.ic_uid, "dinode.ic_uid");
	P(dinode, di_icom1.ic_gid, "dinode.ic_gid");
	P(dinode, di_icom1.ic_size, "dinode.ic_size");
	P(dinode, di_addr, "dinode.di_addr");
	P(dinode, di_reserved, "dinode.di_reserved");
	P(dinode, di_flags, "dinode.di_flags");
	P(dinode, di_icom2.ic_atime, "dinode.ic_atime");
	P(dinode, di_icom2.ic_mtime, "dinode.ic_mtime");
	P(dinode, di_icom2.ic_ctime, "dinode.ic_ctime");
	P(direct, d_ino, "direct.d_ino");
	P(direct, d_reclen, "direct.d_reclen");
	P(direct, d_namlen, "direct.d_namlen");
	P(direct, d_name, "direct.d_name");

	C(DEV_BSIZE, "DEV_BSIZE");
	C(SUPERB, "SUPERB");
	C(ROOTINO, "ROOTINO");
	C(LOSTFOUNDINO, "LOSTFOUNDINO");
	C(NICINOD, "NICINOD");
	C(NICFREE, "NICFREE");
	C(MAXMNTLEN, "MAXMNTLEN");
	C(INOPB, "INOPB");
	C(NINDIR, "NINDIR");
	C(NDADDR, "NDADDR");
	C(NIADDR, "NIADDR");
	C(NADDR, "NADDR");
	C(DIRBLKSIZ, "DIRBLKSIZ");
	C(MAXNAMLEN, "MAXNAMLEN");
	C(MAXSYMLINKS, "MAXSYMLINKS");
	C(MAXPATHLEN, "MAXPATHLEN");
	C(MNT_CLEAN, "MNT_CLEAN");
	C(MNT_WASCLEAN, "MNT_WASCLEAN");
	C(IFMT, "IFMT");
	C(IFCHR, "IFCHR");
	C(IFDIR, "IFDIR");
	C(IFBLK, "IFBLK");
	C(IFREG, "IFREG");
	C(IFLNK, "IFLNK");
	C(IFSOCK, "IFSOCK");
	C(UF_NODUMP, "UF_NODUMP");
	C(UF_IMMUTABLE, "UF_IMMUTABLE");
	C(UF_APPEND, "UF_APPEND");
	C(SF_ARCHIVED, "SF_ARCHIVED");
	C(SF_IMMUTABLE, "SF_IMMUTABLE");
	C(SF_APPEND, "SF_APPEND");
	C(itod(1), "itod(1)");
	C(itoo(1), "itoo(1)");
	C(itod(16), "itod(16)");
	C(itod(17), "itod(17)");
	C(itoo(17), "itoo(17)");

	order.l = 0x01020304L;
	printf("order %d %d %d %d\n", order.c[0], order.c[1], order.c[2], order.c[3]);
	exit(0);
}
