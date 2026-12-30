/*
 * longjmp across overlays.  jmp_buf of the seed libc and ovjmp.s: 3 words.
 * ja() (overlay 1) -> jb() (2) -> jc() (3) -> longjmp.  The number of rounds is
 * far above the 128 entries of the side table: entries must be freed.
 */
int env[3], inner[3];
int ja(), jb(), jc(), jlocal(), bounce(), jfar();
int count;

bounce(n)
{
	/* base code between two overlays */
	return(jfar(n));
}

main()
{
	register int i, r, s;
	int v, bad;

	bad = 0;
	s = 1234;
	for (i = 0; i < 1000; i++) {
		r = i * 3;
		v = setjmp(env);
		if (v == 0) {
			ja(i);
			bad++;
		} else if (v != i + 1 || r != i * 3 || s != 1234)
			bad++;
		if (jb(0) != 2 || jc(0) != 3)
			bad++;
	}
	printf("out %d bad %d\n", i, bad);
	for (i = 0; i < 1000; i++)
		if (jlocal(i) != i + 7)
			bad++;
	printf("local %d bad %d\n", i, bad);
	printf("after %d %d %d\n", ja(-1), jb(0), jc(0));
	exit(0);
}
