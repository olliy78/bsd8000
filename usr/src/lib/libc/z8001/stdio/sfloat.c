/*
 * __sfloat(s, p, islong): the floating point conversion of scanf (%e %f %g): p points to a double (islong) or a float.
 * Part of pfcom.o (stdio/pfcom.c), so it is loaded only into programs that use floating point; other programs get the
 * empty one of fsfloat.c (the technique of pfcom.c and fpfcom.c).
 */
double atof();

__sfloat(s, p, islong)
char *s, *p;
int islong;
{
	if (islong)
		*(double *)p = atof(s);
	else
		*(float *)p = atof(s);
}
