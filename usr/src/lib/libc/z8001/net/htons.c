/*
 * htons, ntohs (lib/libc/pdp/net/htons.s): the Z8001 has the byte order of the network.
 */
int
htons(x)
int x;
{
	return (x);
}

int
ntohs(x)
int x;
{
	return (x);
}
