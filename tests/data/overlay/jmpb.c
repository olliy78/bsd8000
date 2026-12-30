/* overlay 2 */
extern int env[], inner[];
int jc();

jb(n)
{
	if (n == 0)
		return(2);
	if (n < 0) {
		longjmp(inner, 1);
		return(-1);
	}
	return(jc(n));
}
