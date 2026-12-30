/* base of the program that tools/ovcheck.py looks at (tests/test_ovcheck.py) */
int ovf(), falls(), asmjr();
int (*vector)();

leaf(x)
{
	return(x + 1);
}

clean(x)
{
	register int i;

	for (i = 0; i < 4; i++)
		x = leaf(x);
	return(x);
}

direct(x)
{
	return(ovf(x));
}

mid(x)
{
	return(clean(x) + direct(x));
}

chain(x)
{
	return(mid(x));
}

taken()
{
	vector = ovf;
}

indirect(x)
{
	return((*vector)(x));
}

sw(x)
{
	switch (x) {
	case 0: return(leaf(1));
	case 1: return(2);
	case 2: return(3);
	case 3: return(5);
	case 4: return(7);
	case 5: return(leaf(11));
	case 6: return(13);
	}
	return(0);
}

main()
{
	exit(clean(1) + chain(1) + indirect(1) + sw(1) + falls(1) + asmjr(1));
}
